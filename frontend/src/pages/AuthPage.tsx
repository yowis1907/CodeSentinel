import { type FormEvent, useId, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { ApiError } from "../api/client";
import { useLogin, useRegister } from "../api/hooks";
import { Eye, EyeOff, LockKeyhole, ScanLine, SunMoon } from "lucide-react";
import { Brand, useConsole } from "../components/ConsoleUI";
import { describeError } from "../lib/text";

const MIN_PASSWORD = 12;
const MAX_PASSWORD = 128;

/** Only same-site relative paths may be used as a post-login target (open redirect). */
export function safeNext(value: string | null): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) {
    return "/";
  }
  return value;
}

export function validate(mode: "login" | "register", email: string, password: string) {
  const errors: { email?: string; password?: string } = {};
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email))
    errors.email = "Enter an email address like you@example.com.";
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
  const { theme, toggleTheme } = useConsole();
  const [visible, setVisible] = useState(false);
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
      if (isRegister) {
        await register.mutateAsync({ email, password });
        navigate("/register/pending", { replace: true });
        return;
      }
      await login.mutateAsync({ email, password });
      navigate(safeNext(params.get("next")), { replace: true });
    } catch (error) {
      setFormError(describeError(error instanceof ApiError ? error.code : null));
    } finally {
      submitting.current = false;
    }
  }

  return (
    <main className="auth-layout">
      <section aria-label="About CodeSentinel" className="auth-intro">
        <Brand />
        <div>
          <p className="page-title max-w-sm">See the risk in your code.</p>
          <p className="mt-4 max-w-md text-muted">
            Scan public GitHub repositories for exposed secrets, insecure code and vulnerable dependencies.
          </p>
        </div>
        <ul className="grid gap-3 text-sm text-muted">
          <li className="flex items-center gap-3">
            <ScanLine size={18} aria-hidden="true" /> Review findings and software inventory
          </li>
          <li className="flex items-center gap-3">
            <LockKeyhole size={18} aria-hidden="true" /> Static analysis without running repository code
          </li>
        </ul>
      </section>
      <div className="auth-form motion-in">
        <button type="button" className="control mb-6" onClick={toggleTheme}>
          <SunMoon size={16} aria-hidden="true" /> {theme === "dark" ? "Light" : "Dark"} theme
        </button>
        <h1 className="text-2xl font-semibold tracking-[-0.02em]">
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
            <div className="flex items-center gap-2">
              <input
                id={ids.password}
                type={visible ? "text" : "password"}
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
              <button
                className="control"
                type="button"
                aria-label={visible ? "Hide password" : "Show password"}
                onClick={() => setVisible(!visible)}
              >
                {visible ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
              </button>
            </div>
            {fieldErrors.password ? (
              <p id={ids.passwordErr} className="mt-1 text-sm text-fail">
                {fieldErrors.password}
              </p>
            ) : (
              isRegister && <p className="mt-1 text-sm text-muted">At least {MIN_PASSWORD} characters.</p>
            )}
          </div>
          <button type="submit" disabled={busy} className="cta w-full disabled:opacity-60">
            {busy ? "Please wait…" : isRegister ? "Create account" : "Sign in"}
          </button>
        </form>
        <p className="mt-6 text-sm text-muted">
          {isRegister ? (
            <>
              Already have an account?{" "}
              <Link className="text-accent underline" to="/login">
                Sign in
              </Link>
            </>
          ) : (
            <>
              New here?{" "}
              <Link className="text-accent underline" to="/register">
                Create an account
              </Link>
            </>
          )}
        </p>
      </div>
    </main>
  );
}
