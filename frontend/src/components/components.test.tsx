import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Analysis, Comparison, Jargon, Source } from "../lib/schemas";
import { AiConsent } from "./AiConsent";
import { RangeBar, readRange } from "./RangeBar";
import { AnalysisTable, ReadabilityComparison } from "./ReadabilityViews";
import { SourceList } from "./Sources";
import { splitTerms, TermText } from "./TermText";
import { Choice, ConfirmButton, ErrorNote } from "./ui";

const show = (el: ReactElement) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter>{el}</MemoryRouter></QueryClientProvider>);
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json" } });
afterEach(() => vi.restoreAllMocks());

describe("readRange", () => {
  it.each([["12.0 - 16.0", 12, 16], ["(4.0–11.0)", 4, 11], ["150 to 400", 150, 400], ["1,50,000 - 4,00,000", 150000, 400000], ["< 200", null, 200], ["≥ 60", 60, null], ["up to 40", null, 40]])("reads %s", (text, low, high) => expect(readRange(text)).toEqual({ low, high }));
  it.each(["", "Negative", "M: 13-17 F: 12-15", "12 - "])("does not guess from %j", (t) => expect(readRange(t)).toBeNull());
});

describe("RangeBar", () => {
  it("describes the comparison in words", () => {
    render(<RangeBar value="10.2" range="12.0 - 16.0" unit="g/dL" position="below" />);
    expect(screen.getByRole("img")).toHaveAccessibleName("Result 10.2 g/dL. Printed range 12.0 - 16.0.");
  });
  it.each([["Negative", "0 - 1"], ["<5", "0 - 10"], ["1O.2", "12 - 16"], ["5", ""]])("draws nothing for %s with range %j", (value, range) => {
    const { container } = render(<RangeBar value={value} range={range} unit="" position="within" />);
    expect(container).toBeEmptyDOMElement();
  });
  it("draws nothing when the position could not be decided", () => {
    const { container } = render(<RangeBar value="5" range="1 - 9" unit="" position="undetermined" />);
    expect(container).toBeEmptyDOMElement();
  });
});

const terms: Jargon[] = [{ text: "blood pressure", term_id: "bp", count: 1, simple: "The force of blood." }, { text: "pressure", term_id: "p", count: 1, simple: "Force." }, { text: "ischemia", term_id: null, count: 1, simple: null }];
describe("medical words in text", () => {
  it("prefers the longest term and keeps every character", () => {
    const text = "High blood pressure (ischemia)\nand pressures.";
    const parts = splitTerms(text, terms);
    expect(parts.map((p) => p.text).join("")).toBe(text);
    expect(parts.filter((p) => p.term).map((p) => p.text)).toEqual(["blood pressure", "ischemia"]);
  });
  it("opens a meaning, and offers none when there is no verified one", async () => {
    show(<TermText text="Blood pressure and ischemia" terms={terms} />);
    expect(screen.queryByRole("button", { name: /ischemia/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Blood pressure: show meaning" }));
    expect(screen.getByRole("status")).toHaveTextContent("The force of blood.");
    await userEvent.click(screen.getByRole("button", { name: "Close meaning" }));
    expect(screen.queryByRole("status")).toBeNull();
  });
  it("shows markup in user text as plain text", () => {
    const { container } = show(<TermText text={'<img src=x onerror="alert(1)">'} terms={terms} />);
    expect(container.querySelector("img")).toBeNull();
  });
});

const analysis = (grade: number, language: Analysis["language"] = "en"): Analysis => ({
  language, word_count: 20, sentence_count: 2, avg_sentence_length: 10, long_sentences: [], long_sentence_count: 0, notes: ["short_text"],
  scores: language === "en" ? [{ id: "flesch_kincaid_grade", value: grade, higher_is_easier: false }, { id: "smog", value: null, higher_is_easier: false }] : [],
  complex_word_count: 4, complex_word_percent: 20, medical_terms: [], jargon_count: 1, jargon_percent: 5,
});
const compare = (a: Analysis, b: Analysis): Comparison => ({ original: a, simplified: b, change: {}, comparable: a.language === "en" && b.language === "en" });
describe("readability", () => {
  it("shows both values and the change, and does not invent a missing score", () => {
    render(<ReadabilityComparison c={compare(analysis(14.2), analysis(8.1))} />);
    const row = screen.getByRole("row", { name: /Flesch-Kincaid/ });
    expect(within(row).getAllByRole("cell").map((c) => c.textContent)).toEqual(["14.2", "8.1", "-6.1"]);
    expect(within(screen.getByRole("row", { name: /SMOG/ })).getAllByRole("cell")[0]).toHaveTextContent("Not available");
  });
  it("does not apply English scores to Nepali", () => {
    render(<><ReadabilityComparison c={compare(analysis(14), analysis(0, "ne"))} /><AnalysisTable a={analysis(0, "ne")} /></>);
    expect(screen.getAllByText(/no validated reading score for Nepali/)).toHaveLength(2);
    expect(screen.queryByText(/Flesch/)).toBeNull();
  });
});

describe("shared parts", () => {
  it("lists each source once, with its details", () => {
    const s: Source = { name: "MedlinePlus", title: "Anemia", url: "https://medlineplus.gov/anemia.html" };
    show(<SourceList sources={[{ ...s, retrieved_at: "2026-12-25T00:00:00Z", stale: true }, s]} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByRole("listitem")).toHaveTextContent(/Retrieved .*older copy/);
  });
  it("announces errors", () => {
    show(<ErrorNote error={new Error("It broke.")} />);
    expect(screen.getByRole("alert")).toHaveTextContent("It broke.");
  });
  it("offers choices as labelled radio buttons", async () => {
    const pick = vi.fn<(v: "a" | "b") => void>();
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("offline"));
    show(<Choice<"a" | "b"> label="Level" value="a" options={{ a: "Simple", b: "Detailed" }} onChange={pick} />);
    await userEvent.click(screen.getByRole("radio", { name: "Detailed" }));
    expect(pick).toHaveBeenCalledWith("b");
  });
  it("asks before deleting, and keeps the question open when it fails", async () => {
    const go = vi.fn().mockRejectedValueOnce(new Error("Could not delete.")).mockResolvedValue(undefined);
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("offline"));
    show(<ConfirmButton label="Delete" title="Delete this?" confirmLabel="Yes, delete" onConfirm={go}>Gone for good.</ConfirmButton>);
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(go).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Yes, delete" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not delete.");
    await userEvent.click(screen.getByRole("button", { name: "Yes, delete" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });
});

describe("AiConsent", () => {
  const preview = { provider: "anthropic", model: "m1", is_local: false, text: "Call [phone removed]", removed: 1, token: "t1", server: "https://api.anthropic.com" };
  it("shows the exact text and sends only after agreement", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(preview));
    const agree = vi.fn();
    show(<AiConsent open onOpenChange={() => undefined} onAgree={agree} text="Call 555" language="en" />);
    expect(await screen.findByText("Call [phone removed]")).toBeVisible();
    expect(screen.getByText("Anthropic")).toBeVisible();
    expect(agree).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "I agree, send it" }));
    expect(agree).toHaveBeenCalledWith("t1");
  });
  it("cannot be agreed to when the preview is unavailable", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ error: { code: "x", message: "No model." } }, 409));
    show(<AiConsent open onOpenChange={() => undefined} onAgree={() => undefined} text="x" language="en" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("No model.");
    expect(screen.queryByRole("button", { name: /I agree/ })).toBeNull();
  });
});
