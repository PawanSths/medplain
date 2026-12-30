import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { noSideScroll, reset, uploadAndWait } from "./help";

const SHOTS = process.env.E2E_SHOTS;
const WIDTHS = [["desktop", 1280, 900], ["phone", 390, 844]] as const;

async function check(page: Page, name: string, path: string) {
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForLoadState("networkidle");
  for (const [size, width, height] of WIDTHS) {
    await page.setViewportSize({ width, height });
    await noSideScroll(page);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}-${size}.png`, fullPage: true });
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 4).join(" | ")}`), name).toEqual([]);
}

const STATIC: [string, string][] = [
  ["dashboard", "/"], ["topics", "/topics"], ["topics-results", "/topics?q=hypertension"], ["topic", "/topics/highbloodpressure?title=High%20Blood%20Pressure"], ["medicines", "/topics?tab=medicines"], ["dictionary", "/dictionary"], ["term", "/dictionary/hypertension"],
  ["simplify", "/simplify"], ["readability", "/readability"], ["reports", "/reports"], ["upload", "/reports/new"], ["library", "/library"], ["saved", "/saved"], ["settings", "/settings"], ["language", "/settings/language"], ["privacy", "/settings/privacy"], ["ai", "/settings/ai"], ["about", "/about"], ["not-found", "/nope"],
];

test("every page without a report is accessible, fits small screens and logs no errors", async ({ page, request }) => {
  const errors: string[] = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", (e) => errors.push(e.message));
  await reset(request, { onboarded: false });
  await check(page, "welcome", "/welcome");
  await reset(request);
  for (const [name, path] of STATIC) await check(page, name, path);
  expect(errors).toEqual([]);
});

test("report pages are accessible and fit small screens, also in Nepali with large text", async ({ page, request }) => {
  const errors: string[] = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await reset(request);
  await uploadAndWait(page, "lipid_digital_l2.pdf");
  const id = /reports\/([^/]+)/.exec(page.url())?.[1] ?? "";
  await page.getByTestId("result-row").first().getByRole("button", { name: /show on the page/i }).click();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/verify-selected.png` });
  await check(page, "verify", `/reports/${id}/verify`);
  await page.getByRole("button", { name: "Confirm these results" }).click();
  await expect(page.getByRole("heading", { name: "Your simplified report" })).toBeVisible();
  const result = await page.getByTestId("explained-result").first().getByRole("link").first().getAttribute("href");
  await check(page, "report", `/reports/${id}`);
  await check(page, "result", result ?? "");
  await check(page, "ask", `/reports/${id}/ask`);
  await reset2(request);
  await page.goto(`/reports/${id}`);
  await page.getByText("नेपाली (Nepali)").click();
  await expect(page.locator("[lang=ne]").first()).toBeVisible();
  await check(page, "report-ne", `/reports/${id}`);
  await check(page, "dashboard-ne", "/");
  expect(errors).toEqual([]);
});

const reset2 = (r: Parameters<typeof reset>[0]) => r.patch("/api/settings", { headers: { "x-medplain": "1" }, data: { ui_language: "ne", text_size: "large" } });

test("a simplified text with its chart is accessible", async ({ page, request }) => {
  await reset(request);
  await page.goto("/simplify");
  await page.getByLabel("Medical text").fill("Hypertension is a chronic cardiovascular condition characterized by persistently elevated arterial pressure. Patients should utilize antihypertensive medication prior to breakfast and commence physical activity subsequent to consultation.");
  await page.getByRole("button", { name: "Simplify", exact: true }).click();
  await expect(page.getByRole("region", { name: "Result" })).toBeVisible();
  await page.waitForTimeout(400);
  for (const [size, width, height] of WIDTHS) {
    await page.setViewportSize({ width, height });
    await page.waitForTimeout(250);
    await noSideScroll(page);
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/simplified-${size}.png`, fullPage: true });
  }
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 4).join(" | ")}`)).toEqual([]);
});
