"use client";

import { Bot, Eye, EyeOff, ShieldCheck, Sparkles, Workflow } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useState } from "react";

import { useAuth } from "@/components/AuthProvider";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";

function LoginForm() {
  const { employee, demoEmployees, loading, login, demoLogin } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const [email, setEmail] = useState("ananya.sen@example.com");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    if (!loading && employee) {
      router.replace("/");
    }
  }, [employee, loading, router]);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!email.trim() || !password) {
      setError("Enter your email and password.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await login(email.trim(), password);
      router.replace("/");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Sign in failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="login-screen">
      <section className="login-brand">
        <div className="brand">
          <span className="brand-mark" aria-hidden>
            <Bot size={18} />
          </span>
          <span>
            <strong>Nexus AI</strong>
            <small>Enterprise workplace assistant</small>
          </span>
        </div>
        <h1>Your Intelligent Workplace Assistant</h1>
        <p>
          Ask policy questions, check your own records, and prepare leave, tickets, and email drafts with a confirmation
          step before anything is saved.
        </p>
        <svg className="brand-art" viewBox="0 0 420 220" aria-hidden>
          <rect x="16" y="28" width="150" height="150" rx="24" fill="#EEF2FF" />
          <circle cx="230" cy="70" r="46" fill="#4F46E5" opacity="0.12" />
          <rect x="168" y="96" width="210" height="92" rx="16" fill="#FFFFFF" stroke="#E2E8F0" />
          <rect x="188" y="118" width="92" height="10" rx="5" fill="#4F46E5" opacity="0.35" />
          <rect x="188" y="140" width="150" height="8" rx="4" fill="#E2E8F0" />
          <rect x="188" y="156" width="120" height="8" rx="4" fill="#E2E8F0" />
        </svg>
        <ul className="highlights">
          <li>
            <Sparkles size={18} /> AI-powered knowledge assistant
          </li>
          <li>
            <Workflow size={18} /> Smart workflow automation
          </li>
          <li>
            <ShieldCheck size={18} /> Secure employee operations
          </li>
        </ul>
      </section>
      <section className="login-panel">
        <div className="login-card">
          <h2>Welcome back</h2>
          <p>Sign in to your Nexus AI workspace.</p>
          {searchParams.get("expired") === "1" ? (
            <p className="banner error" role="status">
              Your session expired. Sign in again.
            </p>
          ) : null}
          <form className="form" onSubmit={onSubmit}>
            <label className="stack-label">
              Email
              <Input
                type="email"
                autoComplete="username"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </label>
            <div className="stack-label">
              <span>Password</span>
              <div className="password-row">
                <Input
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                />
                <button
                  type="button"
                  className="icon-btn"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  onClick={() => setShowPassword((value) => !value)}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>
            {error ? (
              <p className="banner error" role="alert">
                {error}
              </p>
            ) : null}
            <Button type="submit" disabled={submitting}>
              {submitting ? "Signing in…" : "Sign in"}
            </Button>
          </form>
        </div>
        {demoEmployees.length > 0 ? (
          <div className="people">
            <h3>Sample employees</h3>
            <div className="person-grid">
              {demoEmployees.map((person) => (
                <button
                  key={person.employee_code}
                  type="button"
                  className={selected === person.employee_code ? "person selected" : "person"}
                  onClick={async () => {
                    setSelected(person.employee_code);
                    setError(null);
                    try {
                      await demoLogin(person.employee_code);
                      router.replace("/");
                    } catch (caught) {
                      setSelected(null);
                      setError(caught instanceof Error ? caught.message : "Unable to switch employee.");
                    }
                  }}
                >
                  <strong>{person.full_name}</strong>
                  <small>{person.department}</small>
                  <Badge tone={person.role === "admin" ? "info" : person.role === "manager" ? "warn" : "neutral"}>
                    {person.role}
                  </Badge>
                </button>
              ))}
            </div>
          </div>
        ) : null}
      </section>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <main className="gate">
          <p>Loading sign in…</p>
        </main>
      }
    >
      <LoginForm />
    </Suspense>
  );
}
