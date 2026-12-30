import { z } from "zod";

export const source = z.object({
  name: z.string(), title: z.string(), url: z.string(),
  retrieved_at: z.string().optional(), stale: z.boolean().optional(), section: z.string().optional(), last_updated: z.string().nullish(),
});
export type Source = z.infer<typeof source>;

export const lang = z.enum(["en", "ne", "en_ne"]);
export const level = z.enum(["simple", "very_simple", "detailed"]);
export type Lang = z.infer<typeof lang>;
export type Level = z.infer<typeof level>;

export const prefs = z.object({
  onboarded: z.boolean(), language: lang, ui_language: z.enum(["en", "ne"]), level, text_size: z.enum(["normal", "large"]),
  local_only: z.boolean(), online_sources: z.boolean(), keep_search_history: z.boolean(), retention_days: z.number(),
  ai_provider: z.enum(["none", "anthropic", "openai", "gemini", "compatible"]), ai_model: z.string(), ai_base_url: z.string(),
});
export type Prefs = z.infer<typeof prefs>;

export const status = z.object({
  version: z.string(),
  encryption: z.object({ on: z.boolean(), source: z.string(), reason: z.string() }),
  ocr: z.object({ engine: z.string().nullable() }),
  limits: z.object({ max_upload_mb: z.number(), max_pages: z.number() }),
  storage: z.object({ folder: z.string(), reports: z.number(), saved: z.number() }),
  ai: z.object({ ready: z.boolean(), configured: z.boolean(), provider: z.string().nullable(), model: z.string().nullable(), is_local: z.boolean().nullable(), blocked_by_local_only: z.boolean() }),
});
export type Status = z.infer<typeof status>;

export const topicHit = z.object({ id: z.string(), title: z.string(), also_called: z.array(z.string()), short: z.string(), url: z.string(), source });
export const topicSearch = z.object({ query: z.string(), stale: z.boolean(), results: z.array(topicHit) });
export const block = z.object({ type: z.enum(["heading", "text", "item", "notice"]), text: z.string() });
export const topic = z.object({
  id: z.string(), title: z.string(), also_called: z.array(z.string()), blocks: z.array(block), source,
  related: z.array(z.object({ id: z.string(), title: z.string() })),
});
export const medicines = z.object({
  results: z.array(z.object({
    title: z.string(), generic_name: z.string(), manufacturer: z.string(), source,
    sections: z.array(z.object({ id: z.string(), label: z.string(), text: z.string(), shortened: z.boolean() })),
  })),
});

export const termBrief = z.object({ id: z.string(), term: z.string(), aliases: z.array(z.string()), category: z.string(), simple: z.string(), ne_term: z.string() });
export type TermBrief = z.infer<typeof termBrief>;
export const dictionary = z.object({ items: z.array(termBrief), total: z.number(), reviewed: z.string(), categories: z.array(z.string()), letters: z.array(z.string()) });
export const term = z.object({
  id: z.string(), term: z.string(), aliases: z.array(z.string()), category: z.string(), simple: z.string(), detail: z.string(), refers_to: z.string(),
  why_used: z.string(), example: z.string(), related: z.array(termBrief), sources: z.array(source), ne: z.object({ term: z.string(), simple: z.string() }), reviewed: z.string(),
});

export const jargon = z.object({ text: z.string(), term_id: z.string().nullable(), count: z.number(), simple: z.string().nullable() });
export type Jargon = z.infer<typeof jargon>;
export const analysis = z.object({
  language: z.enum(["en", "ne", "other"]), word_count: z.number(), sentence_count: z.number(), avg_sentence_length: z.number(),
  long_sentences: z.array(z.string()), long_sentence_count: z.number(),
  scores: z.array(z.object({ id: z.string(), value: z.number().nullable(), higher_is_easier: z.boolean() })), notes: z.array(z.string()),
  complex_word_count: z.number().nullable(), complex_word_percent: z.number().nullable(), medical_terms: z.array(jargon), jargon_count: z.number().nullable(), jargon_percent: z.number().nullable(),
});
export type Analysis = z.infer<typeof analysis>;
export const numberCheck = z.object({ ok: z.boolean(), added: z.array(z.string()), missing: z.array(z.string()), units_changed: z.array(z.string()) });
export const comparison = z.object({ original: analysis, simplified: analysis, change: z.record(z.string(), z.number().nullable()), comparable: z.boolean() });
export type Comparison = z.infer<typeof comparison>;
export const simplified = z.object({
  original: z.string(), simplified: z.string(), level, language: lang, generator: z.string(), removed_identifiers: z.number(),
  terms: z.array(z.object({ term: z.string(), meaning: z.string() })), uncertain: z.array(z.string()), glossary: z.array(termBrief), sources: z.array(source),
  numbers: numberCheck, readability: comparison,
});
export type Simplified = z.infer<typeof simplified>;

