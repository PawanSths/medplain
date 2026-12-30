import * as Switch from "@radix-ui/react-switch";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { z } from "zod";
import { Button, Card, Choice, ConfirmButton, ErrorNote, Field, Loading, Note, PageTitle } from "../components/ui";
import { del, get, post, put } from "../lib/api";
import { usePrefs, useSetPrefs, useStatus, useT } from "../lib/app";
import { aiKeys, type Prefs } from "../lib/schemas";
import { LANGUAGE, LEVEL } from "../lib/wording";

export function SettingsLayout() {
  const t = useT();
  const tabs = [["/settings", "General"], ["/settings/language", "Language"], ["/settings/privacy", "Privacy"], ["/settings/ai", "AI model"]] as const;
  return (
    <div className="max-w-3xl">
      <PageTitle>{t("Settings")}</PageTitle>
      <nav aria-label="Settings" className="mb-6 flex overflow-x-auto border-b border-line">{tabs.map(([to, label]) => <NavLink key={to} to={to} end className={({ isActive }) => `min-h-11 shrink-0 border-b-3 px-4 py-2 text-ink no-underline ${isActive ? "border-brand font-bold" : "border-transparent"}`}>{t(label)}</NavLink>)}</nav>
      <Outlet />
    </div>
  );
}

function Toggle({ label, help, checked, onChange }: { label: string; help: string; checked: boolean; onChange: (v: boolean) => void }) {
  const id = useId();
  return (
    <div className="flex items-start justify-between gap-6 border-b border-line py-4 last:border-0">
      <div><label htmlFor={id} className="font-bold">{label}</label><p id={`${id}-h`} className="text-soft">{help}</p></div>
      <Switch.Root id={id} aria-describedby={`${id}-h`} checked={checked} onCheckedChange={onChange} className="mt-1 h-8 w-14 shrink-0 rounded-full border border-[#6f8785] bg-[#c4d0ce] data-[state=checked]:border-brand data-[state=checked]:bg-brand"><Switch.Thumb className="block size-6 translate-x-1 rounded-full bg-white shadow transition-transform data-[state=checked]:translate-x-6.5" /></Switch.Root>
    </div>
  );
}

function useForm() {
  const { data } = usePrefs();
  const save = useSetPrefs();
  return { data, save, set: (p: Partial<Prefs>) => save.mutate(p) };
}

export function GeneralSettings() {
  const { data, save, set } = useForm();
  const { data: st } = useStatus();
  if (!data) return <Loading />;
  return (
    <div className="space-y-6">
      <Choice label="Text size" value={data.text_size} options={{ normal: "Normal", large: "Large" }} onChange={(text_size) => set({ text_size })} />
      <Choice label="How simple should explanations be at first?" value={data.level} options={LEVEL} onChange={(level) => set({ level })} />
      <ErrorNote error={save.error} />
      {st && (
        <Card><h2 className="mb-3">This installation</h2>
          <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-[12rem_minmax(0,1fr)]">
            <dt className="font-bold">Version</dt><dd>{st.version}</dd>
            <dt className="font-bold">Reading photos (OCR)</dt><dd>{st.ocr.engine ? `Ready (${st.ocr.engine})` : "Not installed. See the installation guide."}</dd>
            <dt className="font-bold">Data folder</dt><dd className="break-all">{st.storage.folder}</dd>
            <dt className="font-bold">Stored</dt><dd>{st.storage.reports} report(s), {st.storage.saved} saved item(s)</dd>
          </dl></Card>
      )}
    </div>
  );
}

export function LanguageSettings() {
  const { data, save, set } = useForm();
  if (!data) return <Loading />;
  return (
    <div className="space-y-6">
      <Choice label="Language for explanations" value={data.language} options={LANGUAGE} onChange={(language) => set({ language })} />
      <Choice label="Language for menus and buttons" value={data.ui_language} options={{ en: "English", ne: "नेपाली (Nepali)" }} onChange={(ui_language) => set({ ui_language })} />
      <Note>Medical words always stay visible in English, so you can find them in your documents. The Nepali text has not been checked by medical translators. Menus are partly translated, and long help texts are in English.</Note>
      <ErrorNote error={save.error} />
    </div>
  );
}

