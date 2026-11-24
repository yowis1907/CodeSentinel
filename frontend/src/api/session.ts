import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";

import { ApiError } from "./client";

/*
  Session expiry handling. Any 401 from a data request means the session ended
  (expired, revoked or logged out elsewhere). Resetting the "me" query (refetching it for mounted guards)
  makes RequireAuth re-check the session and redirect to the sign-in page.
  401s from /auth/login (wrong password) and from "me" itself are not expiry.
*/

let expired = false;

/** Read-only, so it is safe to call during render. */
export function sessionExpired(): boolean {
  return expired;
}

export function clearSessionExpired(): void {
  expired = false;
}

function isUnauthorized(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}

export function createQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    defaultOptions: { queries: { refetchOnWindowFocus: false, staleTime: 5_000 } },
    queryCache: new QueryCache({
      onError: (error, query) => {
        if (isUnauthorized(error) && query.queryKey[0] !== "me") {
          expired = true;
          void client.resetQueries({ queryKey: ["me"] });
        }
      },
    }),
    mutationCache: new MutationCache({
      onError: (error, _vars, _ctx, mutation) => {
        if (isUnauthorized(error) && mutation.options.meta?.["auth"] !== true) {
          expired = true;
          void client.resetQueries({ queryKey: ["me"] });
        }
      },
    }),
  });
  return client;
}
