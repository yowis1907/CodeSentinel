import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const fixtureToken = "ghp_" + "Zx9Qw3Er7Ty1Ui5Op2As6Df8Gh4Jk0Lm3Nb7V";
const password = "fixture-password-only";
const root = fileURLToPath(new URL("../../", import.meta.url));
const compose = ["compose", "-f", "docker-compose.yml", "-f", "docker-compose.e2e.yml"];

function docker(args, input) {
  return execFileSync("docker", [...compose, ...args], {
    cwd: root, input, encoding: "utf-8", maxBuffer: 8 * 1024 * 1024, stdio: ["pipe", "pipe", "pipe"],
  });
}

test.beforeEach(async ({ context, baseURL }) => {
  await context.route("**/*", (route) => (
    new URL(route.request().url()).origin === new URL(baseURL).origin
      ? route.continue()
      : route.abort()
  ));
});

async function fillAuth(page, email, button) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: button }).click();
  await expect(page).toHaveURL(/\/scans$/);
}

async function register(page) {
  const email = `fixture-${randomUUID()}@example.com`;
  await page.goto("/register");
  await fillAuth(page, email, "Create account");
  return email;
}

async function accessible(page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  expect(violations.map(({ id, nodes }) => ({ id, targets: nodes.map(({ target }) => target) }))).toEqual([]);
}

async function download(page, name) {
  const ready = page.waitForEvent("download");
  await page.getByRole("link", { name }).click();
  const file = await ready;
  const content = await readFile(await file.path(), "utf-8");
  expect(content.includes(fixtureToken), "fixture token in a download").toBe(false);
  return JSON.parse(content);
}

test("registers, signs out, and signs back in with accessible pages", async ({ page }) => {
  const email = await register(page);
  await accessible(page);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login/);
  await accessible(page);
  await fillAuth(page, email, "Sign in");
});

test("scans, reviews, exports and enforces ownership without leaking the fixture token", async ({ page, browser }) => {
  const checked = [];
  page.on("response", (response) => {
    if (new URL(response.url()).pathname.startsWith("/api/") && response.status() !== 204 &&
        !response.headers()["content-disposition"]) {
      checked.push(response.text().then((body) => body.includes(fixtureToken)));
    }
  });
  await register(page);
  await page.getByLabel("Public GitHub repository").fill("https://github.com/fixture/offline");
  await page.getByRole("button", { name: "Start scan" }).click();
  await expect(page.getByRole("progressbar", { name: "Scan progress" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Download SBOM" })).toBeVisible({ timeout: 45_000 });
  const scanUrl = page.url();
  await accessible(page);

  const disclosure = page.getByRole("button", { name: /possible secret/i }).first();
  await disclosure.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  expect((await page.content()).includes(fixtureToken), "fixture token in the DOM").toBe(false);
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(disclosure).toBeFocused();

  const before = await download(page, "Download SARIF");
  const title = await disclosure.innerText();
  const reviewed = before.runs[0].results.find(({ message }) => message.text === title);
  expect(reviewed?.ruleId).toMatch(/^gitleaks\//);
  expect((await download(page, "Download JSON report")).scan.status).toBe("completed");
  expect((await download(page, "Download SBOM")).bomFormat).toBe("CycloneDX");

  await disclosure.click();
  await dialog.getByLabel("New status").selectOption("false_positive");
  await dialog.getByLabel("Reason").fill("Synthetic credential fixture");
  await dialog.getByRole("button", { name: "Save status" }).click();
  await expect(dialog.getByRole("region", { name: "Status history" })).toContainText("Synthetic credential fixture");
  expect((await page.content()).includes(fixtureToken), "fixture token in the updated DOM").toBe(false);
  await page.keyboard.press("Escape");
  const after = await download(page, "Download SARIF");
  expect(after.runs[0].results).toEqual(before.runs[0].results.filter((result) =>
    result.partialFingerprints["codesentinelFingerprint/v1"] !== reviewed.partialFingerprints["codesentinelFingerprint/v1"]));

  const other = await browser.newContext({ baseURL: new URL(scanUrl).origin });
  try {
    await other.route("**/*", (route) => new URL(route.request().url()).origin === new URL(scanUrl).origin
      ? route.continue() : route.abort());
    const visitor = await other.newPage();
    await register(visitor);
    const denied = visitor.waitForResponse((response) =>
      response.status() === 404 && response.url().includes("/api/v1/scans/"));
    await visitor.goto(scanUrl);
    await denied;
    await expect(visitor.getByRole("alert")).toContainText("This scan does not exist");
  } finally {
    await other.close();
  }
  expect(checked.length).toBeGreaterThan(0);
  expect((await Promise.all(checked)).some(Boolean), "fixture token in an API response").toBe(false);
  expect(docker(["logs", "--no-color", "api", "worker", "analyzer"]).includes(fixtureToken), "fixture token in service logs").toBe(false);
  const scanId = new URL(scanUrl).pathname.split("/").at(-1);
  docker(["exec", "-T", "worker", "sh", "-c",
    'test ! -e "/workspaces/$1" && test ! -e "/results/$1.json"', "check-cleanup", scanId]);
});

test("redirects an expired server session to sign-in", async ({ page }) => {
  const email = await register(page);
  docker(["exec", "-T", "postgres", "sh", "-c", 'psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v email="$1"', "psql", email],
    "UPDATE sessions SET expires_at = now() - interval '1 minute' WHERE user_id = (SELECT id FROM users WHERE email = :'email');\n");
  await page.reload();
  await expect(page).toHaveURL(/\/login\?next=%2Fscans/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

test("nginx sets security headers on HTML, API errors and oversized responses", async ({ request }) => {
  const responses = [
    await request.get("/"),
    await request.get("/api/v1/missing"),
    await request.post("/api/v1/auth/register", { data: "x".repeat(65_537) }),
  ];
  expect(responses.map((response) => response.status())).toEqual([200, 404, 413]);
  for (const response of responses) {
    const headers = response.headers();
    expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
    expect(headers["x-content-type-options"]).toBe("nosniff");
    expect(headers["referrer-policy"]).toBe("no-referrer");
    if (process.env.E2E_WEB_ENVIRONMENT === "production") {
      expect(headers["strict-transport-security"]).toBe("max-age=63072000; includeSubDomains");
    } else {
      expect(headers["strict-transport-security"]).toBeUndefined();
    }
  }
});
