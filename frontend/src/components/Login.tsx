import { useState, type FormEvent } from "react";
import { authConfigured, supabase } from "../auth";
import Disclaimer from "./Disclaimer";

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ error: boolean; text: string } | null>(null);

  const shell = { maxWidth: 420, margin: "12vh auto", padding: 24 } as const;

  if (!authConfigured || !supabase) {
    return (
      <main className="login-shell" style={shell}>
        <h1>InvestEdge</h1>
        <p role="alert">Sign-in is unavailable: this build has no authentication configured (VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY).</p>
      </main>
    );
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!supabase) return;
    setBusy(true);
    setMsg(null);
    const { error } =
      mode === "signin" ? await supabase.auth.signInWithPassword({ email, password }) : await supabase.auth.signUp({ email, password });
    setBusy(false);
    if (error) setMsg({ error: true, text: error.message });
    else if (mode === "signup") setMsg({ error: false, text: "Check your email to confirm your account, then sign in." });
  }

  return (
    <main className="login-shell" style={shell}>
      <h1>InvestEdge</h1>
      <p>Research tools for Indian equities. Sign in to continue.</p>
      <form onSubmit={submit} style={{ display: "grid", gap: 12 }}>
        <label>
          Email
          <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} style={{ width: "100%" }} />
        </label>
        <label>
          Password
          <input
            type="password"
            required
            minLength={8}
            autoComplete={mode === "signin" ? "current-password" : "new-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            style={{ width: "100%" }}
          />
        </label>
        <button type="submit" disabled={busy}>
          {mode === "signin" ? "Sign in" : "Create account"}
        </button>
        <button
          type="button"
          onClick={() => {
            setMode(mode === "signin" ? "signup" : "signin");
            setMsg(null);
          }}
        >
          {mode === "signin" ? "Need an account? Sign up" : "Have an account? Sign in"}
        </button>
        {msg && (
          <p role="alert" style={{ color: msg.error ? "#b91c1c" : "inherit" }}>
            {msg.text}
          </p>
        )}
      </form>
      <Disclaimer />
    </main>
  );
}
