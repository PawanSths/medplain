import { readFileSync } from "node:fs";
import { join } from "node:path";
import { PORT, STUB } from "./ports";
import { expect, type APIRequestContext, type Page } from "@playwright/test";

const TMP = join(import.meta.dirname, "..", "test-results-server", String(PORT));
export interface Row { name: string; value: string; unit: string; range: string; flag: string; printed?: { value?: string } }
export interface Doc { laboratory: string; collected_iso: string; patient: { name: string; id: string; phone: string }; results: Row[] }
export const docPath = (name: string) => join(TMP, "docs", name);
export const truth = (name: string) => (JSON.parse(readFileSync(join(TMP, "docs.json"), "utf8")) as Record<string, Doc>)[name] as Doc;
export const serverLog = () => readFileSync(join(TMP, "server.log"), "utf8");
export const dataDir = join(TMP, "data");
export const seen = async (r: APIRequestContext) => (await (await r.get(`http://127.0.0.1:${STUB}/seen`)).json()) as { gets: string[]; posts: { path: string; body: unknown }[] };

const headers = { "x-medplain": "1" };
export async function reset(r: APIRequestContext, extra: Record<string, unknown> = {}) {
  expect((await r.delete("/api/data", { headers })).ok()).toBeTruthy();
  const data = { onboarded: true, language: "en", ui_language: "en", level: "simple", text_size: "normal", local_only: true, online_sources: true, keep_search_history: true, ai_provider: "none", ai_model: "", ai_base_url: "", ...extra };
  const res = await r.patch("/api/settings", { headers, data });
  expect(res.ok(), await res.text()).toBeTruthy();
}

export async function uploadAndWait(page: Page, file: string) {
  await page.goto("/reports/new");
  await page.getByLabel("Report file").setInputFiles(docPath(file));
  await expect(page.getByRole("heading", { name: "Check the results" })).toBeVisible({ timeout: 80_000 });
}

/** Any scroll sideways means the layout is broken at this width. */
export const noSideScroll = async (page: Page) => expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
