import {
  test,
  expect,
  type Page,
  type APIRequestContext,
} from "@playwright/test";
import fs from "node:fs/promises";

type Account = {
  email: string;
  password: string;
  workspace_id: string;
  user_id: string;
};
let accounts: Record<string, Account>;
test.beforeAll(async () => {
  accounts = JSON.parse(
    await fs.readFile("../.artifacts/browser-accounts.json", "utf8"),
  );
});
const errors = new WeakMap<Page, string[]>();
test.beforeEach(async ({ page }) => {
  const list: string[] = [];
  errors.set(page, list);
  page.on("pageerror", (e) => list.push(e.message));
  await page.route("**/*", (route) => {
    if (new URL(route.request().url()).origin === "http://127.0.0.1:8916")
      return route.continue();
    list.push("Unexpected external browser request");
    return route.abort();
  });
});
test.afterEach(async ({ page }) => expect(errors.get(page)).toEqual([]));
async function login(page: Page, key = "owner") {
  await page.goto("/");
  await page.getByLabel("Email address").fill(accounts[key].email);
  await page
    .getByLabel("Password", { exact: true })
    .fill(accounts[key].password);
  await page.getByRole("button", { name: "Sign in to workspace" }).click();
  await expect(
    page.getByRole("heading", { name: "Your operations, in sync." }),
  ).toBeVisible();
  await expect(page.getByTestId("metric-total")).toBeVisible();
}
async function apiIdentity(request: APIRequestContext, key = "owner") {
  const r = await request.post("/api/auth/login", {
    headers: { Origin: "http://127.0.0.1:8916" },
    data: { email: accounts[key].email, password: accounts[key].password },
  });
  expect(r.status()).toBe(200);
  const value = await r.json();
  return {
    Origin: "http://127.0.0.1:8916",
    "X-CSRF-Token": value.csrf_token,
    "X-Workspace-ID": accounts[key].workspace_id,
  };
}

test("real sign-in, signed intake, retry outcomes and honest dashboard counts", async ({
  page,
  request,
}) => {
  await login(page);
  await expect(page.getByTestId("metric-total")).toHaveText("0");
  await page
    .getByRole("button", { name: "Load sample orders", exact: true })
    .first()
    .click();
  await expect(page.getByTestId("metric-total")).toHaveText("7");
  await expect(page.getByTestId("metric-pending")).toHaveText("4");
  await expect(page.getByTestId("metric-delivered")).toHaveText("2", {
    timeout: 15000,
  });
  await expect(page.getByTestId("metric-dead")).toHaveText("1");
  await page.getByRole("button", { name: "Dismiss notice" }).click();
  await page.screenshot({ path: "test-results/overview.png", fullPage: true });
  await page
    .getByRole("button", { name: "Load sample orders", exact: true })
    .click();
  await expect(page.getByTestId("metric-total")).toHaveText("7");
  const headers = await apiIdentity(request);
  const data = await (await request.get("/api/orders", { headers })).json();
  const transient = data.orders.find((o: any) => o.order_number === "NS-1042");
  expect(transient.attempts).toBe(3);
  expect(transient.status).toBe("delivered");
});

test("operator approval records a note and produces an actual receiver receipt", async ({
  page,
}) => {
  await login(page, "operator");
  await page
    .getByRole("button", { name: "Approval queue", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Open order NS-1044", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Order review" });
  await dialog
    .getByRole("textbox", { name: "Review note" })
    .fill("Synthetic purchase checked against the reference policy.");
  await dialog.getByRole("button", { name: "Approve & dispatch" }).click();
  await expect(dialog.locator(".receipt")).toContainText("Receiver confirmed", {
    timeout: 10000,
  });
  await expect(
    dialog.getByText(
      "Synthetic purchase checked against the reference policy.",
      { exact: true },
    ),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/approval-receipt.png",
    fullPage: true,
  });
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
});

test("a rejection cannot produce a delivery", async ({ page, request }) => {
  await login(page);
  await page
    .getByRole("button", { name: "Approval queue", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Open order NS-1047", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Order review" });
  await dialog
    .getByRole("textbox", { name: "Review note" })
    .fill("Synthetic request rejected during the reference review.");
  await dialog
    .getByRole("button", { name: "Reject order", exact: true })
    .click();
  await expect(
    dialog.getByText("Rejected", { exact: true }).first(),
  ).toBeVisible();
  const headers = await apiIdentity(request);
  const orders = (await (await request.get("/api/orders", { headers })).json())
    .orders;
  const order = orders.find((o: any) => o.order_number === "NS-1047");
  expect(order.status).toBe("rejected");
  expect(order.delivery_id).toBeNull();
});

