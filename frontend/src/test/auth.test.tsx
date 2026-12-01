import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";

import { safeNext, validate } from "../pages/AuthPage";
import { renderApp } from "./render";
import { API, server, user } from "./server";

describe("sign-in", () => {
  it.each([
    [null, "/"],
    ["/scans/s1?tab=dependencies", "/scans/s1?tab=dependencies"],
    ["//evil.example.com", "/"],
    ["https://evil.example.com", "/"],
    ["/\\evil.example.com", "/"],
  ])("only redirects to same-site paths after login (%s)", (next, expected) => {
    expect(safeNext(next)).toBe(expected);
  });

  it("validates fields before calling the API", () => {
    expect(validate("register", "not-an-email", "short")).toEqual({
      email: "Enter an email address like you@example.com.",
      password: "Use at least 12 characters.",
    });
    expect(validate("login", "a@b.co", "x")).toEqual({});
  });

  it("reveals and re-masks the password without changing the value", async () => {
    renderApp("/login");
    const password = screen.getByLabelText("Password");
    await userEvent.type(password, "fixture password");
    await userEvent.click(screen.getByRole("button", { name: "Show password" }));
    expect(password).toHaveAttribute("type", "text");
    expect(password).toHaveValue("fixture password");
    await userEvent.click(screen.getByRole("button", { name: "Hide password" }));
    expect(password).toHaveAttribute("type", "password");
  });

  it("shows field errors and does not submit invalid input", async () => {
    let calls = 0;
    server.use(
      http.get(`${API}/auth/me`, () => HttpResponse.json({ detail: "Not authenticated" }, { status: 401 })),
      http.post(`${API}/auth/register`, () => {
        calls += 1;
        return HttpResponse.json({ status: "pending_approval" }, { status: 202 });
      }),
    );
    renderApp("/register");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Use at least 12 characters.")).toBeInTheDocument();
    expect(calls).toBe(0);
  });

  it("shows pending approval after sign-up without calling login", async () => {
    let logins = 0;
    server.use(
      http.post(`${API}/auth/register`, () => HttpResponse.json({ status: "pending_approval" }, { status: 202 })),
      http.post(`${API}/auth/login`, () => { logins += 1; return HttpResponse.json(user); }),
    );
    renderApp("/register");
    await userEvent.type(screen.getByLabelText("Email"), "alice@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "fixture-only password");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("heading", { name: "Awaiting admin approval" })).toBeInTheDocument();
    expect(logins).toBe(0);
  });

  it.each([
    ["account_pending", "Your account is awaiting admin approval."],
    ["account_rejected", "Your access request was rejected."],
  ])("explains %s when signing in", async (detail, message) => {
    server.use(http.post(`${API}/auth/login`, () => HttpResponse.json({ detail }, { status: 403 })));
    renderApp("/login");
    await userEvent.type(screen.getByLabelText("Email"), "alice@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "fixture-only password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it("explains wrong credentials without treating them as an expired session", async () => {
    server.use(
      http.post(`${API}/auth/login`, () =>
        HttpResponse.json({ detail: "Invalid email or password" }, { status: 401 }),
      ),
    );
    renderApp("/login");
    await userEvent.type(screen.getByLabelText("Email"), "alice@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong password!");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The email or password is incorrect.");
    expect(screen.getByTestId("location")).toHaveTextContent("/login");
  });

  it("redirects signed-out visitors to login and back to where they were going", async () => {
    let signedIn = false;
    server.use(
      http.get(`${API}/auth/me`, () =>
        signedIn ? HttpResponse.json(user) : HttpResponse.json({ detail: "Not authenticated" }, { status: 401 }),
      ),
      http.post(`${API}/auth/login`, () => {
        signedIn = true;
        return HttpResponse.json(user);
      }),
    );
    renderApp("/scans/s1");
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/login?next=%2Fscans%2Fs1"));
    await userEvent.type(screen.getByLabelText("Email"), "alice@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(screen.getByTestId("location")).toHaveTextContent("/scans/s1"));
  });

  it("sends the user to login with a notice when the session expires mid-use", async () => {
    let expired = false;
    server.use(
      http.get(`${API}/auth/me`, () =>
        expired ? HttpResponse.json({ detail: "Not authenticated" }, { status: 401 }) : HttpResponse.json(user),
      ),
      http.get(`${API}/scans`, () => {
        expired = true;
        return HttpResponse.json({ detail: "Not authenticated" }, { status: 401 });
      }),
    );
    renderApp("/scans");
    expect(await screen.findByText("Your session ended. Sign in again to continue.")).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("reason=expired");
  });
});
