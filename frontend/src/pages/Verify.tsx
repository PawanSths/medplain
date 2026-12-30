import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Check, Pencil, Plus } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { Button, Card, ErrorNote, Field, Loading, Note, PageTitle } from "../components/ui";
import { download, patch, post } from "../lib/api";
import { useT } from "../lib/app";
import { useAddResult, useEditResult, useReport, type Edit } from "../lib/reports";
import { meta, reportBrief, type LabResult, type Report } from "../lib/schemas";
import { methodName, REASONS } from "../lib/wording";

const FIELDS = [["name", "Test name"], ["value", "Result"], ["unit", "Unit"], ["range", "Reference range"], ["flag", "Laboratory flag"]] as const;

function EditForm({ start, onSave, onCancel, busy, error }: { start: Omit<Edit, "status">; onSave: (e: Edit) => void; onCancel: () => void; busy: boolean; error: unknown }) {
  const t = useT();
  const [v, setV] = useState({ name: start.name ?? "", value: start.value ?? "", unit: start.unit ?? "", range: start.range ?? "", flag: start.flag ?? "" });
  const submit = (e: FormEvent) => { e.preventDefault(); onSave(v); };
  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        {FIELDS.map(([k, label], i) => <div key={k} className={k === "name" ? "sm:col-span-2" : ""}><Field label={label}>{(id) => <input id={id} autoFocus={i === 1 && !!start.name} required={k === "name" || k === "value"} maxLength={k === "range" ? 200 : k === "name" ? 120 : k === "value" ? 60 : k === "unit" ? 40 : 20} value={v[k]} onChange={(e) => setV({ ...v, [k]: e.target.value })} className="field" />}</Field></div>)}
      </div>
      <p className="text-sm text-soft">Type what the original report shows. Leave the range empty if none is printed.</p>
      <ErrorNote error={error} />
      <div className="flex gap-2"><Button type="submit" busy={busy}>{t("Save")}</Button><Button kind="secondary" onClick={onCancel}>{t("Cancel")}</Button></div>
    </form>
  );
}

function ResultRow({ r, reportId, selected, onSelect }: { r: LabResult; reportId: string; selected: boolean; onSelect: () => void }) {
  const t = useT();
  const [editing, setEditing] = useState(false);
  const edit = useEditResult(reportId);
  const pending = r.must_check && r.status === "unreviewed";
  const excluded = r.status === "excluded";
  const save = (e: Edit) => edit.mutate({ id: r.id, edit: e }, { onSuccess: () => setEditing(false) });
  return (
    <li data-testid="result-row" className={`rounded-lg border bg-white ${selected ? "border-brand ring-1 ring-brand" : pending ? "border-note-line" : "border-line"} ${excluded ? "opacity-70" : ""}`}>
      <button type="button" onClick={onSelect} aria-pressed={selected} className="grid w-full grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] gap-x-4 rounded-t-lg px-4 pt-3 text-left sm:grid-cols-[minmax(0,1.3fr)_minmax(0,.9fr)_minmax(0,1fr)]">
        <span className={`font-bold break-words ${excluded ? "line-through" : ""}`}>{r.name}{r.known_name && r.known_name.toLowerCase() !== r.name.toLowerCase() && <span className="block text-sm font-normal text-soft">{r.known_name}</span>}</span>
        <span className="break-words"><strong className="tabular-nums">{r.value || "No value read"}</strong> {r.unit}{r.flag && <span className="ml-2 rounded border border-line bg-page px-1.5 text-sm">{r.flag}</span>}</span>
        <span className="text-soft max-sm:col-span-2 break-words">{r.range ? `Range ${r.range}` : "No range"}<span className="sr-only">. Show on the page</span></span>
      </button>
      <div className="px-4 pb-3">
        {!!r.reasons.length && !excluded && <ul className={`mt-2 space-y-0.5 text-sm ${pending ? "rounded-md bg-note px-3 py-2 text-note-ink" : "text-soft"}`}>{r.reasons.map((x) => <li key={x} className="flex gap-2">{pending && <AlertCircle className="mt-1 size-4 shrink-0" aria-hidden />}{REASONS[x] ?? x}</li>)}</ul>}
        {editing ? <div className="mt-3 border-t border-line pt-3"><EditForm start={r} onSave={save} onCancel={() => setEditing(false)} busy={edit.isPending} error={edit.error} /></div> : (
          <div className="mt-1 flex flex-wrap items-center gap-x-1">
            {r.status === "unreviewed" ? !!r.value && <Button kind="quiet" className="px-2" onClick={() => save({ status: "confirmed" })}><Check className="size-4" aria-hidden />{t("This is right")}<span className="sr-only">: {r.name}</span></Button>
              : <span className="flex items-center gap-1.5 pr-3 text-sm font-bold text-brand"><Check className="size-4" aria-hidden />{{ confirmed: "Checked", corrected: r.origin === "manual" ? "Added by you" : "Corrected by you", excluded: "Left out" }[r.status]}</span>}
            {!excluded && <Button kind="quiet" className="px-2" onClick={() => { onSelect(); setEditing(true); }}><Pencil className="size-4" aria-hidden />{t("Edit")}<span className="sr-only">: {r.name}</span></Button>}
            <Button kind="quiet" className="px-2" onClick={() => save({ status: excluded ? "unreviewed" : "excluded" })}>{t(excluded ? "Put back" : "Leave out")}<span className="sr-only">: {r.name}</span></Button>
          </div>
        )}
        {!editing && <ErrorNote error={edit.error} />}
        {selected && !editing && (
          <div className="mt-2 border-t border-line pt-2 text-sm text-soft">
            <p>{methodName(r.method)}{r.confidence !== null && `. Reading confidence ${Math.round(r.confidence * 100)}%`}{r.page && `. Page ${r.page}`}</p>
            {r.raw.row && <p>Text as read: “{r.raw.row}”</p>}
            {!!r.corrections.length && <ul>{r.corrections.map((c, i) => <li key={i}>You changed {FIELDS.find(([k]) => k === c.field)?.[1].toLowerCase()} from “{c.old || "empty"}” to “{c.new || "empty"}”.</li>)}</ul>}
          </div>
        )}
      </div>
    </li>
  );
}

