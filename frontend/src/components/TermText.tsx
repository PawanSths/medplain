import { X } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import type { Jargon } from "../lib/schemas";

const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Split text around known terms. Exported for tests. */
export function splitTerms(text: string, terms: Jargon[]): { text: string; term?: Jargon }[] {
  if (!terms.length) return [{ text }];
  const by = new Map(terms.map((t) => [t.text.toLowerCase(), t]));
  const pattern = new RegExp(`(?<![\\w-])(${[...by.keys()].sort((a, b) => b.length - a.length).map(esc).join("|")})(?!\\w)`, "gi");
  return text.split(pattern).filter(Boolean).map((part) => ({ text: part, term: by.get(part.toLowerCase()) }));
}

export function TermText({ text, terms }: { text: string; terms: Jargon[] }) {
  const [open, setOpen] = useState<Jargon | null>(null);
  const parts = useMemo(() => splitTerms(text, terms), [text, terms]);
  return (
    <div>
      <p className="whitespace-pre-wrap">
        {parts.map((p, i) =>
          p.term?.simple ? (
            <button key={i} type="button" onClick={() => setOpen(p.term ?? null)} aria-label={`${p.text}: show meaning`} className="border-b-2 border-dotted border-brand font-bold text-brand hover:bg-tint">{p.text}</button>
          ) : p.term ? <span key={i} className="border-b-2 border-dotted border-[#9fb3b1]" title="Medical word. MedPlain has no verified meaning for it.">{p.text}</span> : <span key={i}>{p.text}</span>,
        )}
      </p>
      {open && (
        <div role="status" className="mt-3 flex items-start gap-3 rounded-md border border-line bg-tint px-4 py-3">
          <p className="flex-1"><strong>{open.text}:</strong> {open.simple} <Link to={`/dictionary/${open.term_id}`}>More</Link></p>
          <button type="button" aria-label="Close meaning" onClick={() => setOpen(null)} className="p-1"><X className="size-5" aria-hidden /></button>
        </div>
      )}
    </div>
  );
}
