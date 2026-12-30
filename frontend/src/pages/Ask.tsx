import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { z } from "zod";
import { AiConsent } from "../components/AiConsent";
import { SourceList } from "../components/Sources";
import { Button, Card, Choice, ErrorNote, Field, Loading, Note, PageTitle } from "../components/ui";
import { ApiError, get, post } from "../lib/api";
import { usePrefs, useStatus, useT } from "../lib/app";
import { useReport } from "../lib/reports";
import * as s from "../lib/schemas";

const BASIS = { report: "From your report", general: "General information, not from your report", both: "From your report and general information", not_available: "Not found in your report or in our sources" };
const IDEAS = ["Which values are above the printed range?", "Which values are below the printed range?", "Which results have no reference range?"];

export function AskPage() {
  const { id = "" } = useParams();
  const t = useT();
  const qc = useQueryClient();
  const { data: prefs } = usePrefs();
  const { data: status } = useStatus();
  const report = useReport(id);
  const list = useQuery({ queryKey: ["questions", id], queryFn: () => get(z.array(s.question), `/reports/${id}/questions`) });
  const [text, setText] = useState("");
  const [method, setMethod] = useState<"basic" | "ai">("basic");
  const [asking, setAsking] = useState(false);
  const ask = useMutation({
    mutationFn: ({ question, consent }: { question: string; consent?: string }) => post(s.question, `/reports/${id}/questions`, { question, consent: consent ?? "", method: status?.ai.ready ? method : "basic", language: prefs?.language, level: prefs?.level }),
    onSuccess: (q) => { qc.setQueryData<z.infer<typeof s.question>[]>(["questions", id], (old) => [...(old ?? []), q]); setText(""); setAsking(false); },
    // The server answers "consent_needed" for every question that would go online, so each one is shown first.
    onError: (e) => { if (e instanceof ApiError && e.code === "consent_needed") setAsking(true); },
  });
  if (report.error) return <ErrorNote error={report.error} />;
  if (!report.data || !status || !prefs) return <Loading />;
  if (report.data.status !== "confirmed") return <Navigate to={`/reports/${id}/verify`} replace />;
  const first = report.data.results.find((r) => r.test_id && r.status !== "excluded");
  const ideas = first ? [`What does ${first.known_name ?? first.name} mean?`, ...IDEAS] : IDEAS;
  return (
    <div className="max-w-3xl space-y-6">
      <Link to={`/reports/${id}`}>Back to your report</Link>
      <PageTitle lead="Answers use only the results you confirmed and MedPlain's sources. They cannot tell you what illness you have or what to do about it.">{t("Ask about my report")}</PageTitle>
      <ErrorNote error={list.error} />
      <ul className="space-y-5" aria-live="polite">
        {list.data?.map((q) => (
          <li key={q.id} className="space-y-2" data-testid="answer">
            <p className="text-lg font-bold">{q.question}</p>
            <Card className="space-y-3">
              {q.answer.notice === "ai_language" && <Note>AI answers about reports are not offered in Nepali, so this is MedPlain's own answer.</Note>}
              {q.answer.notice === "ai_rejected" && <Note>The AI answer did not pass our checks, so this is MedPlain's own answer.</Note>}
              <div className="space-y-1.5">{q.answer.text.map((x, i) => <p key={i}>{x}</p>)}</div>
              <p className="text-sm text-soft">{BASIS[q.answer.basis]}.{q.answer.generator !== "template" && " Written by an AI model. It can contain mistakes."}</p>
              {!!q.answer.results.length && <p className="text-sm">Results used: {q.answer.results.map((r, i) => <span key={r.id}>{i > 0 && ", "}<Link to={`/reports/${id}/results/${r.id}`}>{r.name}</Link>{r.page && ` (page ${r.page})`}</span>)}</p>}
              <SourceList sources={q.answer.sources} heading={false} />
            </Card>
          </li>
        ))}
      </ul>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); if (text.trim().length > 1) ask.mutate({ question: text.trim() }); }}>
        <Field label="Your question">{(fid) => <input id={fid} maxLength={500} value={text} onChange={(e) => setText(e.target.value)} className="field" autoComplete="off" />}</Field>
        {status.ai.ready && <Choice label="Answered by" value={method} options={{ basic: "MedPlain", ai: `AI model (${status.ai.is_local ? "on this computer" : "online"})` }} onChange={setMethod} />}
        <Button type="submit" disabled={text.trim().length < 2} busy={ask.isPending}>{t("Ask")}</Button>
      </form>
      {!(ask.error instanceof ApiError && ask.error.code === "consent_needed") && <ErrorNote error={ask.error} />}
      <AiConsent open={asking} onOpenChange={(o) => { setAsking(o); if (!o) ask.reset(); }} reportId={id} language={prefs.language} busy={ask.isPending} question={ask.variables?.question} onAgree={(consent) => ask.variables && ask.mutate({ question: ask.variables.question, consent })} />
      <div><p className="mb-2 font-bold">You could ask</p><ul className="flex flex-wrap gap-2">{ideas.map((i) => <li key={i}><Button kind="secondary" disabled={ask.isPending} onClick={() => ask.mutate({ question: i })}>{i}</Button></li>)}</ul></div>
    </div>
  );
}