function PageView({ report, selected }: { report: Report; selected?: LabResult }) {
  const [page, setPage] = useState(report.pages[0]?.number ?? 1);
  const [zoom, setZoom] = useState(false);
  const mark = useRef<HTMLDivElement>(null);
  useEffect(() => { if (selected?.page) setPage(selected.page); }, [selected]);
  useEffect(() => { mark.current?.scrollIntoView({ block: "nearest", inline: "nearest" }); }, [selected, page, zoom]);
  const b = selected?.page === page ? selected.bbox : null;
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2>Original report</h2>
        <div className="flex items-center gap-1">
          {report.pages.length > 1 && <label className="text-sm">Page <select value={page} onChange={(e) => setPage(Number(e.target.value))} className="rounded border border-[#8fa5a4] bg-white px-2 py-1">{report.pages.map((p) => <option key={p.number}>{p.number}</option>)}</select></label>}
          <Button kind="quiet" className="px-2 text-sm" onClick={() => setZoom(!zoom)}>{zoom ? "Fit to width" : "Make larger"}</Button>
        </div>
      </div>
      <div className="max-h-[78dvh] overflow-auto rounded-md border border-line bg-white" tabIndex={0} role="region" aria-label="Original page">
        <div className="relative" style={{ width: zoom ? "190%" : "100%" }}>
          <img src={`/api/reports/${report.id}/pages/${page}/image`} alt={`Page ${page} of the original report`} className="block w-full" />
          {b && <div ref={mark} aria-hidden className="absolute rounded-sm border-2 border-brand bg-brand/12" style={{ left: `${(b[0] ?? 0) * 100 - 0.6}%`, top: `${(b[1] ?? 0) * 100 - 0.5}%`, width: `${((b[2] ?? 0) - (b[0] ?? 0)) * 100 + 1.2}%`, height: `${((b[3] ?? 0) - (b[1] ?? 0)) * 100 + 1}%` }} />}
        </div>
      </div>
      <Button kind="quiet" className="mt-1 -ml-4 text-sm" onClick={() => void download(`/reports/${report.id}/original`, report.filename)}>Download the original file</Button>
    </div>
  );
}

