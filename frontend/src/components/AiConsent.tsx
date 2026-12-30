import { useQuery } from "@tanstack/react-query";
import { post } from "../lib/api";
import * as s from "../lib/schemas";
import { Button, ErrorNote, Loading, Modal, Note } from "./ui";

const provider = (p: string) => ({ anthropic: "Anthropic", openai: "OpenAI", gemini: "Google (Gemini)", compatible: "your chosen AI server" })[p] ?? p;

/** Shows exactly what would leave the computer. Nothing is sent until the user agrees. */
export function AiConsent({ open, onOpenChange, onAgree, busy, text, reportId, question, language }: { open: boolean; onOpenChange: (o: boolean) => void; onAgree: (token: string) => void; busy?: boolean; text?: string; reportId?: string; question?: string; language: s.Lang }) {
  const r = useQuery({
    queryKey: ["ai-preview", reportId ?? text, question, language], enabled: open, gcTime: 0,
    queryFn: async () => {
      if (!reportId) return post(s.textPreview, "/text/preview", { text: text ?? "" });
      const p = await post(s.reportPreview, `/reports/${reportId}/ai-preview`, { language, question: question ?? "" });
      const lines = p.payload.results.map((x) => `${String(x.test)}: ${String(x.value)} ${String(x.unit)}, printed range ${String(x.printed_range || "none")}, flag ${String(x.printed_flag || "none")}`);
      return { ...p, removed: 0, text: [...(p.payload.question ? [`Your question: ${p.payload.question}`] : []), ...lines].join("\n"), exact: JSON.stringify(p.payload, null, 2) };
    },
  });
  return (
    <Modal open={open} onOpenChange={onOpenChange} title="Send this to an online AI service?">
      {r.isLoading && <Loading />}
      <ErrorNote error={r.error} />
      {r.data && (
        <div className="space-y-4">
          <p>This information will leave your computer and go to <strong>{provider(r.data.provider)}</strong> (model: {r.data.model}, address: {new URL(r.data.server).host}). Their rules decide how long they keep it.</p>
          <div><p className="label">What will be sent</p><pre className="max-h-56 overflow-auto rounded-md border border-line bg-page p-3 font-sans text-sm whitespace-pre-wrap">{r.data.text}</pre></div>
          {"exact" in r.data && <details><summary className="cursor-pointer font-bold text-brand">Show the exact data, with the dictionary meanings that go with it</summary><pre className="mt-2 max-h-56 overflow-auto rounded-md border border-line bg-page p-3 text-xs whitespace-pre-wrap">{r.data.exact}</pre></details>}
          <p>{reportId ? "Your name, the dates, the laboratory name and the file are not sent. MedPlain asks again for each question, and when you change a result or the AI settings." : `MedPlain removed ${r.data.removed} personal detail(s) it recognised. It can miss some, so please look through the text.`}</p>
          <Note>You can choose Cancel and use MedPlain's own explanation, which works on this computer only.</Note>
          <div className="flex flex-wrap justify-end gap-2"><Button kind="secondary" onClick={() => onOpenChange(false)}>Cancel</Button><Button busy={busy} onClick={() => r.data && onAgree(r.data.token)}>I agree, send it</Button></div>
        </div>
      )}
    </Modal>
  );
}
