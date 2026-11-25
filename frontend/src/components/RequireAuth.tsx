import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";

import { ApiError } from "../api/client";
import { useMe } from "../api/hooks";
import { Retry, Skeleton } from "./ConsoleUI";
import { sessionExpired } from "../api/session";

export function RequireAuth({ children }: { children: ReactNode }) {
  const me = useMe();
  const location = useLocation();

  if (me.isPending) {
    return (
      <main className="auth-form"><Skeleton label="Checking your session…" /></main>
    );
  }
  if (me.error instanceof ApiError && me.error.status === 401) {
    const next = encodeURIComponent(location.pathname + location.search);
    const reason = sessionExpired() ? "&reason=expired" : "";
    return <Navigate to={`/login?next=${next}${reason}`} replace />;
  }
  if (me.isError) {
    return (
      <main className="auth-form"><Retry retry={() => void me.refetch()}>The server could not be reached.</Retry></main>
    );
  }
  return <>{children}</>;
}
