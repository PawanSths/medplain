import { useQuery, useQueryClient } from "@tanstack/react-query";
import { SourceList } from "../components/Sources";
import { ConfirmButton, ErrorNote, Loading, PageTitle } from "../components/ui";
import { del, get } from "../lib/api";
import { sourcesPage } from "../lib/schemas";
import { day } from "../lib/wording";

export function LibraryPage() {
  const qc = useQueryClient();
  const r = useQuery({ queryKey: ["sources"], queryFn: () => get(sourcesPage, "/sources") });
  if (r.isLoading) return <Loading />;
  if (!r.data) return <ErrorNote error={r.error} />;
  return (
    <div className="space-y-9">
      <PageTitle lead="Where MedPlain's information comes from. MedlinePlus and openFDA are public services of the United States government. They do not endorse MedPlain.">Medical sources</PageTitle>
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3"><h2>Pages you have opened</h2>
          {!!r.data.retrieved.length && <ConfirmButton label="Clear this list" title="Clear your lookup history?" confirmLabel="Clear history" onConfirm={async () => { await del("/lookup-history"); await qc.invalidateQueries(); }}><p>This removes the pages below, your recent searches and saved copies of search answers. Items you saved yourself stay.</p></ConfirmButton>}</div>
        {r.data.retrieved.length ? <SourceList sources={r.data.retrieved} heading={false} /> : <p className="text-soft">Nothing yet. Topics and medicine labels you open will be listed here with the date.</p>}
      </section>
      <section>
        <h2>Sources used in the dictionary</h2>
        <p className="mb-3 text-soft">{r.data.dictionary.length} MedlinePlus pages. Links last checked {day(r.data.dictionary_checked)}.</p>
        <ul className="grid gap-x-10 md:grid-cols-2">{r.data.dictionary.map((s) => <li key={s.url} className="border-b border-line py-3"><a href={s.url} target="_blank" rel="noreferrer noopener">{s.title}</a><span className="block text-sm text-soft">Used for: {s.used_for.join(", ")}</span></li>)}</ul>
      </section>
    </div>
  );
}
