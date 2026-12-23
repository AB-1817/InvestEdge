import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { authConfigured, supabase } from "../auth";
import { DISCLAIMER_TEXT } from "./Disclaimer";
import s from "./Login.module.css";
import { Wordmark } from "./Wordmark";

const SOURCES = [
  { title: "Company filings", body: "Announcements, results and board meetings from NSE's own feeds, linked to the original document." },
  { title: "Price history", body: "Daily prices from the configured market-data provider, with the time each figure was fetched." },
  { title: "Answers that cite", body: "Market Brain shows the sources behind each answer, and says so when it has none." },
];

export default function Login({ initialMode = "signin" }: { initialMode?: "signin" | "signup" }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [mode, setMode] = useState<"signin" | "signup">(initialMode);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ error: boolean; text: string } | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!supabase) return;
    setBusy(true);
    setMsg(null);
    const { error } =
      mode === "signin" ? await supabase.auth.signInWithPassword({ email, password }) : await supabase.auth.signUp({ email, password });
    setBusy(false);
    if (error) setMsg({ error: true, text: error.message });
    else if (mode === "signup") setMsg({ error: false, text: "Account created. If email confirmation is on, check your inbox, then sign in." });
  }

  const signin = mode === "signin";

  return (
    <div className={s.shell}>
      <section className={`${s.story} band`} aria-label="About InvestEdge">
        <Link to="/" className={s.home} aria-label="InvestEdge home"><Wordmark onDark /></Link>
        <div className={s.storyBody}>
          <h2 className={s.headline}>Research Indian stocks from the source.</h2>
          <p className={s.storyLead}>Filings, prices and backtests in one place, each with where it came from and when.</p>
          <div className={s.stack}>
            <div className={s.panel}>
              <div className={s.panelTitle}>Where the numbers come from</div>
              <ul className={s.sources}>
                {SOURCES.map((x) => (
                  <li key={x.title}>
                    <span className={s.dot} aria-hidden="true" />
                    <div>
                      <div className={s.srcTitle}>{x.title}</div>
                      <div className={s.srcBody}>{x.body}</div>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
        <p className={s.storyFoot}>{DISCLAIMER_TEXT}</p>
      </section>

      <main className={s.formSide}>
        <div className={s.formWrap}>
          <h1 className={s.title}>{signin ? "Sign in" : "Create your account"}</h1>
          <p className={s.sub}>{signin ? "Welcome back. Use the email you signed up with." : "Use an email you can reach. Passwords need at least 8 characters."}</p>

          {!authConfigured || !supabase ? (
            <p role="alert" className={s.alert}>
              Sign-in is unavailable: this build has no authentication configured (VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY).
            </p>
          ) : (
            <form onSubmit={submit} className={s.form} noValidate={false}>
              <label className={s.field}>
                <span>Email</span>
                <input className="input" type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
              </label>
              <label className={s.field}>
                <span>Password</span>
                <div className={s.pw}>
                  <input
                    className="input"
                    type={show ? "text" : "password"}
                    required
                    minLength={8}
                    autoComplete={signin ? "current-password" : "new-password"}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                  <button type="button" className={s.reveal} onClick={() => setShow((v) => !v)} aria-pressed={show}>
                    {show ? "Hide" : "Show"}
                  </button>
                </div>
              </label>
              {msg && (
                <p role="alert" className={msg.error ? s.alert : s.note}>
                  {msg.text}
                </p>
              )}
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? "Please wait…" : signin ? "Sign in" : "Create account"}
              </button>
              <p className={s.switch}>
                {signin ? "New to InvestEdge?" : "Already have an account?"}{" "}
                <button
                  type="button"
                  onClick={() => {
                    setMode(signin ? "signup" : "signin");
                    setMsg(null);
                  }}
                >
                  {signin ? "Create an account" : "Sign in"}
                </button>
              </p>
            </form>
          )}

          <nav className={s.legal} aria-label="Legal">
            <Link to="/terms">Terms</Link>
            <Link to="/privacy">Privacy</Link>
            <Link to="/ai-disclosure">How we use AI</Link>
          </nav>
        </div>
      </main>
    </div>
  );
}
