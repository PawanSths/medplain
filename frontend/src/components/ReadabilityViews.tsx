import { Bar, BarChart, CartesianGrid, LabelList, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Analysis, Comparison } from "../lib/schemas";
import { SCORES } from "../lib/wording";

const ORIGINAL = "var(--color-original)";
const SIMPLIFIED = "var(--color-simplified)";
const show = (n: number | null | undefined, suffix = "") => (n === null || n === undefined ? "Not available" : `${n}${suffix}`);

const Unsupported = ({ language }: { language: string }) => (
  <p>There is no validated reading score for {language === "ne" ? "Nepali" : "this language"} in MedPlain. English formulas would be misleading, so only simple counts are shown.</p>
);

export function AnalysisTable({ a }: { a: Analysis }) {
  const rows: [string, string, string][] = [
    ["Words", show(a.word_count), ""], ["Sentences", show(a.sentence_count), ""], ["Average sentence length", show(a.avg_sentence_length, " words"), "Shorter sentences are usually easier."],
    ["Long sentences", show(a.long_sentence_count), "More than 20 words."],
  ];
  if (a.language === "en") {
    rows.push(["Complex words", `${show(a.complex_word_count)} (${show(a.complex_word_percent, "%")})`, "Three or more syllables."], ["Medical words", `${show(a.jargon_count)} (${show(a.jargon_percent, "%")} of all words)`, "Found in MedPlain's word lists."]);
    for (const s of a.scores) rows.push([SCORES[s.id]?.name ?? s.id, show(s.value), SCORES[s.id]?.help ?? ""]);
  }
  return (
    <div className="space-y-3">
      {a.language !== "en" && <Unsupported language={a.language} />}
      <table className="w-full text-left">
        <caption className="sr-only">Readability measures</caption>
        <thead><tr className="border-b border-line text-sm text-soft"><th className="py-2 pr-3">Measure</th><th className="py-2 pr-3">Value</th><th className="hidden py-2 sm:table-cell">What it means</th></tr></thead>
        <tbody>{rows.map(([k, v, h]) => <tr key={k} className="border-b border-line last:border-0"><th scope="row" className="py-2 pr-3 font-normal">{k}</th><td className="py-2 pr-3 font-bold tabular-nums">{v}</td><td className="hidden py-2 text-sm text-soft sm:table-cell">{h}</td></tr>)}</tbody>
      </table>
      {a.notes.includes("short_text") && <p className="text-sm text-soft">This text has fewer than 100 words, so the scores are rough.</p>}
      <p className="text-sm text-soft">Reading scores count word and sentence length. They do not show whether someone will understand the text or whether it is correct.</p>
    </div>
  );
}

export function ReadabilityComparison({ c }: { c: Comparison }) {
  if (!c.comparable) return <Unsupported language={c.simplified.language === "en" ? c.original.language : c.simplified.language} />;
  const score = (a: Analysis, id: string) => a.scores.find((s) => s.id === id)?.value ?? null;
  // Only grade-type scores share an axis. The 0-100 ease score is on another scale, so it stays in the table.
  const data = ["flesch_kincaid_grade", "gunning_fog", "smog"].map((id) => ({ name: SCORES[id]?.name ?? id, Original: score(c.original, id), Simplified: score(c.simplified, id) })).filter((d) => d.Original !== null && d.Simplified !== null);
  const rows: [string, number | null, number | null][] = [
    ["Average sentence length (words)", c.original.avg_sentence_length, c.simplified.avg_sentence_length], ["Medical words (% of all words)", c.original.jargon_percent, c.simplified.jargon_percent],
    ["Complex words (% of all words)", c.original.complex_word_percent, c.simplified.complex_word_percent], ...["flesch_reading_ease", "flesch_kincaid_grade", "gunning_fog", "smog"].map((id): [string, number | null, number | null] => [SCORES[id]?.name ?? id, score(c.original, id), score(c.simplified, id)]),
  ];
  return (
    <div className="space-y-5">
      <figure>
        <figcaption className="mb-1 font-bold">Estimated reading grade <span className="font-normal text-soft">(lower is easier)</span></figcaption>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} barGap={2} barCategoryGap="32%" margin={{ top: 18, right: 8, left: -16, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="#e3eae8" />
              <XAxis dataKey="name" tickLine={false} axisLine={{ stroke: "#9fb3b1" }} tick={{ fill: "#4a626a", fontSize: 13 }} />
              <YAxis tickLine={false} axisLine={false} tick={{ fill: "#4a626a", fontSize: 12 }} />
              <Tooltip cursor={{ fill: "#eef3f2" }} contentStyle={{ borderRadius: 6, borderColor: "#cfdad8", color: "#17323a" }} itemStyle={{ color: "#17323a" }} />
              <Legend formatter={(v: string) => <span style={{ color: "#17323a" }}>{v}</span>} />
              <Bar dataKey="Original" fill={ORIGINAL} radius={[4, 4, 0, 0]} maxBarSize={44} isAnimationActive={false}><LabelList dataKey="Original" position="top" fill="#17323a" fontSize={13} /></Bar>
              <Bar dataKey="Simplified" fill={SIMPLIFIED} radius={[4, 4, 0, 0]} maxBarSize={44} isAnimationActive={false}><LabelList dataKey="Simplified" position="top" fill="#17323a" fontSize={13} /></Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </figure>
      <table className="w-full text-left">
        <caption className="sr-only">Original and simplified text compared</caption>
        <thead><tr className="border-b border-line text-sm text-soft"><th className="py-2 pr-2">Measure</th><th className="py-2 pr-2">Original</th><th className="py-2 pr-2">Simplified</th><th className="py-2">Change</th></tr></thead>
        <tbody>
          {rows.map(([k, a, b]) => (
            <tr key={k} className="border-b border-line last:border-0 tabular-nums">
              <th scope="row" className="py-2 pr-2 font-normal">{k}</th><td className="py-2 pr-2">{show(a)}</td><td className="py-2 pr-2">{show(b)}</td>
              <td className="py-2">{a === null || b === null ? "" : `${b - a > 0 ? "+" : ""}${(b - a).toFixed(1)}`}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-sm text-soft">An easier score does not mean the text is more accurate. Always compare it with the original.</p>
    </div>
  );
}
