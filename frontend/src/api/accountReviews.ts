import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, toQuery } from "./client";
import type { User } from "./types";

export type ApprovalStatus = "pending" | "approved" | "rejected";
type Registration = User & { approval_status: ApprovalStatus };
type Notification = { id: string; kind: string; created_at: string; read_at: string | null };
type NotificationPage = { items: Notification[]; unread_count: number };

export const PAGE_SIZE = 25;

export function useRegistrations(status: ApprovalStatus, offset: number, enabled: boolean) {
  return useQuery({
    queryKey: ["registrations", status, offset],
    queryFn: ({ signal }) => api<Registration[]>(
      "/admin/registrations" + toQuery({ status, offset, limit: PAGE_SIZE }), { signal },
    ),
    enabled,
  });
}

export function useReviewRegistration() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action, reason }: { id: string; action: "approve" | "reject"; reason: string }) =>
      api<null>(`/admin/registrations/${encodeURIComponent(id)}/${action}`, {
        method: "POST",
        body: action === "reject" ? { reason } : undefined,
      }),
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ["registrations"] });
      void client.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

export function useNotifications(offset: number) {
  return useQuery({
    queryKey: ["notifications", offset],
    queryFn: ({ signal }) => api<NotificationPage>(
      "/notifications" + toQuery({ offset, limit: PAGE_SIZE }), { signal },
    ),
    refetchInterval: 30_000,
  });
}

export function useReadNotification() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<null>(`/notifications/${encodeURIComponent(id)}/read`, { method: "POST" }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["notifications"] }),
  });
}
