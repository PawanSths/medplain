import type { Position } from "./schemas";

export const REASONS: Record<string, string> = {
  value_not_read: "The value on this line could not be read. Type it in from the original, or leave the line out.",
  low_confidence: "The scan was hard to read here.",
  unclear_number: "This does not look like a clear number.",
  possible_decimal_error: "This number is very far from the printed range. A decimal point may be missing.",
  flag_conflict: "The laboratory's flag does not match the number and range.",
  layout_unclear: "The columns were hard to follow on this line.",
  approximate_name: "The test name was not an exact match.",
  unclear_range: "The printed range could not be read clearly.",
  unknown_test: "MedPlain has no verified explanation for this test.",
  unsupported_sample: "This does not look like a blood test. MedPlain will show it but not explain it.",
  non_numeric: "This result is written in words.",
  missing_unit: "No unit was found.",
  unknown_unit: "The unit was not recognised.",
  unexpected_unit: "This unit is unusual for this test.",
  missing_range: "No reference range was found on this line.",
  multiple_ranges: "More than one range is printed, or a range for a certain group.",
  flag_not_read: "The result is outside the printed range, but no laboratory flag was read.",
};

export const POSITION: Record<Position, string> = { within: "Inside the printed range", above: "Above the printed range", below: "Below the printed range", undetermined: "Not compared" };

export const METHOD: Record<string, string> = { pdf_text: "Text in the PDF", pdf_table: "Table in the PDF", typed_by_user: "Typed by you" };
export const methodName = (m: string) => METHOD[m] ?? "Read from the picture (OCR)";

export const SCORES: Record<string, { name: string; help: string }> = {
  flesch_reading_ease: { name: "Flesch Reading Ease", help: "About 0 to 100. Higher is easier." },
  flesch_kincaid_grade: { name: "Flesch-Kincaid Grade", help: "US school grade. Lower is easier." },
  gunning_fog: { name: "Gunning Fog", help: "Years of schooling. Lower is easier." },
  smog: { name: "SMOG", help: "Years of schooling. Needs at least 30 sentences." },
};

export const CATEGORY: Record<string, string> = {
  cardiovascular: "Heart and blood vessels", respiratory: "Lungs and breathing", digestive: "Digestion and liver", neurological: "Brain and nerves", endocrine: "Hormones and blood sugar",
  renal: "Kidneys and urine", blood: "Blood and immune system", musculoskeletal: "Bones and joints", laboratory: "General test words",
};

export const LEVEL = { simple: "Simple", very_simple: "Very simple", detailed: "Detailed" } as const;
export const LANGUAGE = { en: "English", ne: "नेपाली (Nepali)", en_ne: "English with Nepali terms" } as const;

export const generatorName = (g: string) => (g === "template" ? "MedPlain's fixed wording" : g === "basic" ? "MedPlain's basic word tool" : `an AI model (${g.split(":").slice(1).join(":")})`);
export const day = (iso: string) => new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
