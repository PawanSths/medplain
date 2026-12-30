import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AnalysisTable } from "../components/ReadabilityViews";
import { TermText } from "../components/TermText";
import { Button, Card, ErrorNote, Field, PageTitle } from "../components/ui";
import { post } from "../lib/api";
import { analysis } from "../lib/schemas";

export default function ReadabilityPage() {
  const [text, setText] = useState("");
  const go = useNavigate();
  const run = useMutation({ mutationFn: (t: string) => post(analysis, "/text/analyze", { text: t }) });
  return (
    <div className="space-y-7">
      <PageTitle lead="See how hard a text is to read, and which sentences and words make it hard. Nothing you type here leaves this computer.">Readability analyzer</PageTitle>
      <Card className="space-y-4">
        <Field label="Text to check">{(id) => <textarea id={id} rows={8} maxLength={20000} value={text} onChange={(e) => setText(e.target.value)} className="field" />}</Field>
        <div className="flex flex-wrap gap-2"><Button disabled={!text.trim()} busy={run.isPending} onClick={() => run.mutate(text)}>Check readability</Button>{run.data && <Button kind="secondary" onClick={() => void go("/simplify", { state: { text } })}>Simplify and compare</Button>}</div>
        <ErrorNote error={run.error} />
      </Card>
      {run.data && run.variables && (
        <div className="grid gap-5 lg:grid-cols-2">
          <Card><h2 className="mb-3">Measures</h2><AnalysisTable a={run.data} /></Card>
          <div className="space-y-5">
            <Card><h2 className="mb-1">Your text</h2><p className="mb-3 text-sm text-soft">Medical words are underlined. Choose one to see its meaning.</p><TermText text={run.variables} terms={run.data.medical_terms} /></Card>
            {!!run.data.long_sentences.length && <Card><h2 className="mb-3">Long sentences</h2><ul className="list-disc space-y-2 pl-5">{run.data.long_sentences.map((x, i) => <li key={i}>{x}</li>)}</ul></Card>}
          </div>
        </div>
      )}
    </div>
  );
}
