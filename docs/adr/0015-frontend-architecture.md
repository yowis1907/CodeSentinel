# ADR-0015: Same-origin React SPA served by nginx, server state via TanStack Query

- **Status:** Accepted
- **Date:** 2026-11-24

## Context

Phase 6 adds the web UI. Authentication uses an HttpOnly session cookie plus a
CSRF token echoed in a header (ADR-0004). The UI shows untrusted repository
content (file names, code excerpts, advisory text) and must not become an XSS
vector. Scan progress has to update without user action.

## Decision

- **React 19 + TypeScript (strict) + Vite + Tailwind CSS v4**, a client-side
  routed SPA (React Router).
- **Same origin:** nginx serves the built files and proxies `/api/` to the API;
  Vite's dev server proxies the same way. No CORS, the cookie is never readable
  by JavaScript, and the CSRF cookie is the only value the UI reads.
- **Server state** lives in TanStack Query; no global client store. Scan views
  poll every 2 s only while a scan is `queued` or `running`.
- **Session expiry:** a 401 from any data request (but not from login/register)
  resets the session query; the route guard then redirects to sign-in with
  `reason=expired`. The post-login target accepts only same-site relative paths
  (no open redirect).
- **Untrusted content is rendered as text only.** `dangerouslySetInnerHTML` is
  banned by an ESLint rule; external links are rendered only for `https:` URLs.
- **Strict CSP** on the HTML (`default-src 'self'`, no inline scripts or
  styles); fonts are self-hosted (`@fontsource`), so no third-party requests.
- **nginx:** SPA fallback (`try_files … /index.html`) for client routes only;
  `/api/` is proxied with error pages untouched, so API 404s stay JSON.
  `X-Forwarded-For` is overwritten with the real peer address, never appended,
  so clients cannot spoof the IP used by rate limiting. Unprivileged image,
  read-only filesystem.
- **Accessibility:** native `<dialog>` for the finding sheet (focus trap, Escape,
  focus return), WAI-ARIA tabs, labelled form controls, severity conveyed by
  text and shape as well as colour, visible focus, reduced-motion respected.
- **Node 26** pinned in `.nvmrc`, `engines`, CI and the Docker build image.
- **Console design system:** use shared surface, text, action and severity
  tokens in a Swiss-style dashboard. Start in dark mode and store the
  explicit light/dark preference locally. Self-host Plus Jakarta Sans and
  JetBrains Mono through Fontsource. Use Lucide for icons.
- **Interaction:** use CSS transform and opacity motion with 150, 250 and
  400 ms tokens. Respect reduced motion in CSS and numeric transitions.
  Native dialogs provide modal focus handling for commands, mobile navigation
  and finding details. A polite live region announces successful actions.
- **Data scope:** the overview uses recent scan history and API coverage
  summaries. Scan and finding tables keep their existing API pagination.
  Local filters and sort controls label the page scope where applicable.

## Consequences

- **Positive:** no token handling in JavaScript; one origin for cookies; the UI
  can be tested against mocked HTTP (MSW) and the real stack behind nginx.
- **Negative:** the SPA needs JavaScript; there is no server-side rendering.
- **Negative:** polling (not push) costs a request every 2 s per open running
  scan; acceptable at this scale.
