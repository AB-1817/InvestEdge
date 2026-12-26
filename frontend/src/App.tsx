import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, useMemo } from "react";
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { ApiError } from "./api";
import { supabase, useSession } from "./auth";
import ErrorBoundary from "./components/ErrorBoundary";
import LegalPage, { LEGAL_PAGES } from "./components/LegalPage";
import Landing from "./components/Landing";
import Login from "./components/Login";
import OnboardingGuide from "./components/OnboardingGuide";
import TopNav from "./components/TopNav";
import { ErrorState, Loading, SkipLink } from "./components/ui/States";
import { configError } from "./config";
import { idForPath, pathFor } from "./routes";
import { forgetCompanies } from "./lib/symbol";
import { ThemeProvider } from "./theme";

const Dashboard = lazy(() => import("./components/Dashboard"));
const ChatUI = lazy(() => import("./components/ChatUI"));
const Company = lazy(() => import("./components/Company"));
const CompanyIndex = lazy(() => import("./components/Company").then((m) => ({ default: m.CompanyIndex })));
const Portfolio = lazy(() => import("./components/Portfolio"));
const Funds = lazy(() => import("./components/funds/Funds"));
const Fund = lazy(() => import("./components/funds/Fund"));
const Ipos = lazy(() => import("./components/ipos/Ipos"));
const IpoPage = lazy(() => import("./components/ipos/IpoPage"));
const NewsRAG = lazy(() => import("./components/NewsRAG"));
const EarningsPredictor = lazy(() => import("./components/EarningsPredictor"));
const MarketRegime = lazy(() => import("./components/MarketRegime"));
const BacktestEngine = lazy(() => import("./components/BacktestEngine"));
const OpportunityRadar = lazy(() => import("./components/OpportunityRadar"));
const SignalTrackRecord = lazy(() => import("./components/SignalTrackRecord"));

export function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        retry: (count, err) => !(err instanceof ApiError && err.status >= 400 && err.status < 500) && count < 2,
      },
    },
  });
}

function Shell() {
  const session = useSession();
  const location = useLocation();
  const navigate = useNavigate();
  const user = useMemo(
    () => (session?.user.email ? { name: session.user.email.split("@")[0] ?? "", email: session.user.email } : null),
    [session],
  );
  const onNav = (id: string) => navigate(pathFor(id));

  const legal = LEGAL_PAGES.find((p) => p.path === location.pathname);
  if (legal) return <LegalPage file={legal.file} />;
  if (session === undefined) return <Loading label="Checking your session" />;
  if (!session) {
    // Signed out: the landing page at "/", the sign-in form everywhere else (deep links land after signing in).
    if (location.pathname === "/") return <Landing />;
    return <Login key={location.pathname} initialMode={location.pathname === "/signup" ? "signup" : "signin"} />;
  }

  return (
    <div className="app-shell">
      <SkipLink target="main" />
      <TopNav user={user} onSignOut={() => { forgetCompanies(); void supabase?.auth.signOut(); }} />
      <main id="main" className="main-content" tabIndex={-1}>
        <ErrorBoundary resetKey={location.pathname}>
          <Suspense fallback={<Loading />}>
            <div className="route-stage" key={location.pathname}>
            <Routes>
              <Route path="/" element={<Dashboard onNav={onNav} />} />
              <Route path="/chat" element={<ChatUI />} />
              <Route path="/company" element={<CompanyIndex />} />
              <Route path="/company/:symbol" element={<Company />} />
              <Route path="/stocks" element={<Navigate to="/company" replace />} />
              <Route path="/chart" element={<Navigate to="/company" replace />} />
              <Route path="/portfolio" element={<Portfolio />} />
              <Route path="/funds" element={<Funds />} />
              <Route path="/funds/:code" element={<Fund />} />
              <Route path="/ipos" element={<Ipos />} />
              <Route path="/ipos/:slug" element={<IpoPage />} />
              <Route path="/news" element={<NewsRAG />} />
              <Route path="/earnings" element={<EarningsPredictor />} />
              <Route path="/regime" element={<MarketRegime />} />
              <Route path="/backtest" element={<BacktestEngine />} />
              <Route path="/radar" element={<OpportunityRadar />} />
              <Route path="/track-record" element={<SignalTrackRecord />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
            </div>
          </Suspense>
        </ErrorBoundary>
      </main>
      <OnboardingGuide currentView={idForPath(location.pathname)} onNav={onNav} />
    </div>
  );
}

export default function App() {
  // A fresh cache for each account, so nobody sees the previous user's portfolio on a shared computer.
  const userId = useSession()?.user.id;
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const client = useMemo(makeQueryClient, [userId]);
  if (configError) {
    return (
      <div style={{ padding: 24 }}>
        <ErrorState message={configError} />
      </div>
    );
  }
  return (
    <ThemeProvider>
      <QueryClientProvider client={client}>
        <BrowserRouter basename={import.meta.env.BASE_URL.replace(/\/$/, "") || "/"}>
          <Shell />
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
