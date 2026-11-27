import { render, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { afterEach, expect, it, vi } from "vitest";
import { CountUp } from "../components/CountUp";
import { renderApp } from "./render";
import { API, finding, findingPage, scan, server } from "./server";

afterEach(() => localStorage.removeItem("cs-theme"));

it("offers a route back from an unknown page", () => {
  renderApp("/unknown");
  expect(screen.getByRole("heading", { name: "Page not found" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Back to overview" })).toHaveAttribute("href", "/");
});

it("loads the overview from scan history and persists the chosen theme", async () => {
  const mounted = renderApp("/");
  expect(await screen.findByText("Total scans")).toBeVisible();
  expect(screen.getByRole("link", { name: /octo\/repo/ })).toBeVisible();
  await userEvent.click(screen.getByLabelText("Switch to light theme"));
  expect(document.documentElement.dataset.theme).toBe("light");
  expect(localStorage.getItem("cs-theme")).toBe("light");
  mounted.unmount();
  renderApp("/");
  expect(await screen.findByLabelText("Switch to dark theme")).toBeVisible();
});

it("opens the command palette and stores search and sort in the URL", async () => {
  renderApp("/");
  await screen.findByText("Total scans");
  fireEvent.keyDown(window, { key: "k", ctrlKey: true });
  expect(screen.getByRole("dialog", { name: "Command palette" })).toBeVisible();
  await userEvent.type(screen.getByLabelText("Search scans"), "octo");
  await userEvent.click(screen.getByRole("button", { name: "Search" }));
  expect(screen.getByTestId("location")).toHaveTextContent("/scans?q=octo");
  await userEvent.selectOptions(screen.getByLabelText("Sort scans"), "risk");
  expect(screen.getByTestId("location")).toHaveTextContent("sort=risk");
});

it("sorts findings, updates the URL, and opens the next row with J then Enter", async () => {
  const second = { ...finding, id: "f2", title: "Second finding", status: "resolved" };
  server.use(http.get(API + "/scans/s1/findings", () => HttpResponse.json(findingPage([second, finding]))));
  renderApp("/scans/s1?severity=high");
  const first = await screen.findByRole("button", { name: finding.title });
  await userEvent.click(screen.getByRole("button", { name: "Finding" }));
  expect(screen.getByTestId("location")).toHaveTextContent("findingSort=title");
  expect(screen.getByRole("columnheader", { name: "Finding" })).toHaveAttribute("aria-sort", "ascending");
  first.focus();
  await userEvent.keyboard("j");
  expect(screen.getByRole("button", { name: second.title })).toHaveFocus();
  await userEvent.keyboard("{Enter}");
  expect(screen.getByRole("dialog", { name: second.title })).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Close" }));
  await userEvent.selectOptions(screen.getByLabelText("Finding status"), "open");
  await waitFor(() => expect(screen.queryByRole("button", { name: second.title })).not.toBeInTheDocument());
  expect(screen.getByTestId("location")).toHaveTextContent("findingStatus=open");
});

it("shows the final number immediately with reduced motion", () => {
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
  const frame = vi.spyOn(window, "requestAnimationFrame");
  try {
    const view = render(<CountUp value={21.7} decimals={1} />);
    expect(screen.getByText("21.7")).toBeVisible();
    expect(frame).not.toHaveBeenCalled();
    view.unmount();
  } finally {
    frame.mockRestore();
    vi.unstubAllGlobals();
  }
});

it("explains why the risk trend is empty after one scored scan", async () => {
  renderApp("/");
  expect(await screen.findByText(/at least two scans with risk scores/i)).toBeVisible();
  expect(screen.queryByRole("group", { name: /risk trend over/i })).not.toBeInTheDocument();
});

it("plots two scores and exposes the summary and keyboard tooltip", async () => {
  const first = scan();
  const second = scan({ id: "s2", created_at: "2026-11-25T10:00:00Z", risk: { ...first.risk, overall: 42 } });
  server.use(http.get(API + "/scans", () => HttpResponse.json({ items: [second, first], total: 2, limit: 100, offset: 0 })));
  renderApp("/");
  const chart = await screen.findByRole("group", { name: "Risk trend over 2 scans" });
  expect(chart).toHaveAccessibleDescription(/21\.7 out of 100.*42\.0 out of 100/);
  const point = screen.getByRole("link", { name: /risk 21\.7/i });
  expect(point).toHaveAttribute("href", "/scans/s1");
  fireEvent.focus(point);
  expect(screen.getByRole("tooltip")).toHaveTextContent("Risk 21.7 out of 100");
});

it("keeps the full finding path and line accessible in grouped rows", async () => {
  const path = "src/packages/internal/services/repositories/archive/very_long_module.py";
  server.use(http.get(API + "/scans/s1/findings", () => HttpResponse.json(findingPage([{ ...finding, file_path: path }]))));
  renderApp("/scans/s1?group=file");
  expect(await screen.findByRole("group", { name: path })).toHaveAttribute("title", path);
  const location = screen.getByRole("group", { name: path + ":7" });
  expect(location).toHaveAttribute("title", path + ":7");
  expect(location).toHaveClass("file-location");
});
