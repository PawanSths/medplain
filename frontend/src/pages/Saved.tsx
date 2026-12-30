import { useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { z } from "zod";
import { SourceList } from "../components/Sources";
import { ButtonLink, Card, ConfirmButton, Empty, ErrorNote, Loading, PageTitle } from "../components/ui";
import { del, get } from "../lib/api";
import * as s from "../lib/schemas";
import { day } from "../lib/wording";

const SimplifiedResult = lazy(() => import("./Simplify").then((m) => ({ default: m.SimplifiedResult })));
const KIND = { text: "Simplified text", topic: "Health topic", term: "Medical word" };
const topicBody = z.object({ blocks: z.array(s.block), source: s.source });
const termBody = z.object({ term_id: z.string(), simple: z.string(), detail: z.string(), ne: z.object({ term: z.string(), simple: z.string() }), sources: z.array(s.source) });
const textBody = z.object({ result: s.simplified, source: s.source.optional() });

export function SavedPage() {
  const r = useQuery({ queryKey: ["saved"], queryFn: () => get(z.array(s.savedBrief), "/saved") });
  return (
    <>
      <PageTitle lead="Explanations you chose to keep. Your medical reports are listed under My reports.">Saved items</PageTitle>
      <ErrorNote error={r.error} />
      {r.isLoading && <Loading />}
      {r.data && !r.data.length && <Empty title="Nothing saved yet">Use “Save this” on a topic, a word or a simplified text. <div className="mt-4"><ButtonLink to="/topics" kind="secondary">Find a health topic</ButtonLink></div></Empty>}
      <ul className="divide-y divide-line">{r.data?.map((i) => <li key={i.id} className="py-3.5"><Link to={`/saved/${i.id}`} className="text-lg font-bold">{i.title}</Link><span className="block text-sm text-soft">{KIND[i.kind]}. Saved {day(i.created_at)}</span></li>)}</ul>
    </>
  );
}

export function SavedItemPage() {
  const { id = "" } = useParams();
  const go = useNavigate();
  const qc = useQueryClient();
  const r = useQuery({ queryKey: ["saved", id], queryFn: () => get(s.savedItem, `/saved/${id}`) });
  if (r.isLoading) return <Loading />;
  if (!r.data) return <div className="space-y-4"><ErrorNote error={r.error} /><Link to="/saved">All saved items</Link></div>;
  const { data } = r;
  const topic = data.kind === "topic" ? topicBody.safeParse(data.body).data : undefined;
  const term = data.kind === "term" ? termBody.safeParse(data.body).data : undefined;
  const text = data.kind === "text" ? textBody.safeParse(data.body).data : undefined;
  return (
    <article className="space-y-6">
      <PageTitle lead={`${KIND[data.kind]}. Saved ${day(data.created_at)}`} actions={
        <ConfirmButton label="Delete" title="Delete this saved item?" confirmLabel="Delete" onConfirm={async () => { await del(`/saved/${id}`); await qc.invalidateQueries({ queryKey: ["saved"], exact: true }); void go("/saved"); }}><p>This cannot be undone.</p></ConfirmButton>}>{data.title}</PageTitle>
      {topic && <div className="max-w-[44rem] space-y-2.5">{topic.blocks.map((b, i) => b.type === "heading" ? <h2 key={i} className="pt-4">{b.text}</h2> : <p key={i} className={b.type === "item" ? "relative pl-5 before:absolute before:left-1 before:content-['•']" : ""}>{b.text}</p>)}<div className="pt-4"><SourceList sources={[topic.source]} /></div></div>}
      {term && <div className="max-w-3xl space-y-5"><Card><p className="text-xl">{term.simple}</p><p className="mt-3">{term.detail}</p><p lang="ne" className="mt-3">{term.ne.term}: {term.ne.simple}</p></Card><p><Link to={`/dictionary/${term.term_id}`}>Open in the dictionary</Link></p><SourceList sources={term.sources} /></div>}
      {text && <Suspense fallback={<Loading />}><SimplifiedResult r={text.result} source={text.source} /></Suspense>}
      {!topic && !term && !text && <ErrorNote error={{ message: "This saved item was made by a different version of MedPlain and cannot be shown." }} />}
    </article>
  );
}
