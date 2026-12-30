import { useQuery } from "@tanstack/react-query";
import { ArrowRight, FileText, Search } from "lucide-react";
import { Link } from "react-router-dom";
import { z } from "zod";
import { ErrorNote } from "../components/ui";
import { get } from "../lib/api";
import { useT } from "../lib/app";
import { reportBrief, savedBrief } from "../lib/schemas";
import { CanAndCannot } from "./About";
import { ReportRow } from "./Reports";

export function Dashboard() {
  const t = useT();
  const reports = useQuery({ queryKey: ["reports"], queryFn: () => get(z.array(reportBrief), "/reports") });
  const saved = useQuery({ queryKey: ["saved"], queryFn: () => get(z.array(savedBrief), "/saved") });
  const entries = [
    { to: "/reports/new", icon: FileText, title: "Explain my medical report", text: "Choose a PDF or photo of a laboratory report. You check what was read, then get a plain explanation.", look: "bg-brand text-white hover:bg-brand-dark hover:text-white border-brand" },
    { to: "/topics", icon: Search, title: "Understand medical information", text: "Look up a health topic or medicine, or paste text that is hard to follow.", look: "bg-white text-ink hover:bg-tint hover:text-ink border-[#8fa5a4]" },
  ];
  return (
    <div className="space-y-10">
      <header className="max-w-3xl">
        <h1 tabIndex={-1} className="text-4xl">{t("Understand your health information, without medical jargon.")}</h1>
      </header>
      <div className="grid gap-4 md:grid-cols-2">
        {entries.map(({ to, icon: Icon, title, text, look }) => (
          <Link key={to} to={to} className={`group flex flex-col rounded-lg border p-6 no-underline ${look}`}>
            <Icon className="mb-4 size-8" aria-hidden />
            <span className="flex items-center gap-2 text-2xl leading-tight font-bold">{t(title)}<ArrowRight className="size-5 transition-transform group-hover:translate-x-1" aria-hidden /></span>
            <span className="mt-2">{text}</span>
          </Link>
        ))}
      </div>
      <p className="flex flex-wrap gap-x-7 gap-y-2">
        <Link to="/dictionary">Look up a medical word</Link><Link to="/simplify">Simplify a piece of text</Link><Link to="/readability">Check how hard a text is to read</Link><Link to="/settings/privacy">Privacy settings</Link>
      </p>
      <ErrorNote error={reports.error ?? saved.error} />
      {(!!reports.data?.length || !!saved.data?.length) && (
        <div className="grid gap-8 lg:grid-cols-2">
          {!!reports.data?.length && <section><h2 className="mb-2">{t("Recent reports")}</h2><ul className="divide-y divide-line border-y border-line">{reports.data.slice(0, 4).map((r) => <ReportRow key={r.id} r={r} />)}</ul><p className="mt-3"><Link to="/reports">All reports</Link></p></section>}
          {!!saved.data?.length && <section><h2 className="mb-2">Saved explanations</h2><ul className="divide-y divide-line border-y border-line">{saved.data.slice(0, 4).map((s) => <li key={s.id} className="py-3"><Link to={`/saved/${s.id}`}>{s.title}</Link></li>)}</ul><p className="mt-3"><Link to="/saved">All saved items</Link></p></section>}
        </div>
      )}
      <CanAndCannot />
    </div>
  );
}