export function PrivacySettings() {
  const { data, save, set } = useForm();
  const { data: st } = useStatus();
  const qc = useQueryClient();
  const [days, setDays] = useState<string>();
  if (!data || !st) return <Loading />;
  return (
    <div className="space-y-6">
      <Card>
        <h2>What stays on this computer</h2>
        <p className="mt-1">Reports, results, questions and saved items. {st.encryption.on ? "They are stored encrypted. " : <strong>They are not encrypted. </strong>}{st.encryption.reason}</p>
        <Toggle label="Local-only mode" help="Blocks every online AI service. An AI model running on this computer still works." checked={data.local_only} onChange={(local_only) => set({ local_only })} />
        <Toggle label="Online medical sources" help="Lets you search MedlinePlus and openFDA. Only the words you search for, a page address or a test code are sent." checked={data.online_sources} onChange={(online_sources) => set({ online_sources })} />
        <Toggle label="Remember what I look up" help="Lists your recent searches and the source pages you opened." checked={data.keep_search_history} onChange={(keep_search_history) => set({ keep_search_history })} />
      </Card>
      <Card>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); set({ retention_days: Number(days ?? data.retention_days) }); }}>
          <h2>Automatic deletion</h2>
          <Field label="Delete reports after this many days" help="Use 0 to keep reports until you delete them. Reports that are already older are deleted as soon as you save.">{(id, h) => <input id={id} aria-describedby={h} type="number" min={0} max={3650} required value={days ?? data.retention_days} onChange={(e) => setDays(e.target.value)} className="field max-w-40" />}</Field>
          <Button type="submit" kind="secondary" busy={save.isPending}>Save</Button>
        </form>
      </Card>
      <ErrorNote error={save.error} />
      <Card className="space-y-3"><h2>Delete everything</h2><p>Removes all reports, saved items, search history and the record of AI use. Your settings stay.</p>
        <ConfirmButton label="Delete all my data" title="Delete all your data?" confirmLabel="Delete everything" onConfirm={async () => { await del("/data"); await qc.invalidateQueries(); }}><p>{st.storage.reports} report(s) and {st.storage.saved} saved item(s) will be deleted from this computer. This cannot be undone. Backups made by other programs are not changed.</p></ConfirmButton></Card>
    </div>
  );
}

const PROVIDERS = { none: "No AI model", compatible: "Model on this computer or another server", anthropic: "Anthropic Claude", openai: "OpenAI", gemini: "Google Gemini" };