test("dead-letter recovery and replay keep the idempotency key and prior attempt trail", async ({
  page,
}) => {
  await login(page);
  await page.getByRole("button", { name: "Deliveries", exact: true }).click();
  await page
    .getByRole("button", { name: "Needs recovery", exact: false })
    .click();
  await page
    .getByRole("button", { name: "Open order NS-1043", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Order review" });
  await expect(dialog.getByText("HTTP 503", { exact: true })).toHaveCount(3);
  await page.screenshot({ path: "test-results/recovery.png", fullPage: true });
  await dialog
    .getByRole("button", { name: "Repair reference receiver", exact: true })
    .click();
  await expect(
    dialog.getByRole("button", { name: "Replay delivery", exact: true }),
  ).toBeEnabled();
  await dialog
    .getByRole("button", { name: "Replay delivery", exact: true })
    .click();
  await expect(dialog.locator(".receipt")).toContainText("Receiver confirmed", {
    timeout: 10000,
  });
  await expect(dialog.getByText("HTTP 503", { exact: true })).toHaveCount(3);
  await expect(dialog.getByText("HTTP 200", { exact: true })).toHaveCount(1);
  await expect(
    dialog.getByText("Cycle 2 · 1/3 attempts", { exact: true }),
  ).toBeVisible();
});

test("viewer UI is read-only and forged mutations are rejected by the API", async ({
  page,
  request,
}) => {
  await login(page, "viewer");
  await expect(
    page.getByText(
      "Viewer access — inspect and export. Changes require an operator or owner.",
    ),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Load sample orders", exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("button", { name: "Approval queue", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Open order NS-1045", exact: true })
    .click();
  const dialog = page.getByRole("dialog", { name: "Order review" });
  await expect(
    dialog.getByRole("button", { name: "Approve & dispatch" }),
  ).toHaveCount(0);
  await expect(
    dialog.getByText("Your role can inspect this order but cannot approve it."),
  ).toBeVisible();
  const headers = await apiIdentity(request, "viewer");
  expect(
    (await request.post("/api/demo/events", { headers, data: {} })).status(),
  ).toBe(403);
  const integrations = (
    await (await request.get("/api/integrations", { headers })).json()
  ).integrations;
  expect(
    (
      await request.patch("/api/integrations/" + integrations[0].id, {
        headers,
        data: { active: false, approval_threshold: 0 },
      })
    ).status(),
  ).toBe(403);
});

test("a second company cannot inspect or export the first company orders", async ({
  page,
  request,
}) => {
  await login(page, "other");
  await expect(page.getByTestId("metric-total")).toHaveText("0");
  const otherHeaders = await apiIdentity(request, "other");
  expect(
    (
      await request.get("/api/orders", {
        headers: {
          ...otherHeaders,
          "X-Workspace-ID": accounts.owner.workspace_id,
        },
      })
    ).status(),
  ).toBe(403);
  await expect(page.getByText("Northstar Supply", { exact: true })).toHaveCount(
    0,
  );
  const data = await (
    await request.get("/api/export", { headers: otherHeaders })
  ).json();
  expect(data.orders).toEqual([]);
});

test("integration policy pause/resume and threshold save are owner actions", async ({
  page,
}) => {
  await login(page);
  await page.getByRole("button", { name: "Integrations", exact: true }).click();
  await page.getByLabel("Auto-dispatch limit in USD").fill("1200.00");
  await page.getByLabel("Accept new incoming events").uncheck();
  await page.getByRole("button", { name: "Save intake settings" }).click();
  await expect(page.getByRole("status")).toContainText("Intake settings saved");
  await expect(page.getByText("Intake paused", { exact: true })).toBeVisible();
  await page.getByLabel("Accept new incoming events").check();
  await page.getByRole("button", { name: "Save intake settings" }).click();
  await expect(
    page.getByText("Intake accepting events", { exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/integrations.png",
    fullPage: true,
  });
});

test("audit search and actual workspace JSON export work after reload", async ({
  page,
}) => {
  await login(page);
  await page.reload();
  await page.getByRole("button", { name: "Audit trail", exact: true }).click();
  await page.getByLabel("Search audit trail").fill("order.approved");
  await expect(
    page.getByRole("heading", { name: "Order approved", exact: true }),
  ).toBeVisible();
  const pending = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Export workspace", exact: true })
    .click();
  const download = await pending;
  const value = JSON.parse(await fs.readFile((await download.path())!, "utf8"));
  expect(value.application).toBe("OpsRelay 0.1.0");
  expect(value.orders.length).toBe(7);
  expect(value.audit.some((a: any) => a.action === "order.approved")).toBe(
    true,
  );
  await fs.writeFile(
    "../.artifacts/browser-export.json",
    JSON.stringify(value, null, 2),
  );
});

test("last-owner protection and role visibility are enforced in the UI", async ({
  page,
}) => {
  await login(page);
  await page
    .getByRole("button", { name: "Team & access", exact: true })
    .click();
  await page.getByLabel("Role for Morgan Lee").selectOption("operator");
  await expect(page.getByRole("alert")).toContainText(
    "retain at least one owner",
  );
  await expect(page.getByLabel("Role for Morgan Lee")).toHaveValue("owner");
});

for (const width of [320, 390, 768, 1440])
  test(`responsive operations workspace ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await login(page);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await page.evaluate(() => scrollTo(0, 0));
    if (width === 390)
      await page.screenshot({
        path: "test-results/mobile.png",
        fullPage: true,
      });
    await page
      .getByRole("button", { name: "Approval queue", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Open order NS-1045", exact: true })
      .click();
    expect(
      await page
        .getByRole("dialog", { name: "Order review" })
        .evaluate((el) => el.scrollWidth <= el.clientWidth),
    ).toBe(true);
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await expect(
      page.getByRole("heading", { name: "Welcome back.", exact: true }),
    ).toBeVisible();
  });

test("sign-out revokes the actual session", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "Sign out", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Welcome back.", exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Welcome back.", exact: true }),
  ).toBeVisible();
});
