import { useMutation, useQuery } from "@tanstack/react-query";
import { useDeferredValue, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { SaveButton } from "../components/SaveButton";
import { SourceList } from "../components/Sources";
import { Button, Card, Empty, ErrorNote, Field, Loading, PageTitle } from "../components/ui";
import { get, post, qs } from "../lib/api";
import { usePrefs, useStatus } from "../lib/app";
import * as s from "../lib/schemas";
import { CATEGORY, day } from "../lib/wording";

export function DictionaryPage() {
  const [params, set] = useSearchParams();
  const q = params.get("q") ?? "";
  const category = params.get("category") ?? "";
  const letter = params.get("letter") ?? "";
  const query = useDeferredValue(q);
  const r = useQuery({ queryKey: ["dictionary", query, category, letter], queryFn: () => get(s.dictionary, `/dictionary?${qs({ q: query, category, letter })}`), placeholderData: (p) => p });
  const update = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v);
    else next.delete(k);
    set(next, { replace: true });
  };
  return (
    <div className="space-y-6">
      <PageTitle lead={r.data ? `${r.data.total} medical words in plain language. Every meaning links to its source.` : undefined}>Medical dictionary</PageTitle>
      <div className="grid gap-4 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Field label="Find a word or abbreviation">{(id) => <input id={id} type="search" maxLength={80} value={q} onChange={(e) => update("q", e.target.value)} className="field" />}</Field>
        <Field label="Category">{(id) => <select id={id} value={category} onChange={(e) => update("category", e.target.value)} className="field h-[2.9rem]"><option value="">All categories</option>{r.data?.categories.map((c) => <option key={c} value={c}>{CATEGORY[c] ?? c}</option>)}</select>}</Field>
      </div>
      <nav aria-label="First letter"><ul className="flex flex-wrap gap-1">{["", ...(r.data?.letters ?? [])].map((l) => <li key={l}><button type="button" aria-pressed={l === letter} onClick={() => update("letter", l)} className={`min-h-10 min-w-10 rounded-md px-2 ${l === letter ? "bg-brand font-bold text-white" : "text-brand hover:bg-tint"}`}>{l || "All"}</button></li>)}</ul></nav>
      <ErrorNote error={r.error} />
      {r.isLoading && <Loading />}
      {r.data && !r.data.items.length && <Empty title="We do not have a verified meaning for that word">MedPlain does not make up definitions. {q && <>You can <Link to={`/topics?${qs({ tab: "topics", q })}`}>search MedlinePlus for “{q}”</Link>.</>}</Empty>}
      <ul className="grid gap-x-10 md:grid-cols-2">{r.data?.items.map((t) => <li key={t.id} className="border-b border-line py-3.5"><Link to={`/dictionary/${t.id}`} className="text-lg font-bold">{t.term}</Link> <span className="text-soft" lang="ne">{t.ne_term}</span><p>{t.simple}</p></li>)}</ul>
    </div>
  );
}

export function TermPage() {
  const { id = "" } = useParams();
  const { data: prefs } = usePrefs();
  const { data: status } = useStatus();
  const [agreed, setAgreed] = useState(false);
  const r = useQuery({ queryKey: ["term", id], queryFn: () => get(s.term, `/dictionary/${id}`) });
  const ai = useMutation({ mutationFn: () => post(z.object({ explanation: z.string(), generator: z.string() }), `/dictionary/${id}/explain`, { level: prefs?.level, language: prefs?.language, consent: agreed || !!status?.ai.is_local }) });
  if (r.isLoading) return <Loading />;
  if (!r.data) return <div className="space-y-4"><ErrorNote error={r.error} /><Link to="/dictionary">Back to the dictionary</Link></div>;
  const t = r.data;
  const facts: [string, string][] = [["What it refers to", t.refers_to], ["Why health professionals use it", t.why_used], ["Example", t.example]];
  return (
    <article key={id} className="max-w-3xl space-y-6">
      <PageTitle lead={<>{CATEGORY[t.category]}{!!t.aliases.length && `. Also written: ${t.aliases.slice(0, 5).join(", ")}`}</>} actions={<SaveButton kind="term" title={t.term} body={{ term_id: t.id, simple: t.simple, detail: t.detail, ne: t.ne, sources: t.sources }} />}>{t.term}</PageTitle>
      <Card className="border-brand"><p className="text-xl leading-relaxed">{t.simple}</p><p className="mt-3">{t.detail}</p></Card>
      <dl className="space-y-4">{facts.map(([k, v]) => <div key={k}><dt className="font-bold">{k}</dt><dd>{v}</dd></div>)}</dl>
      <Card><h2>In Nepali</h2><p lang="ne" className="mt-1 text-lg font-bold">{t.term} — {t.ne.term}</p><p lang="ne">{t.ne.simple}</p><p className="mt-2 text-sm text-soft">This Nepali wording has not been checked by medical translators.</p></Card>
      {status?.ai.ready && (
        <Card className="space-y-3">
          <h2>Another explanation</h2>
          <p>The AI model can say this meaning in other words. {status.ai.is_local ? "It runs on this computer." : `The word and its meaning will be sent to ${status.ai.provider}.`}</p>
          {!status.ai.is_local && <label className="flex items-center gap-2"><input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} className="accent-brand size-5" />I agree to send this word</label>}
          <Button kind="secondary" busy={ai.isPending} disabled={!agreed && !status.ai.is_local} onClick={() => ai.mutate()}>Explain it another way</Button>
          <ErrorNote error={ai.error} />
          {ai.data && <><p className="text-lg">{ai.data.explanation}</p><p className="text-sm text-soft">Written by an AI model from the meaning above. It can contain mistakes.</p></>}
        </Card>
      )}
      {!!t.related.length && <div><h2 className="mb-2">Related words</h2><ul className="flex flex-wrap gap-x-5 gap-y-2">{t.related.map((x) => <li key={x.id}><Link to={`/dictionary/${x.id}`}>{x.term}</Link></li>)}</ul></div>}
      <SourceList sources={t.sources} />
      <p className="text-sm text-soft">Written for MedPlain from the source above. Source links last checked {day(t.reviewed)}.</p>
    </article>
  );
}