export function AiSettings() {
  const { data, save } = useForm();
  const { data: st } = useStatus();
  const qc = useQueryClient();
  const keys = useQuery({ queryKey: ["ai-keys"], queryFn: () => get(aiKeys, "/ai/keys") });
  const [edit, setEdit] = useState<Partial<Pick<Prefs, "ai_provider" | "ai_model" | "ai_base_url">>>({});
  const [key, setKey] = useState("");
  const refresh = () => Promise.all([qc.invalidateQueries({ queryKey: ["ai-keys"] }), qc.invalidateQueries({ queryKey: ["status"] })]);
  const store = useMutation({ mutationFn: (v: { provider: string; key: string }) => put("/ai/keys", v), onSuccess: () => { setKey(""); return refresh(); } });
  const test = useMutation({ mutationFn: () => post(z.object({ sample: z.string(), model: z.string() }), "/ai/test") });
  if (!data || !keys.data || !st) return <Loading />;
  const v = { ai_provider: data.ai_provider, ai_model: data.ai_model, ai_base_url: data.ai_base_url, ...edit };
  const p = v.ai_provider;
  const info = p === "none" ? null : keys.data[p];
  const submit = () => save.mutate(p === "compatible" ? v : { ...v, ai_base_url: "" }, { onSuccess: () => { setEdit({}); test.reset(); } });
  return (
    <div className="space-y-6">
      <p>An AI model is optional. It can rewrite text fully and answer more kinds of questions. Everything else in MedPlain works without one.</p>
      <Choice label="AI provider" value={p} options={PROVIDERS} onChange={(ai_provider) => { setEdit({ ai_provider, ai_model: ai_provider === data.ai_provider ? data.ai_model : "" }); setKey(""); }} />
      {p !== "none" && (
        <Card className="space-y-4">
          {p === "compatible" ? <Field label="Server address" help="For example http://localhost:11434/v1 for Ollama. Addresses outside this computer must use https.">{(id, h) => <input id={id} aria-describedby={h} type="url" value={v.ai_base_url} onChange={(e) => setEdit({ ...edit, ai_base_url: e.target.value })} className="field" />}</Field>
            : <Note>Text you agree to send goes to this company, and you may be charged by them. They may keep it for a time under their own rules. MedPlain always shows you the text first.</Note>}
          {p === "gemini" && <Note>Without billing turned on for your Google key, Google may use what you send to improve its products, and people may read it. Google asks you not to send personal information that way. Its terms also do not allow using Gemini to provide medical advice.</Note>}
          <Field label="Model name" help={p === "anthropic" ? "Leave empty to use claude-opus-5-6." : p === "gemini" ? "Leave empty to use gemini-helium." : "Use the exact name from your provider."}>{(id, h) => <input id={id} aria-describedby={h} value={v.ai_model} onChange={(e) => setEdit({ ...edit, ai_model: e.target.value })} className="field" autoComplete="off" />}</Field>
          {info?.source === "environment" ? <p>The API key is set in the .env file.</p> : (
            <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); store.mutate({ provider: p, key }); }}>
              <Field label={p === "compatible" ? "API key (only if your server needs one)" : "API key"} help={keys.data.store_available ? "Kept in your operating system's credential store. It is never shown again." : "This computer has no secure key store. Add the key to the .env file instead."}>{(id, h) => <input id={id} aria-describedby={h} type="password" autoComplete="off" disabled={!keys.data.store_available} value={key} onChange={(e) => setKey(e.target.value)} placeholder={info?.set ? "A key is saved" : ""} className="field" />}</Field>
              <div className="flex gap-2"><Button type="submit" kind="secondary" disabled={!key} busy={store.isPending}>Save key</Button>{info?.set && <Button kind="danger" onClick={() => store.mutate({ provider: p, key: "" })}>Remove key</Button>}</div>
              <ErrorNote error={store.error} />
            </form>
          )}
        </Card>
      )}
      <Button busy={save.isPending} disabled={!Object.keys(edit).length} onClick={submit}>Save AI settings</Button>
      <ErrorNote error={save.error} />
      {data.ai_provider !== "none" && !Object.keys(edit).length && (
        <Card className="space-y-3">
          <h2>{st.ai.ready ? "Ready to use" : st.ai.blocked_by_local_only ? "Blocked by local-only mode" : "Not ready yet"}</h2>
          {st.ai.blocked_by_local_only ? <p>Online AI services stay off while <Link to="/settings/privacy">local-only mode</Link> is on.</p> : st.ai.ready ? <><p>Send one fixed sample sentence to check the connection. It contains nothing about you.</p><Button kind="secondary" busy={test.isPending} onClick={() => test.mutate()}>Test the connection</Button></> : <p>Add the missing model name, address or API key.</p>}
          <ErrorNote error={test.error} />
          {test.data && <Note role="status">It works. {test.data.model} answered: “{test.data.sample}”</Note>}
        </Card>
      )}
    </div>
  );
}
