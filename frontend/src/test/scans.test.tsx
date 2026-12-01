import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { HttpResponse, delay, http } from "msw";
import { describe, expect, it } from "vitest";

import { renderApp } from "./render";
import { API, scan, server } from "./server";

async function expectNoAxeViolations(container: HTMLElement) {
  // Colour contrast needs real layout; it is checked manually in a browser.
  const results = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
  expect(results.violations.map((v) => `${v.id}: ${v.help}`)).toEqual([]);
}

describe("scans list and new scan form", () => {
  it("lists scans with status and an honest result label", async () => {
    const { container } = renderApp("/scans");
    const row = (await screen.findByRole("link", { name: "octo/repo" }, { timeout: 5_000 })).closest("tr");
    expect(row).not.toBeNull();
    expect(within(row as HTMLElement).getByText("Completed")).toBeInTheDocument();
    expect(within(row as HTMLElement).getByText("Issues found")).toBeInTheDocument();
    expect(within(row as HTMLElement).getByText("21.7")).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("rejects non-GitHub URLs without calling the API", async () => {
    let calls = 0;
    server.use(http.post(`${API}/scans`, () => (calls++, HttpResponse.json(scan(), { status: 202 }))));
    renderApp("/scans");
    await userEvent.type(await screen.findByLabelText("Public GitHub repository"), "https://169.254.169.254/x");
    await userEvent.click(screen.getByRole("button", { name: "Start scan" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a GitHub repository URL");
    expect(calls).toBe(0);
  });

  it("starts exactly one scan on a double click and opens it", async () => {
    let calls = 0;
    let body: unknown;
    server.use(
      http.post(`${API}/scans`, async ({ request }) => {
        calls += 1;
        body = await request.json();
        await delay(50);
        return HttpResponse.json(scan({ id: "new1", status: "queued", progress: 0 }), { status: 202 });
      }),
      http.get(`${API}/scans/new1`, () => HttpResponse.json(scan({ id: "new1", status: "running", progress: 40 }))),
    );
    renderApp("/scans");
    await userEvent.type(await screen.findByLabelText("Public GitHub repository"), "https://github.com/octo/repo");
    await userEvent.click(screen.getByRole("checkbox", { name: "Add an AI review" }));
    await userEvent.dblClick(screen.getByRole("button", { name: /Start scan|Starting/ }));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/scans/new1"));
    expect(calls).toBe(1);
    expect(body).toEqual({ repository_url: "https://github.com/octo/repo", ai_review: true });
  });

  it("shows API errors in plain language", async () => {
    server.use(
      http.post(`${API}/scans`, () => HttpResponse.json({ detail: "ai_review_unavailable" }, { status: 422 })),
    );
    renderApp("/scans");
    await userEvent.type(await screen.findByLabelText("Public GitHub repository"), "https://github.com/octo/repo");
    await userEvent.click(screen.getByRole("button", { name: "Start scan" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("AI review is not configured on this server");
  });

  it("validates and sends an exact commit SHA", async () => {
    const requests: unknown[] = [];
    server.use(http.post(`${API}/scans`, async ({ request }) => {
      requests.push(await request.json());
      return HttpResponse.json(scan(), { status: 202 });
    }));
    renderApp("/scans");
    await userEvent.type(await screen.findByLabelText("Public GitHub repository"), "https://github.com/octo/repo");
    await userEvent.click(screen.getByText("Scan a specific commit"));
    const input = screen.getByLabelText("Commit SHA");
    await userEvent.type(input, "main");
    await userEvent.click(screen.getByRole("button", { name: "Start scan" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a full 40-character hexadecimal SHA.");
    expect(requests).toEqual([]);
    await userEvent.clear(input);
    await userEvent.type(input, "B".repeat(40));
    await userEvent.click(screen.getByRole("button", { name: "Start scan" }));
    await waitFor(() => expect(requests).toEqual([{
      repository_url: "https://github.com/octo/repo", ai_review: false, commit_sha: "b".repeat(40),
    }]));
  });
});
