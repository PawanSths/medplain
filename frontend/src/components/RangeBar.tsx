import type { Position } from "../lib/schemas";

const num = (s: string) => (/^\d+(,\d{2,3})*(\.\d+)?$|^\.\d+$/.test(s.trim()) ? Number(s.replace(/,/g, "")) : null);

export function readRange(text: string): { low: number | null; high: number | null } | null {
  const t = text.replace(/,/g, "").trim();
  let m = /^\(?\s*([\d.]+)\s*(?:-|–|—|to)\s*([\d.]+)\s*\)?$/.exec(t);
  if (m) return { low: Number(m[1]), high: Number(m[2]) };
  m = /^\(?\s*(<=?|≤|>=?|≥|up to)\s*([\d.]+)\s*\)?$/i.exec(t);
  return m ? (/[<≤]|up/i.test(m[1] ?? "") ? { low: null, high: Number(m[2]) } : { low: Number(m[2]), high: null }) : null;
}

/** Where a number sits next to the printed range. One calm colour: this is a comparison, not an alarm. */
export function RangeBar({ value, range, unit, position }: { value: string; range: string; unit: string; position: Position }) {
  const v = num(value);
  const r = readRange(range);
  if (v === null || !r || position === "undetermined") return null;
  const lo = r.low ?? 0;
  const hi = r.high ?? Math.max(lo * 2, v * 1.15);
  const span = hi - lo || 1;
  const min = r.low === null ? 0 : Math.min(lo - span * 0.5, v - span * 0.12);
  const max = r.high === null ? hi : Math.max(hi + span * 0.5, v + span * 0.12);
  const at = (x: number) => `${Math.min(100, Math.max(0, ((x - min) / (max - min)) * 100))}%`;
  return (
    <div role="img" aria-label={`Result ${value} ${unit}. Printed range ${range}.`} className="relative mt-2 mb-7 h-9 max-w-md">
      <div className="absolute top-5 h-2.5 w-full rounded-full bg-[#dfe6e4]" />
      <div className="absolute top-5 h-2.5 rounded-full bg-[#8fc1bd]" style={{ left: at(lo), width: `calc(${at(hi)} - ${at(lo)})` }} />
      <div className="absolute top-3 h-6.5 w-1.5 -translate-x-1/2 rounded-full bg-ink ring-2 ring-white" style={{ left: at(v) }} />
      {r.low !== null && <span className="absolute top-10 -translate-x-1/2 text-xs text-soft" style={{ left: at(lo) }}>{r.low}</span>}
      {r.high !== null && <span className="absolute top-10 -translate-x-1/2 text-xs text-soft" style={{ left: at(hi) }}>{r.high}</span>}
    </div>
  );
}
