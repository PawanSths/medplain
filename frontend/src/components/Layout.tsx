import { BookOpen, FileText, Gauge, House, Library, Menu, Search, Settings, ShieldCheck, Star, TextQuote, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Navigate, NavLink, Outlet, useLocation } from "react-router-dom";
import { usePrefs, useStatus, useT } from "../lib/app";
import { ErrorNote, Loading } from "./ui";

const NAV = [
  { to: "/", label: "Home", icon: House, end: true }, { to: "/reports", label: "My reports", icon: FileText }, { to: "/topics", label: "Health topics", icon: Search },
  { to: "/dictionary", label: "Dictionary", icon: BookOpen }, { to: "/simplify", label: "Simplify text", icon: TextQuote }, { to: "/readability", label: "Readability", icon: Gauge },
  { to: "/saved", label: "Saved", icon: Star }, { to: "/library", label: "Sources", icon: Library }, { to: "/settings", label: "Settings", icon: Settings }, { to: "/about", label: "About and safety", icon: ShieldCheck },
];

function PrivacyLine() {
  const { data } = useStatus();
  const { data: p } = usePrefs();
  if (!data || !p) return null;
  return (
    <p className="text-sm text-[#c5dedb]">
      {p.local_only ? "Local-only mode is on. Reports stay on this computer." : "Local-only mode is off. MedPlain asks you before sending anything to an online AI service."}
      {!data.encryption.on && <strong className="mt-2 block text-white">Stored files are not encrypted on this computer.</strong>}
    </p>
  );
}

export function Layout() {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const { data: prefs, error, isLoading } = usePrefs();
  const { data: status } = useStatus();
  const t = useT();
  const first = useRef(true);

  useEffect(() => {
    setOpen(false);
    if (first.current) {
      first.current = false;
      return;
    }
    window.scrollTo(0, 0);
    document.querySelector<HTMLElement>("main h1")?.focus({ preventScroll: true });
  }, [pathname]);
  useEffect(() => {
    if (!prefs) return;
    document.documentElement.dataset.size = prefs.text_size;
    document.documentElement.lang = prefs.ui_language;
  }, [prefs]);

  if (isLoading) return <div className="p-8"><Loading label="Starting MedPlain" /></div>;
  if (error) return <div className="mx-auto max-w-xl p-8"><ErrorNote error={error} /></div>;
  if (prefs && !prefs.onboarded) return <Navigate to="/welcome" replace />;

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[16.5rem_minmax(0,1fr)]">
      <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:bg-white focus:p-3">Skip to content</a>
      <aside className="bg-brand-dark text-white lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col lg:overflow-y-auto">
        <div className="flex items-center justify-between px-5 py-3 lg:py-6">
          <NavLink to="/" className="flex items-center gap-2.5 text-xl font-bold text-white no-underline hover:text-white"><img src="/icon.svg" alt="" className="size-8 rounded border border-white/30" />MedPlain</NavLink>
          <button type="button" className="flex min-h-11 items-center gap-2 px-2 lg:hidden" aria-expanded={open} aria-controls="nav" onClick={() => setOpen(!open)}>{open ? <X aria-hidden /> : <Menu aria-hidden />}{t("Menu")}</button>
        </div>
        <nav id="nav" aria-label="Main" className={`${open ? "block" : "hidden"} px-3 pb-4 lg:block lg:flex-1`}>
          <ul className="space-y-0.5">
            {NAV.map(({ to, label, icon: Icon, end }) => (
              <li key={to}>
                <NavLink to={to} end={end} className={({ isActive }) => `flex min-h-11 items-center gap-3 rounded-md px-3 text-white no-underline hover:bg-white/10 hover:text-white ${isActive ? "bg-white/15 font-bold" : ""}`}><Icon className="size-5 shrink-0" aria-hidden />{t(label)}</NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className={`${open ? "block" : "hidden"} border-t border-white/20 px-5 py-4 lg:block`}><PrivacyLine /></div>
      </aside>
      <div className="flex min-w-0 flex-col">
        {status && !status.encryption.on && <p role="note" className="border-b border-note-line bg-note px-4 py-2 text-note-ink sm:px-8 lg:hidden">Stored files are not encrypted on this computer.</p>}
        <main id="content" className="mx-auto w-full max-w-6xl flex-1 px-4 py-7 sm:px-8 sm:py-10"><Outlet /></main>
        <footer className="mx-auto w-full max-w-6xl px-4 pb-6 text-sm text-soft sm:px-8"><p className="border-t border-line pt-4">{t("MedPlain explains information. It does not diagnose or replace a healthcare professional.")} In an emergency, contact your local emergency service.</p></footer>
      </div>
    </div>
  );
}
