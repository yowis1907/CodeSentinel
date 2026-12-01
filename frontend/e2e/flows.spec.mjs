import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const fixtureToken = "ghp_" + "Zx9Qw3Er7Ty1Ui5Op2As6Df8Gh4Jk0Lm3Nb7V";
const password = "fixture-password-only";
const root = fileURLToPath(new URL("../../", import.meta.url));
const compose = ["compose", ...(process.env.COMPOSE_PROJECT_NAME ? ["-p", process.env.COMPOSE_PROJECT_NAME] : []), "-f", "docker-compose.yml", "-f", "docker-compose.e2e.yml"];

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

const adminEmail = `fixture-admin-${randomUUID()}@example.com`;

test.beforeAll(() => {
  docker(["exec", "-T", "api", "python", "-m", "app.cli", "create-admin", "--email", adminEmail], password + "\n");
});

async function fillAuth(page, email, button) {
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: button }).click();
  await expect(page).toHaveURL(new URL(button === "Create account" ? "/register/pending" : "/", page.url()).href);
}

async function requestAccess(page) {
  const email = `fixture-${randomUUID()}@example.com`;
  await page.goto("/register");
  await fillAuth(page, email, "Create account");
  return email;
}

async function signInAdmin(browser, page) {
  const admin = await browser.newPage({ baseURL: new URL(page.url()).origin });
  await admin.goto("/login");
  await fillAuth(admin, adminEmail, "Sign in");
  return admin;
}

async function register(page) {
  const email = await requestAccess(page);
  const admin = await signInAdmin(page.context().browser(), page);
  try {
    const accounts = await admin.request.get("/api/v1/admin/registrations");
    await expect(accounts).toBeOK();
    const account = (await accounts.json()).find((item) => item.email === email);
    expect(account).toBeDefined();
    const csrf = (await admin.context().cookies()).find((cookie) => cookie.name === "cs_csrf");
    await expect(await admin.request.post(`/api/v1/admin/registrations/${account.id}/approve`, {
      headers: { "X-CSRF-Token": csrf.value },
    })).toBeOK();
  } finally {
    await admin.close();
  }
  await page.goto("/login");
  await fillAuth(page, email, "Sign in");
  await page.getByRole("navigation", { name: "Main", exact: true }).getByRole("link", { name: "Scans" }).click();
  return email;
}

async function accessible(page) {
  await page.bringToFront();
  await page.evaluate(() => Promise.race([
    Promise.allSettled(document.getAnimations()
      .filter((animation) => animation.playState === "running" &&
        (animation.effect?.getComputedTiming().endTime ?? Infinity) < 1000)
      .map((animation) => animation.finished)),
    new Promise((resolve) => setTimeout(resolve, 1000)),
  ]));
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

test("admin sees access notifications and approves or rejects registrations", async ({ page, browser }) => {
  const approved = await requestAccess(page);
  const admin = await signInAdmin(browser, page);
  try {
    await admin.getByLabel("Notifications").click();
    await expect(admin.getByText("New access request").first()).toBeVisible();
    await admin.getByRole("link", { name: "Access requests", exact: true }).last().click();
    const approvedRow = admin.getByRole("listitem").filter({ hasText: approved });
    await approvedRow.getByRole("button", { name: "Approve" }).click();
    await admin.getByRole("button", { name: "Confirm approval" }).click();
    await expect(admin.getByText("Access approved.")).toBeVisible();
    await page.goto("/login");
    await fillAuth(page, approved, "Sign in");

    const rejected = await requestAccess(page);
    await admin.reload();
    const rejectedRow = admin.getByRole("listitem").filter({ hasText: rejected });
    await rejectedRow.getByRole("button", { name: "Reject" }).click();
    await expect(admin.getByRole("button", { name: "Confirm rejection" })).toBeDisabled();
    await admin.getByLabel("Reason").fill("Fixture rejection");
    await admin.getByRole("button", { name: "Confirm rejection" }).click();
    await expect(admin.getByText("Access rejected.")).toBeVisible();
    await page.goto("/login");
    await page.getByLabel("Email").fill(rejected);
    await page.getByLabel("Password", { exact: true }).fill(password);
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("alert")).toHaveText("Your access request was rejected.");
  } finally {
    await admin.close();
  }
});

