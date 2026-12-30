import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Download, Minus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { AiConsent } from "../components/AiConsent";
import { RangeBar } from "../components/RangeBar";
import { SourceList } from "../components/Sources";
import { Button, ButtonLink, Card, Choice, ConfirmButton, ErrorNote, Loading, Note, PageTitle } from "../components/ui";
import { ApiError, download, get, post } from "../lib/api";
import { usePrefs, useStatus, useT } from "../lib/app";
import { useDeleteReport, useReport } from "../lib/reports";
import * as s from "../lib/schemas";
import { generatorName, LANGUAGE, LEVEL, POSITION } from "../lib/wording";
import { z } from "zod";

const useExplanation = (id: string, on: boolean) => useQuery({ queryKey: ["explanation", id], enabled: on, staleTime: Infinity, queryFn: () => get(s.explanation.nullable(), `/reports/${id}/explanation`) });

export function PositionLabel({ position }: { position: s.Position }) {
  const t = useT();
  const Icon = { above: ArrowUp, below: ArrowDown, within: Minus, undetermined: Minus }[position];
  const outside = position === "above" || position === "below";
  return <span className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-0.5 text-sm font-bold ${outside ? "border-brand bg-tint text-brand-dark" : "border-line text-soft"}`}>{outside && <Icon className="size-4" aria-hidden />}{t(POSITION[position])}</span>;
}

function ResultFacts({ r }: { r: s.ExplainedResult }) {
  const t = useT();
  return (
    <dl className="flex flex-wrap gap-x-8 gap-y-2">
      <div><dt className="text-sm text-soft">{t("Result")}</dt><dd className="text-xl font-bold tabular-nums">{r.value} {r.unit}</dd></div>
      <div><dt className="text-sm text-soft">{t("Printed range")}</dt><dd className="text-xl tabular-nums">{r.range || "Not printed"}</dd></div>
      {r.flag && <div><dt className="text-sm text-soft">{t("Laboratory flag")}</dt><dd className="text-xl">{r.flag}</dd></div>}
    </dl>
  );
}

function AiText({ text }: { text: string }) {
  return <div className="border-l-3 border-line pl-4"><p>{text}</p><p className="text-sm text-soft">Written by an AI model. It can contain mistakes.</p></div>;
}

export function ReportPage() {
  const { id = "" } = useParams();
  const t = useT();
  const go = useNavigate();
  const qc = useQueryClient();
  const remove = useDeleteReport();
  const { data: prefs } = usePrefs();
  const { data: status } = useStatus();
  const report = useReport(id);
  const confirmed = report.data?.status === "confirmed";
  const saved = useExplanation(id, confirmed);
  const [asking, setAsking] = useState(false);
  const [method, setMethod] = useState<"basic" | "ai">("basic");
  const started = useRef(false);
  const make = useMutation({
    mutationFn: (o: { language: s.Lang; level: s.Level; method: "basic" | "ai" }) => post(s.explanation, `/reports/${id}/explain`, o),
    onSuccess: (e) => { qc.setQueryData(["explanation", id], e); setAsking(false); },
  });
  const consent = useMutation({ mutationFn: (token: string) => post(z.object({ agreed: z.boolean() }), `/reports/${id}/ai-consent`, { agree: true, token }) });
  const file = useMutation({ mutationFn: (f: "pdf" | "html") => download(`/reports/${id}/export?format=${f}`, `medplain-report.${f}`) });
  const { mutate } = make;
  useEffect(() => {
    if (confirmed && prefs && saved.data === null && !started.current) {
      started.current = true;
      mutate({ language: prefs.language, level: prefs.level, method: "basic" });
    }
  }, [confirmed, prefs, saved.data, mutate]);

  if (report.error) return <div className="space-y-4"><ErrorNote error={report.error} /><Link to="/reports">My reports</Link></div>;
  if (!report.data || !status) return <Loading />;
  if (!confirmed) return <Navigate to={`/reports/${id}/${report.data.status === "needs_review" ? "verify" : "progress"}`} replace />;
  const e = saved.data;
  if (!e) return <><ErrorNote error={saved.error ?? make.error} />{!make.error && <Loading label="Preparing your explanation" />}</>;
  const run = (o: Partial<{ language: s.Lang; level: s.Level; method: "basic" | "ai" }>) => {
    const next = { language: e.language, level: e.level, method, ...o };
    if (next.language === "ne") next.method = "basic"; // see docs/MEDICAL_SAFETY.md: AI report text is checked word by word, in English only
    setMethod(next.method);
    make.mutate(next, { onError: (err) => { if (err instanceof ApiError && err.code === "consent_needed") setAsking(true); else setMethod(e.generator === "template" ? "basic" : "ai"); } });
  };
  const L = e.language === "ne" ? "ne" : undefined;
  return (
    <div className="space-y-8">
      <PageTitle lead={report.data.filename} actions={<><ButtonLink to={`/reports/${id}/ask`}>{t("Ask about my report")}</ButtonLink><Button kind="secondary" busy={file.isPending} onClick={() => file.mutate("pdf")}><Download className="size-4" aria-hidden />{t("Download PDF")}</Button></>}>{t("Your simplified report")}</PageTitle>
      <ErrorNote error={file.error} />
      <Note><span lang={L}>{e.disclaimer}</span></Note>
      <Card className="flex flex-wrap items-end gap-x-9 gap-y-4">
        <Choice label="How simple?" value={e.level} options={LEVEL} onChange={(level) => run({ level })} />
        <Choice label="Language" value={e.language} options={LANGUAGE} onChange={(language) => run({ language })} />
        {status.ai.ready && e.language === "ne" && <p className="text-sm text-soft">AI text about reports is not offered in Nepali, because MedPlain cannot check it well enough.</p>}
        {status.ai.ready && e.language !== "ne" && <Choice label="Written by" value={e.generator === "template" ? "basic" : "ai"} options={{ basic: "MedPlain", ai: `MedPlain and AI (${status.ai.is_local ? "on this computer" : "online"})` }} onChange={(m) => run({ method: m })} />}
        {make.isPending && <Loading label="Updating" />}
      </Card>
      {!(make.error instanceof ApiError && make.error.code === "consent_needed") && <ErrorNote error={make.error} />}
      <AiConsent open={asking} onOpenChange={(o) => { setAsking(o); if (!o) { setMethod("basic"); make.reset(); } }} reportId={id} language={e.language} busy={consent.isPending || make.isPending} onAgree={(token) => consent.mutate(token, { onSuccess: () => run({ method: "ai" }) })} />
      {e.translation_notice && <Note>The Nepali wording has not been checked by medical translators. Medical words are also shown in English.</Note>}
      <section lang={L} className="max-w-[46rem]"><h2 className="mb-2">{t("Summary")}</h2><div className="space-y-2">{e.summary.map((x) => <p key={x}>{x}</p>)}{e.ai_summary && <AiText text={e.ai_summary} />}</div></section>
      <section>
        <h2 className="mb-3">{t("Your results")}</h2>
        <ul className="space-y-4">
          {e.results.map((r) => (
            <li key={r.id} data-testid="explained-result"><Card className="grid gap-x-8 gap-y-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
              <div><div className="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1"><h3><Link to={`/reports/${id}/results/${r.id}`}>{r.name}</Link></h3><PositionLabel position={r.position} /></div><ResultFacts r={r} /><RangeBar {...r} /></div>
              <div lang={L} className="space-y-2">{r.measures && <p>{r.measures}</p>}<p>{r.position_text}</p>{r.ai_text && <AiText text={r.ai_text} />}<p className="text-sm text-soft">{r.limitations.join(" ")}</p></div>
            </Card></li>
          ))}
        </ul>
      </section>
      <div className="grid gap-8 lg:grid-cols-2">
        <section lang={L}><h2 className="mb-2">{t("What this report does not tell us")}</h2><ul className="list-disc space-y-1.5 pl-5">{e.gaps.map((g) => <li key={g}>{g}</li>)}</ul></section>
        <section lang={L}><h2 className="mb-2">{t("Questions to discuss with a healthcare professional")}</h2><ul className="list-disc space-y-1.5 pl-5">{e.questions.map((g) => <li key={g}>{g}</li>)}</ul></section>
      </div>
      <section><h2 className="mb-3">{t("Words explained")}</h2><dl lang={L} className="grid gap-x-10 gap-y-3 md:grid-cols-2">{e.terms.map((x) => <div key={x.id}><dt><Link to={`/dictionary/${x.id}`} className="font-bold">{x.label}</Link>{!!x.abbreviations.length && <span className="text-soft"> ({x.abbreviations.join(", ")})</span>}</dt><dd>{x.simple}</dd></div>)}</dl></section>
      <SourceList sources={e.sources} />
      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-5">
        <p className="mr-auto text-sm text-soft">Written by {generatorName(e.generator)}.</p>
        <Button kind="secondary" busy={file.isPending} onClick={() => file.mutate("html")}>Download as web page</Button>
        <ButtonLink to={`/reports/${id}/verify`} kind="secondary">Check results again</ButtonLink>
        <ConfirmButton label={t("Delete report")} title="Delete this report?" confirmLabel="Delete report" onConfirm={async () => { await remove(id); void go("/reports"); }}><p>This removes the file, the results, your corrections, explanations and questions from this computer. It cannot be undone.</p></ConfirmButton>
      </div>
    </div>
  );
}

export function ResultPage() {
  const { id = "", rid = "" } = useParams();
  const t = useT();
  const report = useReport(id);
  const ex = useExplanation(id, report.data?.status === "confirmed");
  const r = ex.data?.results.find((x) => x.id === rid);
  const original = report.data?.results.find((x) => x.id === rid);
  const more = useMutation({ mutationFn: () => get(s.education, `/lab-tests/${r?.test_id}/education`) });
  if (report.error) return <ErrorNote error={report.error} />;
  if (!report.data || ex.isLoading) return <Loading />;
  if (!r || !ex.data) return <div className="space-y-4"><PageTitle>We could not find that result</PageTitle><Link to={`/reports/${id}`}>Back to your report</Link></div>;
  const L = ex.data.language === "ne" ? "ne" : undefined;
  const b = original?.bbox;
  const page = report.data.pages.find((p) => p.number === original?.page);
  return (
    <article className="max-w-3xl space-y-6">
      <Link to={`/reports/${id}`}>Back to your report</Link>
      <PageTitle lead={r.term?.label}>{r.name}</PageTitle>
      <Card className="space-y-3"><PositionLabel position={r.position} /><ResultFacts r={r} /><RangeBar {...r} /><p lang={L}>{r.position_text}</p></Card>
      {r.measures && <section><h2 className="mb-1">{t("What it measures")}</h2><p lang={L} className="text-lg">{r.measures}</p>{r.term && <p className="mt-2"><Link to={`/dictionary/${r.term.id}`}>Read more in the dictionary</Link></p>}</section>}
      {r.ai_text && <AiText text={r.ai_text} />}
      <section><h2 className="mb-1">What to keep in mind</h2><ul lang={L} className="list-disc space-y-1 pl-5">{r.limitations.map((x) => <li key={x}>{x}</li>)}</ul></section>
      {b && page && original && (
        <section><h2 className="mb-2">Where it is in your report</h2><p className="mb-2 text-soft">Page {original.page}</p>
          <div className="relative overflow-hidden rounded-md border border-line bg-white" style={{ aspectRatio: `${page.width} / ${page.height * 0.16}` }}>
            <img src={`/api/reports/${id}/pages/${original.page}/image`} alt={`The line in the original: ${original.raw.row}`} className="absolute left-0 w-full" style={{ top: `${-(Math.max(0, Math.min(0.84, (b[1] ?? 0) - 0.07)) / 0.16) * 100}%` }} />
          </div>
          {!!original.corrections.length && <p className="mt-2 text-sm text-soft">You corrected this line. First read as: “{original.raw.row}”.</p>}</section>
      )}
      <SourceList sources={r.sources} />
      {r.test_id && (
        <section className="space-y-3"><Button kind="secondary" busy={more.isPending} onClick={() => more.mutate()}>Find more at MedlinePlus</Button><p className="text-sm text-soft">Only a standard code for the test name is sent. Your result is not sent.</p><ErrorNote error={more.error} />{more.data && (more.data.items.length ? <SourceList sources={more.data.items} heading={false} /> : <p>No matching pages were found.</p>)}</section>
      )}
    </article>
  );
}
