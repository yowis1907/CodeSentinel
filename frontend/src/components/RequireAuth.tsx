import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";

import { ApiError } from "../api/client";
import { useMe } from "../api/hooks";
import { sessionExpired } from "../api/session";

export function RequireAuth({ children }: { children: ReactNode }) {
  const me = useMe();
  const location = useLocation();

  if (me.isPending) {
    return (
      <p className="p-8 text-muted" role="status">
        Checking your session…
      </p>
    );
  }
  if (me.error instanceof ApiError && me.error.status === 401) {
    const next = encodeURIComponent(location.pathname + location.search);
    const reason = sessionExpired() ? "&reason=expired" : "";
    return <Navigate to={`/login?next=${next}${reason}`} replace />;
  }
  if (me.isError) {
    return (
      <p className="p-8 text-fail" role="alert">
        The server could not be reached. Reload the page to try again.
      </p>
    );
  }
  return <>{children}</>;
}
