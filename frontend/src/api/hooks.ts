import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api, toQuery } from "./client";
import { clearSessionExpired } from "./session";
import type {
  AiReview,
  DependencyPage,
  FindingGroupBy,
  FindingGroups,
  FindingSort,
  Overview,
  ScanSort,
  Finding,
  FindingPage,
  FindingStatusHistoryEntry,
  Page,
  Scan,
  User,
} from "./types";

export const ACTIVE: ReadonlySet<string> = new Set(["queued", "running"]);
const POLL_MS = 2000;

export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: () => api<User>("/auth/me"),
    retry: (count, error) => !(error instanceof ApiError && error.status === 401) && count < 2,
    staleTime: 60_000,
  });
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      api<User>("/auth/login", { method: "POST", body }),
    // A 401 here means wrong credentials, not an expired session.
    meta: { auth: true },
    onSuccess: (user) => {
      clearSessionExpired();
      client.setQueryData(["me"], user);
    },
  });
}

export function useRegister() {
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      api<{ status: "pending_approval" }>("/auth/register", { method: "POST", body }),
    meta: { auth: true },
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api<null>("/auth/logout", { method: "POST" }),
    meta: { auth: true },
    onSettled: () => client.clear(),
  });
}

export function useOverview() {
  return useQuery({
    queryKey: ["overview"],
    queryFn: ({ signal }) => api<Overview>("/overview", { signal }),
    refetchInterval: (query) => query.state.data?.scans.active ? POLL_MS : false,
  });
}

export function useScans(offset: number, { limit = 20, q, status, sort }: {
  limit?: number; q?: string; status?: string[]; sort?: ScanSort;
} = {}) {
  return useQuery({
    queryKey: ["scans", { q, status, sort }, offset, limit],
    queryFn: ({ signal }) => api<Page<Scan>>(`/scans${toQuery({ limit, offset, q, status, sort })}`, { signal }),
    // Keep the list fresh while any scan on screen is still running.
    refetchInterval: (query) =>
      query.state.data?.items.some((s) => ACTIVE.has(s.status)) ? POLL_MS : false,
  });
}

export function useCreateScan() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { repository_url: string; ai_review: boolean; commit_sha?: string }) =>
      api<Scan>("/scans", { method: "POST", body }),
    onSuccess: () => Promise.all([
      client.invalidateQueries({ queryKey: ["scans"] }),
      client.invalidateQueries({ queryKey: ["overview"] }),
    ]),
  });
}

export function useScan(id: string) {
  return useQuery({
    queryKey: ["scan", id],
    queryFn: () => api<Scan>(`/scans/${encodeURIComponent(id)}`),
    retry: (count, error) => count < 3 && !(error instanceof ApiError && error.status < 500),
    refetchInterval: (query) =>
      query.state.data && ACTIVE.has(query.state.data.status) ? POLL_MS : false,
  });
}

export interface FindingQuery {
  severity: string[];
  category: string[];
  tool: string[];
  q: string;
  status?: string;
  file?: string;
  rule?: string;
}

export function useFindings(scanId: string, filters: FindingQuery, sort: FindingSort, offset: number, limit = 50) {
  return useQuery({
    queryKey: ["findings", scanId, filters, sort, offset, limit],
    queryFn: ({ signal }) =>
      api<FindingPage>(
        `/scans/${encodeURIComponent(scanId)}/findings${toQuery({ ...filters, sort, limit, offset })}`,
        { signal },
      ),
  });
}

export function useFindingGroups(scanId: string, filters: FindingQuery, by: FindingGroupBy | undefined) {
  return useQuery({
    queryKey: ["finding-groups", scanId, filters, by],
    queryFn: ({ signal }) => api<FindingGroups>(
      `/scans/${encodeURIComponent(scanId)}/findings/groups${toQuery({ ...filters, by })}`, { signal },
    ),
    enabled: Boolean(by),
  });
}

export function useFindingHistory(scanId: string, findingId: string) {
  return useQuery({
    queryKey: ["finding-history", scanId, findingId],
    queryFn: () => api<FindingStatusHistoryEntry[]>(
      `/scans/${encodeURIComponent(scanId)}/findings/${encodeURIComponent(findingId)}/history`,
    ),
  });
}

export function useUpdateFinding(scanId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, status, reason }: { id: string; status: string; reason: string }) =>
      api<Finding>(`/scans/${encodeURIComponent(scanId)}/findings/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: { status, reason },
      }),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["findings"] }),
        client.invalidateQueries({ queryKey: ["finding-groups"] }),
        client.invalidateQueries({ queryKey: ["overview"] }),
        client.invalidateQueries({ queryKey: ["finding-history"] }),
      ]);
    },
  });
}

export function useDependencies(
  scanId: string,
  filters: { vulnerable?: boolean; q: string; offset: number },
  enabled: boolean,
) {
  return useQuery({
    queryKey: ["dependencies", scanId, filters],
    queryFn: () =>
      api<DependencyPage>(
        `/scans/${encodeURIComponent(scanId)}/dependencies${toQuery({
          vulnerable: filters.vulnerable,
          q: filters.q || undefined,
          limit: 100,
          offset: filters.offset,
        })}`,
      ),
    enabled,
    placeholderData: keepPreviousData,
  });
}

export function useAiReview(scanId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["ai-review", scanId],
    queryFn: () => api<AiReview>(`/scans/${encodeURIComponent(scanId)}/ai-review`),
    enabled,
    retry: false,
  });
}
