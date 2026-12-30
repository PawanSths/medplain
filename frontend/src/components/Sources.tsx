import type { Source } from "../lib/schemas";
import { day } from "../lib/wording";
import { useT } from "../lib/app";

export function SourceList({ sources, heading = true }: { sources: Source[]; heading?: boolean }) {
  const t = useT();
  if (!sources.length) return null;
  const unique = [...new Map(sources.toReversed().map((s) => [s.url, s])).values()].toReversed();
  return (
    <div>
      {heading && <h3 className="mb-2">{t("Sources")}</h3>}
      <ul className="space-y-2">
        {unique.map((s) => (
          <li key={s.url} className="text-[0.95rem]">
            <a href={s.url} target="_blank" rel="noreferrer noopener">{s.title}<span className="sr-only"> (opens the source website)</span></a>
            <span className="block text-sm text-soft">
              Source: {s.name}{s.section ? `. ${s.section}` : ""}{s.last_updated ? `. Updated ${s.last_updated}` : ""}{s.retrieved_at ? `. Retrieved ${day(s.retrieved_at)}` : ""}
              {s.stale ? ". The source could not be reached just now, so this is an older copy." : ""}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
