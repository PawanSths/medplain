import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "@playwright/test";
import { PORT, STUB } from "./ports";
import { dataDir, docPath, reset, seen, serverLog, truth, uploadAndWait } from "./help";

test("first visit shows the welcome page and remembers the choice", async ({ page, request }) => {
  await reset(request, { onboarded: false });
  await page.goto("/");
  await expect(page).toHaveURL(/welcome/);
  await page.getByRole("button", { name: "Start using MedPlain" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Understand your health information, without medical jargon.");
  await page.reload();
  await expect(page.getByRole("link", { name: /Explain my medical report/ })).toBeVisible();
});

test("journey 1: search a topic, simplify it, inspect a word, compare and save", async ({ page, request }) => {
  await reset(request);
  await page.goto("/");
  await page.getByRole("link", { name: /Understand medical information/ }).click();
  await page.getByLabel("Search health topics").fill("hypertension");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.getByRole("link", { name: "High Blood Pressure", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "High Blood Pressure" })).toBeVisible();
  await expect(page.getByText("Source: MedlinePlus, National Library of Medicine")).toBeVisible();

  await page.getByRole("button", { name: /^Simplify this part/ }).first().click();
  await expect(page.getByLabel("Medical text")).not.toBeEmpty();
  await page.getByRole("button", { name: "Simplify", exact: true }).click();
  const result = page.getByRole("region", { name: "Result" });
  await expect(result.getByRole("heading", { name: "Original", exact: true })).toBeVisible();
  await expect(result.getByRole("heading", { name: "Simplified", exact: true })).toBeVisible();
  await result.getByRole("button", { name: /show meaning/ }).first().click();
  await expect(result.getByRole("link", { name: "More" })).toBeVisible();
  await expect(result.getByRole("heading", { name: "Readability compared" })).toBeVisible();
  await expect(result.getByRole("cell").first()).toBeVisible();
  await result.getByRole("button", { name: "Save this" }).click();
  await expect(result.getByRole("button", { name: "Saved" })).toBeVisible();

  await page.getByRole("link", { name: "Saved", exact: true }).click();
  await page.getByRole("link", { name: /High Blood Pressure/ }).click();
  await expect(page.getByRole("heading", { name: "Readability compared" })).toBeVisible();
  await expect(page.getByRole("link", { name: /High Blood Pressure \(opens/ })).toBeVisible();
});

test("journey 2: upload, correct, confirm, explain, ask, export and delete a report", async ({ page, request }) => {
  await reset(request);
  const doc = truth("special_planted_errors.pdf");
  await uploadAndWait(page, "special_planted_errors.pdf");
  const rows = page.getByTestId("result-row");
  await expect(rows).toHaveCount(doc.results.length);
  await expect(page.getByAltText("Page 1 of the original report")).toBeVisible();
  const confirm = page.getByRole("button", { name: "Confirm these results" });
  await expect(confirm).toBeDisabled();

  // The three planted mistakes are the only lines that must be checked. Correct them from the known truth.
  const wrong = doc.results.filter((r) => r.printed);
  expect(wrong).toHaveLength(3);
  for (const r of wrong) {
    const row = rows.nth(doc.results.indexOf(r));
    await row.getByRole("button", { name: /^Edit/ }).click();
    await expect(row.getByLabel("Result", { exact: true })).toHaveValue(r.printed?.value ?? "");
    await row.getByLabel("Result", { exact: true }).fill(r.value);
    await row.getByRole("button", { name: "Save" }).click();
    await expect(row.getByText("Corrected by you")).toBeVisible();
    await expect(row.getByText(`You changed result from “${r.printed?.value}” to “${r.value}”.`)).toBeVisible();
  }
  await expect(confirm).toBeEnabled();
  await confirm.click();

  await expect(page.getByRole("heading", { name: "Your simplified report" })).toBeVisible();
  for (const h of ["Summary", "Your results", "Words explained", "What this report does not tell us", "Questions to discuss with a healthcare professional"]) await expect(page.getByRole("heading", { name: h })).toBeVisible();
  const cards = page.getByTestId("explained-result");
  await expect(cards).toHaveCount(doc.results.length);
  for (const [i, r] of doc.results.entries()) {
    await expect(cards.nth(i)).toContainText(`${r.value} ${r.unit}`.trim());
    await expect(cards.nth(i)).toContainText(r.range);
    await expect(cards.nth(i)).toContainText({ H: "Above the printed range", L: "Below the printed range", "": "Inside the printed range" }[r.flag] ?? "");
  }
  for (const i of doc.results.keys()) {
    await cards.nth(i).getByRole("link").first().click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(doc.results[i]?.name ?? "");
    await expect(page.getByRole("heading", { name: "What it measures" })).toBeVisible();
    await expect(page.getByAltText(/The line in the original/)).toBeVisible();
    await page.getByRole("link", { name: "Back to your report" }).first().click();
    await expect(cards).toHaveCount(doc.results.length);
  }

  await page.getByRole("link", { name: "Ask about my report" }).click();
  await page.getByLabel("Your question").fill("What does hemoglobin mean?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByTestId("answer")).toHaveCount(1);
  await expect(page.getByTestId("answer").first()).toContainText("10.2 g/dL");
  await expect(page.getByTestId("answer").first().getByRole("link", { name: /opens the source website/ }).first()).toBeVisible();
  await page.getByLabel("Your question").fill("Which medicine should I take?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByTestId("answer")).toHaveCount(2);
  await expect(page.getByTestId("answer").nth(1)).toContainText(/healthcare professional|doctor|pharmacist/i);

  await page.getByRole("link", { name: "Back to your report" }).click();
  const [pdf] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download PDF" }).click()]);
  expect(readFileSync(await pdf.path()).subarray(0, 5).toString()).toBe("%PDF-");
  const [html] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download as web page" }).click()]);
  expect(readFileSync(await html.path(), "utf8")).toContain("10.2 g/dL");

  await page.getByRole("button", { name: "Delete report" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete report" }).click();
  await expect(page.getByText("You have no reports yet")).toBeVisible();
});

test("journey 3: analyze pasted text, simplify it with a model and compare", async ({ page, request }) => {
  await reset(request, { ai_provider: "compatible", ai_model: "good", ai_base_url: `http://127.0.0.1:${STUB}/v1` });
  await page.goto("/readability");
  await page.getByLabel("Text to check").fill("Hypertension is a chronic cardiovascular condition characterized by persistently elevated arterial pressure. Myocardial and renal complications may subsequently develop in affected individuals.");
  await page.getByRole("button", { name: "Check readability" }).click();
  await expect(page.getByRole("row", { name: /Medical words/ })).toBeVisible();
  await page.getByRole("button", { name: "hypertension: show meaning" }).or(page.getByRole("button", { name: "Hypertension: show meaning" })).click();
  await expect(page.getByRole("status").filter({ hasText: "Hypertension:" })).toBeVisible();
  await page.getByRole("button", { name: "Simplify and compare" }).click();
  await page.getByRole("button", { name: "Simplify", exact: true }).click();
  const result = page.getByRole("region", { name: "Result" });
  await expect(result).toContainText("Hypertension means high blood pressure.");
  const grade = result.getByRole("row", { name: /Flesch-Kincaid/ });
  const [before, after] = (await grade.getByRole("cell").allTextContents()).map(Number);
  expect(after).toBeLessThan(before ?? 0);
});

test("journey 4: a report with personal details stays private and is deleted completely", async ({ page, request }) => {
  await reset(request);
  const outside: string[] = [];
  page.on("request", (r) => { if (!r.url().startsWith(`http://127.0.0.1:${PORT}/`) && !r.url().startsWith("blob:") && !r.url().startsWith("data:")) outside.push(r.url()); });
  const before = await seen(request);
  const doc = truth("kidney_digital_l1.pdf");
  await uploadAndWait(page, "kidney_digital_l1.pdf");
  await page.getByRole("button", { name: "Confirm these results" }).click();
  await expect(page.getByRole("heading", { name: "Your simplified report" })).toBeVisible();
  await page.getByRole("link", { name: "Ask about my report" }).click();
  await page.getByLabel("Your question").fill("What does creatinine mean?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByTestId("answer")).toHaveCount(1);
  expect(await page.content()).not.toContain(doc.patient.name);

  expect(outside).toEqual([]);
  expect(await seen(request)).toEqual(before);
  const files = () => readdirSync(dataDir, { recursive: true }).map((f) => join(dataDir, String(f))).filter((f) => statSync(f).isFile());
  const secrets = [doc.patient.name, doc.patient.id, doc.patient.phone, "What does creatinine mean?"];
  for (const s of secrets) {
    expect(serverLog()).not.toContain(s);
    for (const f of files()) expect(readFileSync(f).includes(s), `${s} in ${f}`).toBe(false);
  }
  expect(files().filter((f) => f.includes("files")).length).toBeGreaterThan(0);

  await page.goto("/settings/privacy");
  await page.getByRole("button", { name: "Delete all my data" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete everything" }).click();
  await expect(page.getByRole("dialog")).toBeHidden();
  expect(files().filter((f) => /[\\/]files[\\/]/.test(f))).toEqual([]);
  await page.goto("/reports");
  await expect(page.getByText("You have no reports yet")).toBeVisible();
});

test("an online AI model is used only after the exact text is shown and agreed to", async ({ page, request }) => {
  await reset(request, { local_only: false, ai_provider: "anthropic", ai_model: "claude-opus-5-6" });
  const doc = truth("lipid_digital_l1.pdf");
  await uploadAndWait(page, "lipid_digital_l1.pdf");
  const before = (await seen(request)).posts.length;
  await page.getByRole("button", { name: "Confirm these results" }).click();
  await page.getByText("MedPlain and AI (online)").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Anthropic");
  await expect(dialog.locator("pre").first()).toContainText(doc.results[0]?.value ?? "-");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  expect((await seen(request)).posts).toHaveLength(before);
  await page.getByText("MedPlain and AI (online)").click();
  await dialog.getByRole("button", { name: "I agree, send it" }).click();
  await expect(page.getByText("Written by an AI model. It can contain mistakes.").first()).toBeVisible();
  const sent = JSON.stringify((await seen(request)).posts.slice(before));
  for (const s of [doc.patient.name, doc.patient.id, doc.patient.phone, doc.laboratory]) expect(sent).not.toContain(s);
  expect(sent).toContain(doc.results[0]?.value);

  // Every question is shown before it is sent, and "Cancel" sends nothing.
  await page.getByRole("link", { name: "Ask about my report" }).click();
  await page.getByText("AI model (online)").click();
  for (const answer of ["Cancel", "I agree, send it"]) {
    const count = (await seen(request)).posts.length;
    await page.getByLabel("Your question").fill("What is HDL?");
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    await expect(dialog.locator("pre").first()).toContainText("Your question: What is HDL?");
    await dialog.getByRole("button", { name: answer }).click();
    await expect(dialog).toBeHidden();
    expect((await seen(request)).posts.length > count).toBe(answer !== "Cancel");
  }
  await expect(page.getByTestId("answer")).toHaveCount(1);

  // Turning local-only mode on blocks it again.
  await page.goto("/settings/privacy");
  await page.getByLabel("Local-only mode").click();
  await expect(page.getByLabel("Local-only mode")).toBeChecked();
  await page.goto("/settings/ai");
  await expect(page.getByText("Blocked by local-only mode")).toBeVisible();
});

test("a scanned report is read with OCR and always needs a look", async ({ page, request }) => {
  await reset(request);
  const doc = truth("glucose_scanned.pdf");
  await uploadAndWait(page, "glucose_scanned.pdf");
  await expect(page.getByText("These results were read from a picture.")).toBeVisible();
  await expect(page.getByTestId("result-row")).toHaveCount(doc.results.length);
});

test("files that cannot be read give a clear message", async ({ page, request }) => {
  await reset(request);
  await page.goto("/reports/new");
  await page.getByLabel("Report file").setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("x") });
  await expect(page.getByRole("alert")).toHaveText("Please choose a PDF, JPG or PNG file.");
  await page.getByLabel("Report file").setInputFiles({ name: "fake.pdf", mimeType: "application/pdf", buffer: Buffer.from("not really a pdf") });
  await expect(page.getByRole("alert").last()).toBeVisible();
  await page.getByLabel("Report file").setInputFiles({ name: "broken.pdf", mimeType: "application/pdf", buffer: readFileSync(docPath("cbc_digital_l1.pdf")).subarray(0, 700) });
  await expect(page.getByRole("heading", { name: "We could not read this report" })).toBeVisible({ timeout: 30_000 });
});