export const reportBrief = z.object({
  id: z.string(), filename: z.string(), kind: z.string(), size: z.number(), status: z.enum(["processing", "failed", "needs_review", "confirmed"]), stage: z.string(),
  error: z.string().nullable(), error_code: z.string().nullable(), created_at: z.string(), confirmed_at: z.string().nullable(),
});
export type ReportBrief = z.infer<typeof reportBrief>;
const position = z.enum(["within", "above", "below", "undetermined"]);
export type Position = z.infer<typeof position>;
const fields = z.object({ name: z.string(), value: z.string(), unit: z.string(), range: z.string(), flag: z.string() });
export const labResult = fields.extend({
  id: z.string(), origin: z.enum(["extracted", "manual"]), page: z.number().nullable(), bbox: z.array(z.number()).nullable(), section: z.string().nullable(), method: z.string(), confidence: z.number().nullable(),
  test_id: z.string().nullable(), known_name: z.string().nullable(), raw: fields.extend({ row: z.string() }), status: z.enum(["unreviewed", "confirmed", "corrected", "excluded"]),
  reasons: z.array(z.string()), must_check: z.boolean(), position, corrections: z.array(z.object({ field: z.string(), old: z.string(), new: z.string(), at: z.string() })),
});
export type LabResult = z.infer<typeof labResult>;
export const meta = z.object({ laboratory: z.string().nullable(), collected_raw: z.string().nullable(), collected_date: z.string().nullable(), reported_raw: z.string().nullable(), reported_date: z.string().nullable(), report_type: z.string(), warnings: z.array(z.string()) });
export const report = reportBrief.extend({
  meta: meta.nullable(), pages: z.array(z.object({ number: z.number(), method: z.string(), mean_confidence: z.number().nullable(), width: z.number(), height: z.number() })), results: z.array(labResult),
});
export type Report = z.infer<typeof report>;

export const explainedResult = fields.extend({
  id: z.string(), test_id: z.string().nullable(), page: z.number().nullable(), position, position_text: z.string(), measures: z.string().nullable(),
  term: z.object({ id: z.string(), label: z.string() }).nullable(), limitations: z.array(z.string()), sources: z.array(source), ai_text: z.string().nullable(),
});
export type ExplainedResult = z.infer<typeof explainedResult>;
export const explanation = z.object({
  summary: z.array(z.string()), ai_summary: z.string().nullable(), results: z.array(explainedResult),
  terms: z.array(z.object({ id: z.string(), term: z.string(), abbreviations: z.array(z.string()), label: z.string(), simple: z.string() })),
  gaps: z.array(z.string()), questions: z.array(z.string()), sources: z.array(source), disclaimer: z.string(), language: lang, level, generator: z.string(), translation_notice: z.boolean(),
});
export type Explanation = z.infer<typeof explanation>;

export const answer = z.object({
  text: z.array(z.string()), basis: z.enum(["report", "general", "both", "not_available"]), generator: z.string(), notice: z.string().optional(), sources: z.array(source),
  results: z.array(z.object({ id: z.string(), name: z.string(), value: z.string(), unit: z.string(), range: z.string(), page: z.number().nullable() })),
});
export const question = z.object({ id: z.string(), question: z.string(), answer, created_at: z.string() });

export const savedBrief = z.object({ id: z.string(), kind: z.enum(["text", "topic", "term"]), title: z.string(), created_at: z.string() });
export const savedItem = savedBrief.extend({ body: z.record(z.string(), z.unknown()) });
export const reportPreview = z.object({ provider: z.string(), model: z.string(), is_local: z.boolean(), agreed: z.boolean(), token: z.string(), server: z.string(), payload: z.looseObject({ results: z.array(z.record(z.string(), z.unknown())), question: z.string().optional(), sources: z.array(z.object({ term: z.string(), text: z.string() })).optional() }) });
export const textPreview = z.object({ provider: z.string(), model: z.string(), is_local: z.boolean(), text: z.string(), removed: z.number(), token: z.string(), server: z.string() });
const keyInfo = z.object({ set: z.boolean(), source: z.string() });
export const aiKeys = z.object({ anthropic: keyInfo, openai: keyInfo, gemini: keyInfo, compatible: keyInfo, store_available: z.boolean() });
export const sourcesPage = z.object({
  dictionary: z.array(source.extend({ used_for: z.array(z.string()) })), dictionary_checked: z.string(), retrieved: z.array(source),
});
export const education = z.object({ items: z.array(source) });
export const article = z.object({ title: z.string(), text: z.string(), source });