test("registers, signs out, and signs back in with accessible pages", async ({ page }) => {
  const email = await register(page);
  await accessible(page);
  await page.getByLabel("Account menu").click();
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
  await expect(page.getByRole("progressbar", { name: "Scan progress" })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("Downloads", { exact: true })).toBeVisible({ timeout: 45_000 });
  await page.getByText("Downloads", { exact: true }).click();
  await expect(page.getByRole("link", { name: "Download SBOM" })).toBeVisible();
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
  const report = await download(page, "Download JSON report");
  expect(report.scan.status).toBe("completed");
  expect(report.findings.some(({ rule_id }) => rule_id === "GHSA-jjg7-2v4v-x38h")).toBe(true);
  expect((await download(page, "Download SBOM")).bomFormat).toBe("CycloneDX");

  await disclosure.click();
  await dialog.getByLabel("New status").selectOption("false_positive");
  await dialog.getByLabel("Reason").fill("Synthetic credential fixture");
  await dialog.getByRole("button", { name: "Save status" }).click();
  await expect(dialog.getByText("Finding status saved")).toBeVisible();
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
  expect(docker(["logs", "--no-color", "api", "worker", "launcher"]).includes(fixtureToken), "fixture token in service logs").toBe(false);
  const scanId = new URL(scanUrl).pathname.split("/").at(-1);
  docker(["exec", "-T", "worker", "sh", "-c",
    'test ! -e "/workspaces/$1" && test ! -e "/results/$1"', "check-cleanup", scanId]);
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

test("checks both themes, reduced motion, responsive layout and drawer focus", async ({ page, browser }, testInfo) => {
  test.setTimeout(150_000);
  await register(page);
  await page.getByLabel("Public GitHub repository").fill("https://github.com/fixture/offline");
  await page.getByRole("button", { name: "Start scan" }).click();
  const finding = page.getByRole("button", { name: /possible secret/i }).first();
  await expect(finding).toBeVisible({ timeout: 45_000 });
  const scanPath = new URL(page.url()).pathname;
  await page.goto("/scans");
  await page.getByLabel("Public GitHub repository").fill("https://github.com/fixture/offline");
  await page.getByRole("button", { name: "Start scan" }).click();
  await expect(finding).toBeVisible({ timeout: 45_000 });
  await page.getByLabel("Group findings").selectOption("file");
  const groups = page.getByRole("region", { name: "Finding groups" });
  const settings = groups.getByRole("button", { name: /src\/settings\.py/ });
  await expect(settings).toBeVisible();
  await accessible(page);
  await settings.click();
  await expect(finding).toBeVisible();
  await expect(page).toHaveURL(/groupValue=src%2Fsettings\.py/);
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const theme of ["dark", "light"]) {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.evaluate((selected) => localStorage.setItem("cs-theme", selected), theme);
    for (const [name, path] of [["overview", "/"], ["scans", "/scans"], ["scan", scanPath], ["coverage", scanPath + "?tab=coverage"], ["dependencies", scanPath + "?tab=dependencies"], ["login", "/login"], ["register", "/register"]]) {
      await page.goto(path);
      await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      if (path === "/") {
        const trend = page.getByRole("group", { name: "Risk trend over 2 scans" });
        await expect(trend).toBeVisible();
        const point = trend.getByRole("link").first();
        await point.focus();
        await expect(page.getByRole("tooltip")).toBeVisible();
        await point.blur();
      }
      if (path === scanPath) await expect(finding).toBeVisible();
      if (name === "dependencies") await expect(page.getByText("Total packages")).toBeVisible();
      for (const width of [375, 768, 1024, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        expect(await page.evaluate(() => document.documentElement.scrollWidth), name + " at " + width).toBeLessThanOrEqual(width);
      }
      await accessible(page);
      if (name === "overview") {
        const ratios = await page.evaluate(() => {
          const probe = document.createElement("span");
          document.body.append(probe);
          function luminance(token) {
            probe.style.color = "var(" + token + ")";
            const [r, g, b] = getComputedStyle(probe).color.match(/\d+(?:\.\d+)?/g).map(Number).map((value) => {
              const s = value / 255;
              return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
            });
            return r * 0.2126 + g * 0.7152 + b * 0.0722;
          }
          const pairs = [["--color-ink", "--color-panel"], ["--color-muted", "--color-panel"], ["--on-action", "--action"]];
          const values = pairs.map(([x, y]) => {
            const [a, b] = [luminance(x), luminance(y)].sort((a, b) => a - b);
            return (b + 0.05) / (a + 0.05);
          });
          probe.remove();
          return values;
        });
        expect(Math.min(...ratios)).toBeGreaterThanOrEqual(4.5);
      }
      if (process.env.E2E_SCREENSHOTS) {
        await page.screenshot({ path: join(root, "docs", "screenshots", name + "-" + theme + ".png"), fullPage: true, animations: "disabled" });
      }
    }
    await page.goto(scanPath);
    await finding.click();
    const drawer = page.getByRole("dialog");
    await expect(drawer).toBeVisible();
    expect(await drawer.evaluate((el) => getComputedStyle(el).animationName)).toBe("none");
    for (let n = 0; n < 12; n++) {
      await page.keyboard.press("Tab");
      const inside = await drawer.evaluate((el) => el.contains(document.activeElement) || document.activeElement === document.body);
      expect(inside).toBe(true);
    }
    const save = drawer.getByRole("button", { name: "Save status" });
    await save.focus();
    await expect(save).toBeFocused();
    expect(await save.evaluate((button) => {
      const scroller = button.closest(".overflow-y-auto");
      return scroller.getBoundingClientRect().bottom - button.getBoundingClientRect().bottom;
    })).toBeGreaterThanOrEqual(5);
    if (process.env.E2E_SCREENSHOTS) {
      await page.screenshot({ path: join(root, "docs", "screenshots", "finding-" + theme + ".png"), animations: "disabled" });
    }
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();
    await expect(finding).toBeFocused();
  }
  if (process.env.E2E_SCREENSHOTS) {
    const context = await browser.newContext({
      baseURL: new URL(page.url()).origin,
      storageState: await page.context().storageState(),
      viewport: { width: 1440, height: 900 },
      reducedMotion: "no-preference",
      recordVideo: { dir: testInfo.outputPath("motion"), size: { width: 1280, height: 800 } },
    });
    const demo = await context.newPage();
    const video = demo.video();
    try {
      await demo.goto("/");
      const card = demo.getByRole("link", { name: /latest risk/i });
      await card.hover();
      await demo.waitForTimeout(600);
      await card.click();
      const coverage = demo.getByRole("tab", { name: "Coverage" });
      await expect(coverage).toBeVisible();
      await demo.evaluate(() => {
        const panel = document.querySelector("[role=tabpanel]");
        const start = document.startViewTransition.bind(document);
        document.startViewTransition = (update) => {
          const before = panel.getAttribute("aria-labelledby");
          const transition = start(update);
          window.coverageCrossfade = transition.ready.then(() => ({
            changed: panel.getAttribute("aria-labelledby") !== before,
            running: document.getAnimations().some((animation) =>
              animation.effect?.pseudoElement === "::view-transition-old(scan-results)"),
          }));
          return transition;
        };
      });
      await coverage.click();
      await expect(coverage).toHaveAttribute("aria-selected", "true");
      await expect.poll(() => demo.evaluate(() => window.coverageCrossfade)).toEqual({ changed: true, running: true });
      await demo.waitForTimeout(450);
      await demo.getByRole("tab", { name: /findings/i }).click();
      await demo.waitForTimeout(600);
    } finally {
      await context.close();
    }
    await video.saveAs(join(root, "docs", "screenshots", "console-motion.webm"));
  }

});