function Details({ report }: { report: Report }) {
  const qc = useQueryClient();
  const m = report.meta;
  const [v, setV] = useState({ laboratory: m?.laboratory ?? "", collected_date: m?.collected_date ?? "", reported_date: m?.reported_date ?? "" });
  const save = useMutation({ mutationFn: () => patch(meta, `/reports/${report.id}/meta`, v), onSuccess: () => qc.invalidateQueries({ queryKey: ["report", report.id] }) });
  const unclear = (raw?: string | null, iso?: string | null) => (raw && !iso ? `The report says “${raw}”. Day and month could be read two ways, so please choose the date.` : raw ? `Printed as ${raw}` : undefined);
  return (
    <details className="rounded-lg border border-line bg-white px-4 py-3" open={!!(m?.collected_raw && !m.collected_date)}>
      <summary className="cursor-pointer font-bold">Dates and laboratory</summary>
      <form className="mt-3 space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Laboratory">{(id) => <input id={id} maxLength={200} value={v.laboratory} onChange={(e) => setV({ ...v, laboratory: e.target.value })} className="field" />}</Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Sample collected" help={unclear(m?.collected_raw, m?.collected_date)}>{(id, h) => <input id={id} aria-describedby={h} type="date" value={v.collected_date} onChange={(e) => setV({ ...v, collected_date: e.target.value })} className="field" />}</Field>
          <Field label="Report date" help={unclear(m?.reported_raw, m?.reported_date)}>{(id, h) => <input id={id} aria-describedby={h} type="date" value={v.reported_date} onChange={(e) => setV({ ...v, reported_date: e.target.value })} className="field" />}</Field>
        </div>
        <div className="flex items-center gap-3"><Button type="submit" kind="secondary" busy={save.isPending}>Save details</Button>{save.isSuccess && <span role="status">Saved</span>}</div>
        <ErrorNote error={save.error} />
      </form>
    </details>
  );
}

export function VerifyPage() {
  const { id = "" } = useParams();
  const t = useT();
  const go = useNavigate();
  const qc = useQueryClient();
  const { data: r, error } = useReport(id);
  const [selected, setSelected] = useState<string>();
  const [adding, setAdding] = useState(false);
  const add = useAddResult(id);
  const confirm = useMutation({
    mutationFn: () => post(reportBrief, `/reports/${id}/confirm`),
    onSuccess: async () => { qc.removeQueries({ queryKey: ["explanation", id] }); await qc.invalidateQueries({ queryKey: ["report", id] }); void qc.invalidateQueries({ queryKey: ["reports"] }); void go(`/reports/${id}`); },
  });
  if (error) return <div className="space-y-4"><ErrorNote error={error} /><Link to="/reports">My reports</Link></div>;
  if (!r) return <Loading />;
  if (r.status === "processing" || r.status === "failed") return <Navigate to={`/reports/${id}/progress`} replace />;
  const kept = r.results.filter((x) => x.status !== "excluded");
  const pending = kept.filter((x) => x.must_check && x.status === "unreviewed");
  const ocr = r.pages.some((p) => p.method.startsWith("ocr"));
  return (
    <div className="space-y-6">
      <PageTitle lead="Compare each line with the original. Choose a line to see where it came from.">{t("Check the results")}</PageTitle>
      {r.meta?.warnings.includes("poor_scan") && <Note tone="check">This scan is hard to read, so expect mistakes. A sharper photo or the original PDF would work better.</Note>}
      {ocr && <Note>These results were read from a picture. Numbers can be misread, so please look at every line.</Note>}
      <div className="grid items-start gap-7 lg:grid-cols-2">
        <div className="lg:sticky lg:top-6"><PageView report={r} selected={r.results.find((x) => x.id === selected)} /></div>
        <div className="space-y-4">
          <p role="status" className="font-bold">{!r.results.length ? "No results were found. You can add them by hand." : pending.length ? `${r.results.length} results found. ${pending.length} must be checked before you continue.` : `${r.results.length} results found. Check them, then confirm.`}</p>
          <ul className="space-y-3">{r.results.map((x) => <ResultRow key={x.id} r={x} reportId={id} selected={x.id === selected} onSelect={() => setSelected(x.id)} />)}</ul>
          {adding ? <Card><h3 className="mb-3">Add a result</h3><EditForm start={{}} busy={add.isPending} error={add.error} onCancel={() => setAdding(false)} onSave={(e) => add.mutate(e, { onSuccess: () => setAdding(false) })} /></Card> : <Button kind="secondary" onClick={() => setAdding(true)}><Plus className="size-4" aria-hidden />Add a missing result</Button>}
          <Details key={r.id} report={r} />
          <Card className="space-y-3 border-brand">
            <p>By confirming, you say that these {kept.length} results match your report. MedPlain explains only what you confirm.</p>
            <Button disabled={!!pending.length || !kept.length} busy={confirm.isPending} onClick={() => confirm.mutate()}>{t("Confirm these results")}</Button>
            {!!pending.length && <p className="text-sm text-soft">First check, edit or leave out: {pending.map((x) => x.name).join(", ")}.</p>}
            <ErrorNote error={confirm.error} />
          </Card>
        </div>
      </div>
    </div>
  );
}
