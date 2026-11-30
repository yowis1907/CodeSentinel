import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";

import { renderApp } from "./render";
import { API, finding, findingPage, scan, server } from "./server";

describe("scan detail", () => {
  it("shows progress while running and keeps polling until finished", async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/scans/s1`, () => {
        calls += 1;
        return HttpResponse.json(calls < 2 ? scan({ status: "running", progress: 40 }) : scan());
      }),
    );
    renderApp("/scans/s1");
    expect(await screen.findByRole("progressbar", { name: "Scan progress" })).toHaveAttribute("value", "40");
    expect(await screen.findByRole("heading", { name: "Issues found" }, { timeout: 4000 })).toBeInTheDocument();
    const settled = calls;
    await new Promise((r) => setTimeout(r, 2500));
    expect(calls).toBe(settled); // polling stopped once the scan finished
    // Up to two poll intervals plus the 2.5 s quiet check exceed the 5 s default.
  }, 10_000);

  it("explains a failed scan", async () => {
    server.use(
      http.get(`${API}/scans/s1`, () => HttpResponse.json(scan({ status: "failed", error_code: "unsafe_archive_path" }))),
    );
    renderApp("/scans/s1");
    expect(await screen.findByRole("alert")).toHaveTextContent("contained unsafe paths and was rejected");
    expect(screen.queryByRole("link", { name: "Download JSON report" })).not.toBeInTheDocument();
  });

  it("never presents an incomplete analysis as clean", async () => {
    server.use(
      http.get(`${API}/scans/s1`, () =>
        HttpResponse.json(
          scan({
            status: "partial",
            risk: { overall: 0, security: 0, secrets: 0, dependencies: 0, quality: 0, assessment: "analysis_incomplete", model_version: 1 },
          }),
        ),
      ),
      http.get(`${API}/scans/s1/findings`, () => HttpResponse.json(findingPage([]))),
    );
    renderApp("/scans/s1");
    expect(await screen.findByRole("heading", { name: "Analysis incomplete" })).toBeInTheDocument();
    expect(screen.getByText(/risk score is a lower bound/)).toBeInTheDocument();
  });

  it("shows the OSV snapshot date and incomplete license coverage", async () => {
    const builtAt = "2026-11-26T12:00:00+00:00";
    const entry = { status: "failed" as const, version: null, findings: 0, duration_ms: 10, dropped: 0 };
    server.use(http.get(`${API}/scans/s1`, () => HttpResponse.json(scan({
      status: "partial",
      coverage: {
        osv_database_built_at: builtAt,
        analyzers: {
          "osv-scanner": { ...entry, error: "osv_database_unavailable" },
          "deps.dev": { ...entry, error: "license_lookup_unavailable" },
        },
      },
    }))));
    renderApp("/scans/s1?tab=coverage");
    expect(await screen.findByText("OSV database missing or stale")).toBeInTheDocument();
    expect(screen.getByText("Some licenses could not be checked")).toBeInTheDocument();
    expect(screen.getByText("2026-11-26 UTC")).toHaveAttribute("datetime", builtAt);
  });

  it("filters findings by severity through the API", async () => {
    const queries: string[] = [];
    server.use(
      http.get(`${API}/scans/s1/findings`, ({ request }) => {
        queries.push(new URL(request.url).search);
        return HttpResponse.json(findingPage());
      }),
    );
    renderApp("/scans/s1");
    await userEvent.click(await screen.findByRole("button", { name: /^High/ }));
    await waitFor(() => expect(queries.at(-1)).toContain("severity=high"));
    expect(screen.getByRole("button", { name: /^High/ })).toHaveAttribute("aria-pressed", "true");
  });

  it("opens finding details in a dialog, closes with the button, and only links to https", async () => {
    const { container } = renderApp("/scans/s1");
    await userEvent.click(await screen.findByRole("button", { name: finding.title }));
    const dialog = screen.getByRole("dialog", { name: finding.title });
    expect(dialog).toHaveAttribute("open");
    expect(dialog).toHaveTextContent("token = '[REDACTED]'");
    expect(screen.getByRole("link", { name: "Rule documentation" })).toHaveAttribute(
      "href",
      "https://bandit.readthedocs.io/x",
    );
    const results = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations.map((v) => v.id)).toEqual([]);
    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(dialog).not.toHaveAttribute("open");
  });

  it("labels AI findings as unverified", async () => {
    server.use(
      http.get(`${API}/scans/s1/findings`, () =>
        HttpResponse.json(findingPage([{ ...finding, id: "f2", source: "ai", tool: "ai-review", title: "AI suggestion: x" }])),
      ),
    );
    renderApp("/scans/s1");
    expect(await screen.findByText("AI suggestion")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "AI suggestion: x" }));
    expect(screen.getByRole("dialog")).toHaveTextContent("not verified");
  });

  it("saves a finding status with its reason", async () => {
    let status = "open";
    const requests: unknown[] = [];
    server.use(
      http.get(`${API}/scans/s1/findings`, () =>
        HttpResponse.json(findingPage([{ ...finding, status }])),
      ),
      http.patch(`${API}/scans/s1/findings/${finding.id}`, async ({ request }) => {
        requests.push(await request.json());
        status = "false_positive";
        return HttpResponse.json({ ...finding, status });
      }),
      http.get(`${API}/scans/s1/findings/${finding.id}/history`, () => HttpResponse.json(
        status === "open" ? [] : [{
          id: "h1", old_status: "open", new_status: status,
          reason: "Safe fixture", created_at: "2026-11-25T12:00:00Z",
        }],
      )),
    );
    renderApp("/scans/s1");
    await userEvent.click(await screen.findByRole("button", { name: finding.title }));
    await userEvent.selectOptions(screen.getByLabelText("New status"), "false_positive");
    await userEvent.type(screen.getByLabelText("Reason"), "Safe fixture");
    await userEvent.click(screen.getByRole("button", { name: "Save status" }));
    await waitFor(() => expect(screen.getByRole("dialog")).toHaveTextContent("false positive"));
    expect(requests).toEqual([{ status: "false_positive", reason: "Safe fixture" }]);
    const history = within(screen.getByRole("region", { name: "Status history" }));
    expect(await history.findByText("Safe fixture")).toBeInTheDocument();
    expect(history.getByText("open → false positive")).toBeInTheDocument();
    expect(history.getByRole("time")).toHaveAttribute("datetime", "2026-11-25T12:00:00Z");
    await userEvent.click(screen.getByText("Downloads"));
    expect(screen.getByRole("link", { name: "Download SARIF" })).toHaveAttribute(
      "href", "/api/v1/scans/s1/sarif",
    );
  });

  it("supports arrow-key navigation between result tabs", async () => {
    renderApp("/scans/s1");
    const findingsTab = await screen.findByRole("tab", { name: /Findings/ });
    findingsTab.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: /Dependencies/ })).toHaveFocus();
    expect(screen.getByRole("tab", { name: /Dependencies/ })).toHaveAttribute("aria-selected", "true");
  });
});
