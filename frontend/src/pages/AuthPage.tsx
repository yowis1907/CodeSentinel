import { type FormEvent, useId, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { ApiError } from "../api/client";
import { useLogin, useRegister } from "../api/hooks";
import { Logo } from "../components/Logo";
import { describeError } from "../lib/text";

const MIN_PASSWORD = 12;
const MAX_PASSWORD = 128;

/** Only same-site relative paths may be used as a post-login target (open redirect). */
export function safeNext(value: string | null): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) {
    return "/scans";
  }
  return value;
}

export function validate(mode: "login" | "register", email: string, password: string) {
  const errors: { email?: string; password?: string } = {};
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) errors.email = "Enter an email address like you@example.com.";
  if (mode === "register" && password.length < MIN_PASSWORD) {
    errors.password = `Use at least ${MIN_PASSWORD} characters.`;
  } else if (password.length === 0) {
    errors.password = "Enter your password.";
  } else if (password.length > MAX_PASSWORD) {
    errors.password = `Use at most ${MAX_PASSWORD} characters.`;
  }
  return errors;
}

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const login = useLogin();
  const register = useRegister();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const submitting = useRef(false);
  const ids = { email: useId(), password: useId(), emailErr: useId(), passwordErr: useId() };
  const busy = login.isPending || register.isPending;
  const isRegister = mode === "register";

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    // A ref, not state: a fast double click fires twice before React re-renders.
    if (submitting.current) return;
    setFormError(null);
    const errors = validate(mode, email, password);
    setFieldErrors(errors);
    if (errors.email || errors.password) return;
    submitting.current = true;
    try {
      if (isRegister) await register.mutateAsync({ email, password });
      await login.mutateAsync({ email, password });
      navigate(safeNext(params.get("next")), { replace: true });
    } catch (error) {
      setFormError(describeError(error instanceof ApiError ? error.code : null));
    } finally {
      submitting.current = false;
    }
  }

  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center px-4 py-12">
      <div className="mb-8 flex items-center gap-2 text-lg font-semibold">
        <Logo size={28} />
        CodeSentinel
      </div>
      <h1 className="text-2xl font-semibold tracking-tight">
        {isRegister ? "Create an account" : "Sign in"}
      </h1>
      <p className="mt-2 text-sm text-muted">
        {isRegister
          ? "Scan public GitHub repositories for vulnerabilities, secrets and risky dependencies."
          : "Sign in to see your scans."}
      </p>

      <form className="mt-8 space-y-5" onSubmit={onSubmit} noValidate>
        {params.get("reason") === "expired" && !formError && (
          <p role="status" className="border-l-4 border-accent bg-accent-soft px-3 py-2 text-sm">
            Your session ended. Sign in again to continue.
          </p>
        )}
        {formError && (
          <p role="alert" className="border-l-4 border-fail bg-panel px-3 py-2 text-sm text-fail">
            {formError}
          </p>
        )}
        <div>
          <label htmlFor={ids.email} className="block text-sm font-medium">
            Email
          </label>
          <input
            id={ids.email}
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-invalid={Boolean(fieldErrors.email)}
            aria-describedby={fieldErrors.email ? ids.emailErr : undefined}
            className="mt-1 w-full rounded border border-rule bg-panel px-3 py-2 aria-[invalid=true]:border-fail"
          />
          {fieldErrors.email && (
            <p id={ids.emailErr} className="mt-1 text-sm text-fail">
              {fieldErrors.email}
            </p>
          )}
        </div>
        <div>
          <label htmlFor={ids.password} className="block text-sm font-medium">
            Password
          </label>
          <input
            id={ids.password}
            type="password"
            autoComplete={isRegister ? "new-password" : "current-password"}
            required
            minLength={isRegister ? MIN_PASSWORD : undefined}
            maxLength={MAX_PASSWORD}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-invalid={Boolean(fieldErrors.password)}
            aria-describedby={fieldErrors.password ? ids.passwordErr : undefined}
            className="mt-1 w-full rounded border border-rule bg-panel px-3 py-2 aria-[invalid=true]:border-fail"
          />
          {fieldErrors.password ? (
            <p id={ids.passwordErr} className="mt-1 text-sm text-fail">
              {fieldErrors.password}
            </p>
          ) : (
            isRegister && <p className="mt-1 text-sm text-muted">At least {MIN_PASSWORD} characters.</p>
          )}
        </div>
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded bg-accent px-4 py-2.5 font-medium text-white hover:bg-accent-strong disabled:opacity-60"
        >
          {busy ? "Please wait…" : isRegister ? "Create account" : "Sign in"}
        </button>
      </form>
      <p className="mt-6 text-sm text-muted">
        {isRegister ? (
          <>
            Already have an account? <Link className="text-accent underline" to="/login">Sign in</Link>
          </>
        ) : (
          <>
            New here? <Link className="text-accent underline" to="/register">Create an account</Link>
          </>
        )}
      </p>
    </main>
  );
}
