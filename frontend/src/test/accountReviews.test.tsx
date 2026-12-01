import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { expect, it, vi } from "vitest";

import { renderApp } from "./render";
import { API, server, user } from "./server";

it("denies direct access and hides the page from regular users", async () => {
  renderApp("/admin/registrations");
  expect(await screen.findByRole("heading", { name: /403/ })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Access requests" })).not.toBeInTheDocument();
});

it("shows and marks an unread access notification", async () => {
  let unread = 1;
  server.use(
    http.get(`${API}/notifications`, () => HttpResponse.json({
      unread_count: unread,
      items: [{ id: "n1", kind: "access_request", created_at: user.created_at, read_at: unread ? null : user.created_at }],
    })),
    http.post(`${API}/notifications/n1/read`, () => {
      unread = 0;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  renderApp("/");
  await userEvent.click(await screen.findByLabelText("Notifications"));
  expect(await screen.findByText("1 unread notifications")).toBeInTheDocument();
  await userEvent.click(await screen.findByRole("button", { name: "Mark as read" }));
  expect(await screen.findByText("0 unread notifications")).toBeInTheDocument();
});

it("confirms approval and requires a reason for rejection", async () => {
  let reviewed = false;
  server.use(
    http.get(`${API}/auth/me`, () => HttpResponse.json({ ...user, role: "admin" })),
    http.get(`${API}/admin/registrations`, ({ request }) => HttpResponse.json(
      new URL(request.url).searchParams.get("status") === "pending" && !reviewed
        ? [{ ...user, id: "p1", approval_status: "pending" }] : [],
    )),
    http.post(`${API}/admin/registrations/p1/approve`, () => {
      reviewed = true;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  const show = vi.spyOn(HTMLDialogElement.prototype, "showModal").mockImplementation(function (this: HTMLDialogElement) {
    this.open = true;
  });
  const close = vi.spyOn(HTMLDialogElement.prototype, "close").mockImplementation(function (this: HTMLDialogElement) {
    this.open = false;
  });
  try {
    renderApp("/admin/registrations");
    await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByRole("button", { name: "Confirm rejection" })).toBeDisabled();
    await userEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    await userEvent.click(within(dialog).getByRole("button", { name: "Confirm approval" }));
    expect(await screen.findByText("Access approved.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Approved" }));
    expect(await screen.findByText("No approved requests on this page.")).toBeInTheDocument();
  } finally {
    show.mockRestore();
    close.mockRestore();
  }
});
