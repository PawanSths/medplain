import * as Tabs from "@radix-ui/react-tabs";
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { SaveButton } from "../components/SaveButton";
import { SourceList } from "../components/Sources";
import { Button, Card, Empty, ErrorNote, Loading, Note, PageTitle } from "../components/ui";
import { get, qs } from "../lib/api";
import { useT } from "../lib/app";
import * as s from "../lib/schemas";

const EXAMPLES = ["High blood pressure", "Diabetes", "Asthma", "Heart disease", "Cholesterol", "Kidney tests", "Thyroid diseases", "Anemia"];

function SearchBox({ label, value, onSearch, hint }: { label: string; value: string; onSearch: (q: string) => void; hint: string }) {
  const [text, setText] = useState(value);
  const t = useT();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (text.trim()) onSearch(text.trim());
  };
  return (
    <form role="search" onSubmit={submit} className="max-w-2xl">
      <label className="label" htmlFor={`q-${label}`}>{label}</label>
      <div className="flex gap-2"><input id={`q-${label}`} type="search" maxLength={80} value={text} onChange={(e) => setText(e.target.value)} className="field" /><Button type="submit">{t("Search")}</Button></div>
      <p className="mt-1 text-sm text-soft">{hint}</p>
    </form>
  );
}

function TopicSearch({ q, onSearch }: { q: string; onSearch: (q: string) => void }) {
  const r = useQuery({ queryKey: ["topics", q], queryFn: () => get(s.topicSearch, `/topics?${qs({ q })}`), enabled: !!q });
  const history = useQuery({ queryKey: ["topic-history", q], queryFn: () => get(z.array(z.string()), "/topics/history") });
  return (
    <div className="space-y-6">
      <SearchBox key={q} label="Search health topics" value={q} onSearch={onSearch} hint="Your search words are sent to MedlinePlus, a service of the US National Library of Medicine." />
      {!q && (
        <div><p className="mb-2 font-bold">{history.data?.length ? "Your recent searches" : "Common topics"}</p>
          <ul className="flex flex-wrap gap-2">{(history.data?.length ? history.data : EXAMPLES).map((e) => <li key={e}><Button kind="secondary" onClick={() => onSearch(e)}>{e}</Button></li>)}</ul></div>
      )}
      {r.isLoading && <Loading label="Searching MedlinePlus" />}
      <ErrorNote error={r.error} />
      {r.data?.stale && <Note>MedlinePlus could not be reached, so these are results from an earlier search.</Note>}
      {r.data && !r.data.results.length && <Empty title="No topics found">Try another word or a more common name. You can also <Link to={`/dictionary?${qs({ q })}`}>look in the dictionary</Link>.</Empty>}
      {!!r.data?.results.length && (
        <ul className="divide-y divide-line border-y border-line">
          {r.data.results.map((t) => (
            <li key={t.id} className="py-4">
              <h2><Link to={`/topics/${t.id}?${qs({ title: t.title })}`}>{t.title}</Link></h2>
              {!!t.also_called.length && <p className="text-sm text-soft">Also called: {t.also_called.slice(0, 5).join(", ")}</p>}
              <p className="mt-1 max-w-[46rem]">{t.short}</p>
              <p className="mt-1 text-sm text-soft">Source: {t.source.name}. <a href={t.url} target="_blank" rel="noreferrer noopener">Read on MedlinePlus</a></p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function MedicineSearch({ q, onSearch }: { q: string; onSearch: (q: string) => void }) {
  const r = useQuery({ queryKey: ["medicines", q], queryFn: () => get(s.medicines, `/medicines?${qs({ q })}`), enabled: !!q });
  return (
    <div className="space-y-6">
      <SearchBox key={q} label="Search medicine labels" value={q} onSearch={onSearch} hint="The medicine name is sent to openFDA, a service of the US Food and Drug Administration." />
      <Note>This is the official text from United States labels, written for professionals. It does not show whether a medicine is right for you. Do not change your medicines because of what you read here.</Note>
      {r.isLoading && <Loading label="Searching medicine labels" />}
      <ErrorNote error={r.error} />
      {r.data && !r.data.results.length && <Empty title="No labels found">Check the spelling, or try the generic name.</Empty>}
      {r.data?.results.map((m) => (
        <Card key={m.source.url} className="space-y-3">
          <div><h2>{m.title}</h2><p className="text-soft">{m.generic_name}{m.manufacturer && `. ${m.manufacturer}`}</p></div>
          {m.sections.map((x) => (
            <details key={x.id} className="border-t border-line pt-2">
              <summary className="cursor-pointer py-1 font-bold">{x.label}</summary>
              <p className="mt-1 text-sm font-bold text-soft">Official label text</p><p className="mt-1">{x.text}{x.shortened && "…"}</p>
              {x.shortened && <p className="mt-1 text-sm text-soft">This section is longer. Read the full label at the source.</p>}
              <p className="mt-2"><Link to="/simplify" state={{ text: x.text }}>Simplify this text</Link></p>
            </details>
          ))}
          <SourceList sources={[m.source]} heading={false} />
        </Card>
      ))}
    </div>
  );
}

export function TopicsPage() {
  const [params, set] = useSearchParams();
  const tab = params.get("tab") === "medicines" ? "medicines" : "topics";
  const q = params.get("q") ?? "";
  const go = (t: string) => (value: string) => set({ tab: t, q: value });
  const trigger = "min-h-11 border-b-3 border-transparent px-4 py-2 data-[state=active]:border-brand data-[state=active]:font-bold";
  return (
    <>
      <PageTitle lead="Reliable health information from public sources, with links to the original.">Health topics and medicines</PageTitle>
      <Tabs.Root value={tab} onValueChange={(v) => set({ tab: v })}>
        <Tabs.List aria-label="What to search" className="mb-6 flex border-b border-line"><Tabs.Trigger value="topics" className={trigger}>Health topics</Tabs.Trigger><Tabs.Trigger value="medicines" className={trigger}>Medicines</Tabs.Trigger></Tabs.List>
        <Tabs.Content value="topics"><TopicSearch q={q} onSearch={go("topics")} /></Tabs.Content>
        <Tabs.Content value="medicines"><MedicineSearch q={q} onSearch={go("medicines")} /></Tabs.Content>
      </Tabs.Root>
    </>
  );
}

export function TopicPage() {
  const { id = "" } = useParams();
  const [params] = useSearchParams();
  const go = useNavigate();
  const r = useQuery({ queryKey: ["topic", id], queryFn: () => get(s.topic, `/topics/${id}?${qs({ title: params.get("title") ?? "" })}`) });
  if (r.isLoading) return <Loading label="Opening the topic" />;
  if (!r.data) return <div className="space-y-4"><ErrorNote error={r.error} /><Link to="/topics">Search again</Link></div>;
  const t = r.data;
  // One section at a time gives a clearer comparison and keeps within the text limit.
  const sections: { heading: string; blocks: typeof t.blocks }[] = [];
  for (const b of t.blocks) {
    if (b.type === "heading" || !sections.length) sections.push({ heading: b.type === "heading" ? b.text : t.title, blocks: b.type === "heading" ? [] : [b] });
    else sections.at(-1)?.blocks.push(b);
  }
  const textOf = (x: (typeof sections)[number]) => x.blocks.filter((b) => b.type !== "notice").map((b) => b.text).join("\n\n");
  return (
    <article className="space-y-7">
      <PageTitle lead={t.also_called.length ? `Also called: ${t.also_called.slice(0, 6).join(", ")}` : undefined} actions={<SaveButton kind="topic" title={t.title} body={{ topic_id: t.id, blocks: t.blocks, source: t.source }} />}>{t.title}</PageTitle>
      {t.source.stale && <Note>MedlinePlus could not be reached, so this is an older copy.</Note>}
      <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_16rem]">
        <div className="max-w-[44rem] space-y-7">
          {sections.map((x, i) => (
            <section key={i}>
              <h2>{x.heading}</h2>
              <div className="mt-2 space-y-2.5">{x.blocks.map((b, j) => b.type === "notice" ? <Note key={j}>{b.text} <a href={t.source.url} target="_blank" rel="noreferrer noopener">Open the page</a></Note> : b.type === "item" ? <p key={j} className="relative pl-5 before:absolute before:left-1 before:content-['•']">{b.text}</p> : <p key={j}>{b.text}</p>)}</div>
              {textOf(x).length > 60 && <Button kind="quiet" className="mt-2 -ml-4" onClick={() => void go("/simplify", { state: { text: textOf(x), title: `${t.title}: ${x.heading}`, source: t.source } })}>Simplify this part<span className="sr-only">: {x.heading}</span></Button>}
            </section>
          ))}
        </div>
        <aside className="space-y-6">
          <SourceList sources={[t.source]} />
          {!!t.related.length && <div><h3 className="mb-2">Related topics</h3><ul className="space-y-1.5">{t.related.map((x) => <li key={x.id}><Link to={`/topics/${x.id}?${qs({ title: x.title })}`}>{x.title}</Link></li>)}</ul></div>}
        </aside>
      </div>
    </article>
  );
}
