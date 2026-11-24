import { HttpResponse, http } from "msw";
import { describe, expect, it } from "vitest";

import { ApiError, api, readCookie, toQuery } from "../api/client";
import { API, server } from "./server";

describe("api client", () => {
  it("sends the CSRF cookie value as a header on unsafe requests only", async () => {
    document.cookie = "cs_csrf=tok%3Dabc; path=/";
    const seen: Record<string, string | null> = {};
    server.use(
      http.post(`${API}/scans`, ({ request }) => {
        seen.post = request.headers.get("X-CSRF-Token");
        return HttpResponse.json({ ok: true }, { status: 202 });
      }),
      http.get(`${API}/scans`, ({ request }) => {
        seen.get = request.headers.get("X-CSRF-Token");
        return HttpResponse.json({ items: [] });
      }),
    );
    await api("/scans", { method: "POST", body: { repository_url: "x" } });
    await api("/scans");
    expect(seen.post).toBe("tok=abc");
    expect(seen.get).toBeNull();
  });

  it("raises ApiError with the API's detail code and Retry-After", async () => {
    server.use(
      http.post(`${API}/auth/login`, () =>
        HttpResponse.json({ detail: "Too many requests" }, { status: 429, headers: { "Retry-After": "30" } }),
      ),
    );
    const error = await api("/auth/login", { method: "POST", body: {} }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 429, code: "Too many requests", retryAfter: 30 });
  });

  it("maps FastAPI validation errors to a generic code", async () => {
    server.use(http.post(`${API}/scans`, () => HttpResponse.json({ detail: [{ loc: ["body"] }] }, { status: 422 })));
    await expect(api("/scans", { method: "POST", body: {} })).rejects.toMatchObject({ code: "validation_error" });
  });

  it("returns null for 204 responses", async () => {
    server.use(http.post(`${API}/auth/logout`, () => new HttpResponse(null, { status: 204 })));
    await expect(api("/auth/logout", { method: "POST" })).resolves.toBeNull();
  });

  it("reads cookies and builds repeated query parameters", () => {
    expect(readCookie("b", "a=1; b=two%20words; c=3")).toBe("two words");
    expect(readCookie("missing", "a=1")).toBeNull();
    expect(toQuery({ severity: ["high", "low"], q: "", limit: 50 })).toBe("?severity=high&severity=low&limit=50");
  });
});
