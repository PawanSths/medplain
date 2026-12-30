import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, FileUp, LoaderCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { z } from "zod";
import { Button, ButtonLink, Card, ConfirmButton, Empty, ErrorNote, Loading, Note, PageTitle } from "../components/ui";
import { ApiError, get, upload } from "../lib/api";
import { usePrefs, useStatus, useT } from "../lib/app";
import { useDeleteReport, useReport } from "../lib/reports";
import { reportBrief, type ReportBrief } from "../lib/schemas";
import { day } from "../lib/wording";

const STATUS: Record<ReportBrief["status"], { text: string; path: string }> = {
  processing: { text: "Reading", path: "/progress" }, failed: { text: "Could not be read", path: "/progress" }, needs_review: { text: "Waiting for you to check", path: "/verify" }, confirmed: { text: "Ready", path: "" },
};

export const ReportRow = ({ r }: { r: ReportBrief }) => (
  <li className="flex flex-wrap items-baseline justify-between gap-x-4 py-3"><Link to={`/reports/${r.id}${STATUS[r.status].path}`} className="min-w-0 break-words">{r.filename}</Link><span className="text-sm text-soft">{STATUS[r.status].text}. {day(r.created_at)}</span></li>
);

export function ReportsPage() {
  const t = useT();
  const { data: prefs } = usePrefs();
  const remove = useDeleteReport();
  const r = useQuery({ queryKey: ["reports"], queryFn: () => get(z.array(reportBrief), "/reports") });
  return (
    <>
      <PageTitle lead={prefs && (prefs.retention_days ? `Reports are deleted automatically after ${prefs.retention_days} days.` : "Reports are kept until you delete them.")} actions={<ButtonLink to="/reports/new"><FileUp className="size-5" aria-hidden />{t("Choose a report")}</ButtonLink>}>{t("My reports")}</PageTitle>
      <ErrorNote error={r.error} />
      {r.isLoading && <Loading />}
      {r.data && !r.data.length && <Empty title="You have no reports yet">Choose a PDF or a photo of a laboratory report to begin.</Empty>}
      <ul className="divide-y divide-line">
        {r.data?.map((d) => (
          <li key={d.id} className="flex flex-wrap items-center justify-between gap-3 py-4">
            <div className="min-w-0"><Link to={`/reports/${d.id}${STATUS[d.status].path}`} className="text-lg font-bold break-words">{d.filename}</Link><p className="text-sm text-soft">{STATUS[d.status].text}. Added {day(d.created_at)}</p></div>
            <ConfirmButton label={<>Delete<span className="sr-only"> {d.filename}</span></>} title="Delete this report?" confirmLabel="Delete report" onConfirm={() => remove(d.id)}><p>This removes the file, the results, your corrections, explanations and questions from this computer. It cannot be undone.</p></ConfirmButton>
          </li>
        ))}
      </ul>
    </>
  );
}

export function ReportUploadPage() {
  const t = useT();
  const go = useNavigate();
  const qc = useQueryClient();
  const { data: status } = useStatus();
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const send = useMutation({
    mutationFn: (f: File) => {
      const limit = status?.limits.max_upload_mb ?? 15;
      if (!/\.(pdf|jpe?g|png)$/i.test(f.name)) throw new ApiError("unsupported_type", "Please choose a PDF, JPG or PNG file.", 415);
      if (f.size > limit * 1024 * 1024) throw new ApiError("too_large", `This file is larger than ${limit} MB.`, 413);
      return upload(reportBrief, "/reports", f);
    },
    onSuccess: (r) => { void qc.invalidateQueries({ queryKey: ["reports"] }); void go(`/reports/${r.id}/progress`, { replace: true }); },
  });
  const take = (f?: File) => f && send.mutate(f);
  return (
    <div className="max-w-3xl space-y-6">
      <PageTitle lead="MedPlain reads the results, you check them, and then it explains them.">{t("Choose a report")}</PageTitle>
      <div onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files[0]); }}
        className={`rounded-lg border-2 border-dashed px-6 py-12 text-center ${over ? "border-brand bg-tint" : "border-[#8fa5a4] bg-white"}`}>
        <FileUp className="mx-auto mb-3 size-10 text-brand" aria-hidden />
        <p className="mb-4">Drop a file here, or choose one from your computer.</p>
        <input ref={input} id="file" type="file" accept=".pdf,.jpg,.jpeg,.png" aria-label="Report file" className="sr-only" tabIndex={-1} onChange={(e) => { take(e.target.files?.[0]); e.target.value = ""; }} />
        <Button busy={send.isPending} onClick={() => input.current?.click()}>Choose file</Button>
        {status && <p className="mt-4 text-sm text-soft">PDF, JPG or PNG. Up to {status.limits.max_upload_mb} MB and {status.limits.max_pages} pages.</p>}
      </div>
      <ErrorNote error={send.error} />
      <Card><h2 className="mb-2">What works best</h2><ul className="list-disc space-y-1 pl-5"><li>Blood counts, blood sugar, cholesterol, kidney, liver and thyroid reports</li><li>The original PDF from the laboratory</li><li>A straight, sharp photo with good light, if you only have paper</li></ul></Card>
      {status && !status.ocr.engine && <Note tone="check">Photos and scanned pages cannot be read, because no text-reading (OCR) engine is installed. PDFs with real text still work. The installation guide explains how to add one.</Note>}
      <p className="text-soft">Your file is read and kept on this computer{status?.encryption.on ? ", and it is stored encrypted" : ". It is not encrypted, because no secure key store was found"}.</p>
    </div>
  );
}

const STEPS = [["queued", "File accepted"], ["reading_text", "Reading the text"], ["reading_image", "Reading the picture (OCR). This can take a minute."], ["finding_results", "Finding the results"]] as const;

export function ReportProgressPage() {
  const { id = "" } = useParams();
  const go = useNavigate();
  const remove = useDeleteReport();
  const { data: r, error } = useReport(id);
  useEffect(() => {
    if (r?.status === "needs_review" || r?.status === "confirmed") void go(r.status === "confirmed" ? `/reports/${id}` : `/reports/${id}/verify`, { replace: true });
  }, [r?.status, id, go]);
  if (error) return <div className="space-y-4"><ErrorNote error={error} /><Link to="/reports">My reports</Link></div>;
  if (!r) return <Loading />;
  if (r.status === "failed")
    return (
      <div className="max-w-2xl space-y-5"><PageTitle lead={r.filename}>We could not read this report</PageTitle><Note tone="check" role="alert">{r.error}</Note>
        <div className="flex flex-wrap gap-2"><ButtonLink to="/reports/new">Try another file</ButtonLink><Button kind="secondary" onClick={() => void remove(id).then(() => go("/reports"))}>Delete this one</Button></div></div>
    );
  const at = STEPS.findIndex(([k]) => k === r.stage);
  return (
    <div className="max-w-2xl"><PageTitle lead={r.filename}>Reading your report</PageTitle>
      <ol role="status" aria-live="polite" className="space-y-3">
        {STEPS.map(([k, label], i) => (i === 1 && r.kind !== "pdf") || (i === 2 && at !== 2 && r.kind === "pdf") ? null : (
          <li key={k} className={`flex items-center gap-3 ${i > at ? "text-soft" : ""} ${i === at ? "font-bold" : ""}`}>{i < at ? <Check className="size-5 text-brand" aria-label="Done" /> : i === at ? <LoaderCircle className="size-5 animate-spin text-brand" aria-label="Now" /> : <span className="size-5" />}{label}</li>
        ))}
      </ol>
    </div>
  );
}
