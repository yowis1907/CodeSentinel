import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { afterEach, expect, it } from "vitest";
import { renderApp } from "./render";
import { API, finding, findingPage, server } from "./server";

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
