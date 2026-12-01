import { Bell } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { PAGE_SIZE, useNotifications, useReadNotification } from "../api/accountReviews";
import { useConsole } from "./ConsoleUI";

export function NotificationBell({ isAdmin }: { isAdmin: boolean }) {
  const [offset, setOffset] = useState(0);
  const notifications = useNotifications(offset);
  const read = useReadNotification();
  const { toast } = useConsole();
  const unread = notifications.data?.unread_count ?? 0;

  return (
    <div className="relative">
      <span className="sr-only" aria-live="polite" aria-atomic="true">{unread} unread notifications</span>
      <details onToggle={(event) => { if (!event.currentTarget.open) setOffset(0); }}>
        <summary className="control list-none" aria-label="Notifications">
          <Bell size={16} aria-hidden="true" />
          {unread > 0 && <span aria-hidden="true" className="font-mono text-xs text-accent">{unread}</span>}
        </summary>
        <div className="card motion-in absolute right-0 z-20 mt-2 grid w-64 gap-3 sm:w-80">
          <h2 className="font-semibold">Notifications</h2>
          {notifications.isPending && <p role="status">Loading notifications…</p>}
          {notifications.isError && <p role="alert">Could not load notifications.</p>}
          {notifications.data?.items.length === 0 && <p className="text-sm text-muted">No notifications on this page.</p>}
          <ul className="grid max-h-72 gap-2 overflow-y-auto">
            {notifications.data?.items.map((item) => (
              <li key={item.id} className="border-b border-rule pb-2 text-sm">
                <p>New access request</p>
                <time className="text-muted" dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
                {item.read_at === null && (
                  <button type="button" className="control ml-2" disabled={read.isPending} onClick={() =>
                    read.mutate(item.id, { onError: () => toast("Could not mark notification as read.", "error") })
                  }>Mark as read</button>
                )}
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap gap-2">
            {offset > 0 && <button className="control" onClick={() => setOffset(offset - PAGE_SIZE)}>Previous</button>}
            {notifications.data?.items.length === PAGE_SIZE &&
              <button className="control" onClick={() => setOffset(offset + PAGE_SIZE)}>Next</button>}
            {isAdmin && <Link className="control" to="/admin/registrations" onClick={(event) => {
              const panel = event.currentTarget.closest("details");
              if (panel) panel.open = false;
            }}>Access requests</Link>}
          </div>
        </div>
      </details>
    </div>
  );
}
