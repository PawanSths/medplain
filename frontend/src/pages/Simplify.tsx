import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { AiConsent } from "../components/AiConsent";
import { ReadabilityComparison } from "../components/ReadabilityViews";
import { SaveButton } from "../components/SaveButton";
import { SourceList } from "../components/Sources";
import { TermText } from "../components/TermText";
import { Button, Card, Choice, ErrorNote, Field, Loading, Note, PageTitle } from "../components/ui";
import { post } from "../lib/api";
import { usePrefs, useStatus, useT } from "../lib/app";
import * as s from "../lib/schemas";
import { generatorName, LANGUAGE, LEVEL } from "../lib/wording";

interface FromPage { text?: string; title?: string; source?: s.Source }
const MAX = 20_000;

export function SimplifiedResult({ r, source }: { r: s.Simplified; source?: s.Source }) {
  const terms = r.readability.original.medical_terms;
  return (
    <div className="space-y-6">
      {r.generator === "basic" && <Note>The basic tool swaps hard words for common ones and adds short meanings. It does not rewrite sentences, so the text can get longer. <Link to="/settings/ai">Set up an AI model</Link> for a full rewrite.</Note>}
      {(!!r.numbers.missing.length || !!r.numbers.added.length || !!r.numbers.units_changed.length) && (
        <Note tone="check" role="alert"><strong>Check the numbers.</strong> {!!r.numbers.missing.length && `In the original but not in the simple version: ${r.numbers.missing.join(", ")}. `}{!!r.numbers.added.length && `Only in the simple version: ${r.numbers.added.join(", ")}. `}{!!r.numbers.units_changed.length && `Changed units: ${r.numbers.units_changed.join(", ")}.`}</Note>
      )}
      {!!r.uncertain.length && <Note tone="check"><strong>These parts were hard to simplify:</strong><ul className="list-disc pl-5">{r.uncertain.map((u) => <li key={u}>{u}</li>)}</ul></Note>}
      <div className="grid gap-5 lg:grid-cols-2">
        <Card><h2 className="mb-3">Original</h2><TermText text={r.original} terms={terms} /></Card>
        <Card className="border-brand"><h2 className="mb-3">Simplified</h2><TermText text={r.simplified} terms={r.generator === "basic" ? [] : r.readability.simplified.medical_terms} /><p className="mt-4 text-sm text-soft">Written by {generatorName(r.generator)}.{r.language !== "en" && " Nepali wording has not been checked by medical translators."}{r.removed_identifiers > 0 && ` ${r.removed_identifiers} personal detail(s) were removed before sending.`}</p></Card>
      </div>
      {(!!r.glossary.length || !!r.terms.length) && (
        <Card>
          <h2 className="mb-3">Words explained</h2>
          <dl className="grid gap-x-8 gap-y-3 md:grid-cols-2">
            {r.glossary.map((t) => <div key={t.id}><dt><Link to={`/dictionary/${t.id}`} className="font-bold">{t.term}</Link>{r.language !== "en" && ` — ${t.ne_term}`}</dt><dd>{t.simple}</dd></div>)}
            {r.terms.map((t) => <div key={t.term}><dt className="font-bold">{t.term}</dt><dd>{t.meaning} <span className="text-sm text-soft">(from the AI model, no verified source)</span></dd></div>)}
          </dl>
        </Card>
      )}
      <Card><h2 className="mb-4">Readability compared</h2><ReadabilityComparison c={r.readability} /></Card>
      <SourceList sources={source ? [source, ...r.sources] : r.sources} />
    </div>
  );
}

export default function SimplifyPage() {
  const t = useT();
  const from = (useLocation().state ?? {}) as FromPage;
  const { data: prefs } = usePrefs();
  const { data: status } = useStatus();
  const [text, setText] = useState(from.text ?? "");
  const [title, setTitle] = useState(from.title ?? "");
  const [source, setSource] = useState(from.source);
  const [url, setUrl] = useState("");
  const [pick, setPick] = useState<{ level?: s.Level; language?: s.Lang; method?: "basic" | "ai" }>({});
  const [asking, setAsking] = useState(false);
  const level = pick.level ?? prefs?.level ?? "simple";
  const language = pick.language ?? prefs?.language ?? "en";
  const method = status?.ai.ready ? (pick.method ?? "ai") : "basic";
  const run = useMutation({
    mutationFn: (consent: string) => post(s.simplified, "/text/simplify", { text, level, language, method, consent }),
    onSuccess: () => {
      setAsking(false);
      setTimeout(() => document.getElementById("result")?.scrollIntoView(), 50);
    },
  });
  const load = useMutation({ mutationFn: () => post(s.article, "/articles/import", { url }), onSuccess: (a) => { setText(a.text); setTitle(a.title); setSource(a.source); run.reset(); } });
  if (!prefs || !status) return <Loading />;
  const start = () => (method === "ai" && !status.ai.is_local ? setAsking(true) : run.mutate(""));
  return (
    <div className="space-y-7">
      <PageTitle lead="Paste a medical article, a letter or instructions. You will see the original and the simple version side by side.">Simplify medical text</PageTitle>
      <Card className="space-y-5">
        <Field label="Medical text" help={`${text.length.toLocaleString()} of ${MAX.toLocaleString()} characters`}>
          {(id, help) => <textarea id={id} aria-describedby={help} value={text} maxLength={MAX} rows={8} onChange={(e) => { setText(e.target.value); if (!e.target.value) { setSource(undefined); setTitle(""); } }} className="field" />}
        </Field>
        <details>
          <summary className="cursor-pointer font-bold text-brand">Or open an article from a trusted website</summary>
          <form className="mt-3 max-w-2xl space-y-3" onSubmit={(e) => { e.preventDefault(); load.mutate(); }}>
            <Field label="Web address" help="Works with MedlinePlus, CDC, NHLBI, NIDDK and NIA pages. For other websites, copy the text and paste it above.">{(id, help) => <input id={id} aria-describedby={help} type="url" required value={url} onChange={(e) => setUrl(e.target.value)} className="field" placeholder="https://medlineplus.gov/asthma.html" />}</Field>
            <Button type="submit" kind="secondary" busy={load.isPending}>Open article</Button>
            <ErrorNote error={load.error} />
          </form>
        </details>
        <div className="flex flex-wrap gap-x-10 gap-y-5">
          <Choice label="How simple?" value={level} options={LEVEL} onChange={(v) => setPick({ ...pick, level: v })} />
          <Choice label="Language" value={language} options={LANGUAGE} onChange={(v) => setPick({ ...pick, language: v })} />
          {status.ai.ready && <Choice label="Tool" value={method} options={{ ai: `AI model (${status.ai.is_local ? "on this computer" : "online"})`, basic: "Basic word tool" }} onChange={(v) => setPick({ ...pick, method: v })} />}
        </div>
        {language === "ne" && method === "basic" && <Note>The basic tool cannot translate. It adds Nepali meanings next to the medical words it knows.</Note>}
        <Button disabled={!text.trim()} busy={run.isPending} onClick={start}>{t("Simplify")}</Button>
        <ErrorNote error={run.error} />
      </Card>
      <AiConsent open={asking} onOpenChange={setAsking} text={text} language={language} busy={run.isPending} onAgree={(token) => run.mutate(token)} />
      {run.data && (
        <section id="result" className="scroll-mt-4 space-y-5" aria-label="Result">
          <SaveButton key={run.submittedAt} kind="text" title={title || `${run.data.original.slice(0, 70)}…`} body={{ result: run.data, source }} />
          <SimplifiedResult r={run.data} source={source} />
        </section>
      )}
    </div>
  );
}
