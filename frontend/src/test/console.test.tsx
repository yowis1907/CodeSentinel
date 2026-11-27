import { render, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { afterEach, expect, it, vi } from "vitest";
import { CountUp } from "../components/CountUp";
import { renderApp } from "./render";
import { API, finding, findingPage, overview, scan, server } from "./server";

afterEach(() => localStorage.removeItem("cs-theme"));

it("offers a route back from an unknown page", () => {
  renderApp("/unknown");
  expect(screen.getByRole("heading", { name: "Page not found" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Back to overview" })).toHaveAttribute("href", "/");
});

it("loads account-wide totals from the overview API and persists the chosen theme", async () => {
  const mounted = renderApp("/");
  expect(await screen.findByText("Total scans")).toBeVisible();
  expect(await screen.findByRole("link", { name: /octo\/repo/ })).toBeVisible();
  expect(screen.getByRole("link", { name: /Total scans 150/ })).toBeVisible();
  expect(screen.getByRole("link", { name: /Repositories 22/ })).toBeVisible();
  expect(screen.getByRole("meter", { name: "high" })).toHaveAttribute("value", "27");
  await userEvent.click(screen.getByLabelText("Switch to light theme"));
  expect(document.documentElement.dataset.theme).toBe("light");
  expect(localStorage.getItem("cs-theme")).toBe("light");
  mounted.unmount();
  renderApp("/");
  expect(await screen.findByLabelText("Switch to dark theme")).toBeVisible();
});

it("opens the command palette and stores search and sort in the URL", async () => {
  const queries: URLSearchParams[] = [];
  server.use(http.get(API + "/scans", ({ request }) => {
    queries.push(new URL(request.url).searchParams);
    return HttpResponse.json({ items: [scan()], total: 41, limit: 20, offset: 0 });
  }));
  renderApp("/");
  await screen.findByText("Total scans");
  fireEvent.keyDown(window, { key: "k", ctrlKey: true });
  expect(screen.getByRole("dialog", { name: "Command palette" })).toBeVisible();
  await userEvent.type(screen.getByLabelText("Search scans"), "octo");
  await userEvent.click(screen.getByRole("button", { name: "Search" }));
  expect(screen.getByTestId("location")).toHaveTextContent("/scans?q=octo");
  await userEvent.selectOptions(screen.getByLabelText("Sort scans"), "risk_desc");
  await userEvent.selectOptions(screen.getByLabelText("Scan status"), "active");
  await waitFor(() => {
    const params = queries.at(-1);
    expect(params?.get("q")).toBe("octo");
    expect(params?.get("sort")).toBe("risk_desc");
    expect(params?.getAll("status")).toEqual(["queued", "running"]);
  });
  await userEvent.click(await screen.findByRole("button", { name: "Next" }));
  await waitFor(() => expect(queries.at(-1)?.get("offset")).toBe("20"));
  expect(screen.getByTestId("location")).toHaveTextContent("sort=risk_desc");
});

it("sorts findings, updates the URL, and opens the next row with J then Enter", async () => {
  const second = { ...finding, id: "f2", title: "Second finding", status: "resolved" };
  const queries: URLSearchParams[] = [];
  server.use(http.get(API + "/scans/s1/findings", ({ request }) => {
    const params = new URL(request.url).searchParams;
    queries.push(params);
    return HttpResponse.json(findingPage(params.has("status") ? [finding] : params.get("sort") === "title" ? [finding, second] : [second, finding]));
  }));
  renderApp("/scans/s1?severity=high");
  await screen.findByRole("button", { name: finding.title });
  await userEvent.click(screen.getByRole("button", { name: "Finding" }));
  expect(screen.getByTestId("location")).toHaveTextContent("findingSort=title");
  expect(screen.getByRole("columnheader", { name: "Finding" })).toHaveAttribute("aria-sort", "ascending");
  await waitFor(() => expect(queries.at(-1)?.get("sort")).toBe("title"));
  (await screen.findByRole("button", { name: finding.title })).focus();
  await userEvent.keyboard("j");
  expect(screen.getByRole("button", { name: second.title })).toHaveFocus();
  await userEvent.keyboard("{Enter}");
  expect(screen.getByRole("dialog", { name: second.title })).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Close" }));
  await userEvent.selectOptions(screen.getByLabelText("Finding status"), "open");
  await waitFor(() => expect(screen.queryByRole("button", { name: second.title })).not.toBeInTheDocument());
  expect(screen.getByTestId("location")).toHaveTextContent("findingStatus=open");
  expect(queries.at(-1)?.get("status")).toBe("open");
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
  server.use(http.get(API + "/overview", () => HttpResponse.json(overview([first, second]))));
  renderApp("/");
  const chart = await screen.findByRole("group", { name: "Risk trend over 2 scans" });
  expect(chart).toHaveAccessibleDescription(/21\.7 out of 100.*42\.0 out of 100/);
  const point = screen.getByRole("link", { name: /risk 21\.7/i });
  expect(point).toHaveAttribute("href", "/scans/s1");
  fireEvent.focus(point);
  expect(screen.getByRole("tooltip")).toHaveTextContent("\u2013 Risk 21.7 out of 100");
  expect(screen.getAllByRole("time", { hidden: true }).map((date) => date.getAttribute("datetime"))).toEqual([first.created_at, second.created_at]);
});

it("keeps the full finding path and line accessible in grouped rows", async () => {
  const path = "src/packages/internal/services/repositories/archive/very_long_module.py";
  const queries: URLSearchParams[] = [];
  server.use(
    http.get(API + "/scans/s1/findings/groups", ({ request }) => {
      const params = new URL(request.url).searchParams;
      expect(params.get("by")).toBe("file");
      expect(params.get("status")).toBe("open");
      expect(params.has("offset")).toBe(false);
      return HttpResponse.json({ by: "file", total: 1, items: [{ key: path, count: 51, max_severity: "high" }] });
    }),
    http.get(API + "/scans/s1/findings", ({ request }) => {
      const params = new URL(request.url).searchParams;
      queries.push(params);
      return HttpResponse.json({ ...findingPage([{ ...finding, file_path: path }]), total: 51 });
    }),
  );
  renderApp("/scans/s1?group=file&findingStatus=open");
  const groups = await screen.findByRole("region", { name: "Finding groups" });
  expect(await within(groups).findByRole("group", { name: path })).toHaveAttribute("title", path);
  await userEvent.click(within(groups).getByRole("button", { name: /51 findings/ }));
  const location = await screen.findByRole("group", { name: path + ":7" });
  expect(location).toHaveAttribute("title", path + ":7");
  expect(location).toHaveClass("file-location");
  expect(queries.at(-1)?.get("file")).toBe(path);
  await userEvent.click(screen.getByRole("button", { name: "Next" }));
  await waitFor(() => expect(queries.at(-1)?.get("offset")).toBe("50"));
});

it("shows whole-scan dependency counts even when the filtered page is empty", async () => {
  server.use(http.get(API + "/scans/s1/dependencies", () => HttpResponse.json({
    items: [], total: 0, limit: 100, offset: 0,
    summary: { total: 190, vulnerable: 2, unpinned: 17, direct: 6 },
  })));
  renderApp("/scans/s1?tab=dependencies");
  expect(await screen.findByText("190")).toBeVisible();
  expect(screen.getByText("17")).toBeVisible();
  expect(screen.getByText(/Unpinned dependencies may resolve/)).toBeVisible();
});
