import { check, sleep } from "k6";
import http from "k6/http";
import { Rate, Trend } from "k6/metrics";

const origin = __ENV.BASE_URL || "http://127.0.0.1:8080";
if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)) throw new Error("A local fixture stack is required");
const api = `${origin}/api/v1`;
const password = "fixture-password-only";
const errors = new Rate("endpoint_errors");
const latency = new Trend("endpoint_latency", true);
const json = { headers: { "Content-Type": "application/json" } };

export const options = {
  scenarios: {
    reads: { executor: "constant-vus", vus: 10, duration: "20s", exec: "read" },
    logins: { executor: "constant-arrival-rate", rate: 1, timeUnit: "5s", duration: "20s", preAllocatedVUs: 1, exec: "login" },
  },
  thresholds: {
    endpoint_errors: ["rate<0.01"],
    "endpoint_latency{endpoint:login}": ["p(95)<2000"],
    "endpoint_latency{endpoint:scan_list}": ["p(95)<500"],
    "endpoint_latency{endpoint:findings}": ["p(95)<500"],
    "endpoint_latency{endpoint:report}": ["p(95)<500"],
  },
};

function record(endpoint, response) {
  const ok = check(response, { [`${endpoint} returned 200`]: (r) => r.status === 200 });
  errors.add(!ok, { endpoint });
  latency.add(response.timings.duration, { endpoint });
}

export function setup() {
  const email = `load-${Date.now()}@example.com`;
  const credentials = JSON.stringify({ email, password });
  if (http.post(`${api}/auth/register`, credentials, json).status !== 201) {
    throw new Error("Fixture registration failed");
  }
  const loggedIn = http.post(`${api}/auth/login`, credentials, json);
  if (loggedIn.status !== 200) throw new Error("Fixture login failed");
  const session = loggedIn.cookies.cs_session[0].value;
  const csrf = loggedIn.cookies.cs_csrf[0].value;
  const headers = { ...json.headers, Cookie: `cs_session=${session}`, "X-CSRF-Token": csrf };
  const started = http.post(`${api}/scans`,
    JSON.stringify({ repository_url: "https://github.com/fixture/offline" }), { headers });
  if (started.status !== 202) throw new Error("Fixture scan was not queued");
  const id = started.json("id");
  for (let attempt = 0; attempt < 30; attempt += 1) {
    const status = http.get(`${api}/scans/${id}`, { headers }).json("status");
    if (status === "completed") return { email, session, id };
    if (status === "failed" || status === "partial") throw new Error("Fixture scan did not complete");
    sleep(1);
  }
  throw new Error("Fixture scan timed out");
}

export function login({ email }) {
  record("login", http.post(`${api}/auth/login`, JSON.stringify({ email, password }), json));
}

export function read({ session, id }) {
  const headers = { Cookie: `cs_session=${session}` };
  record("scan_list", http.get(`${api}/scans?limit=20&offset=0`, { headers }));
  record("findings", http.get(`${api}/scans/${id}/findings?limit=20&offset=${__ITER % 2}`, { headers }));
  if (__ITER % 4 === 0) record("report", http.get(`${api}/scans/${id}/report`, { headers }));
  sleep(1.1);
}
