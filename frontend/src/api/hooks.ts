import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api, toQuery } from "./client";
import { clearSessionExpired } from "./session";
import type {
  AiReview,
  Dependency,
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
      api<User>("/auth/register", { method: "POST", body }),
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

export function useScans(offset: number, limit = 20) {
  return useQuery({
    queryKey: ["scans", offset, limit],
    queryFn: () => api<Page<Scan>>(`/scans${toQuery({ limit, offset })}`),
    placeholderData: keepPreviousData,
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
    onSuccess: () => client.invalidateQueries({ queryKey: ["scans"] }),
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
  offset: number;
}

export function useFindings(scanId: string, filters: FindingQuery, enabled: boolean) {
  return useQuery({
    queryKey: ["findings", scanId, filters],
    queryFn: () =>
      api<FindingPage>(
        `/scans/${encodeURIComponent(scanId)}/findings${toQuery({
          severity: filters.severity,
          category: filters.category,
          tool: filters.tool,
          q: filters.q || undefined,
          limit: 50,
          offset: filters.offset,
        })}`,
      ),
    enabled,
    placeholderData: keepPreviousData,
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
      api<Page<Dependency>>(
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
