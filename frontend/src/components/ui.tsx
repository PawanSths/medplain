import * as Dialog from "@radix-ui/react-dialog";
import { AlertCircle, Info, LoaderCircle } from "lucide-react";
import { useId, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Link, type LinkProps } from "react-router-dom";
import type { ApiError } from "../lib/api";
import { useT } from "../lib/app";

const styles = {
  primary: "bg-brand text-white hover:bg-brand-dark border-brand",
  secondary: "bg-white text-brand hover:bg-tint border-[#8fa5a4]",
  quiet: "bg-transparent text-brand hover:bg-tint border-transparent",
  danger: "bg-white text-[#8c2f1f] hover:bg-[#f8ece9] border-[#c99a90]",
};
const shape = "inline-flex min-h-11 items-center justify-center gap-2 rounded-md border px-4 py-2 font-bold no-underline disabled:opacity-55 disabled:cursor-not-allowed";
type Kind = keyof typeof styles;

export function Button({ kind = "primary", busy, children, className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: Kind; busy?: boolean }) {
  return (
    <button type="button" {...rest} disabled={rest.disabled || busy} aria-busy={busy} className={`${shape} ${styles[kind]} ${className}`}>
      {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export const ButtonLink = ({ kind = "primary", className = "", ...rest }: LinkProps & { kind?: Kind }) => (
  <Link {...rest} className={`${shape} ${styles[kind]} ${kind === "primary" ? "hover:text-white" : ""} ${className}`} />
);

export function PageTitle({ children, lead, actions }: { children: ReactNode; lead?: ReactNode; actions?: ReactNode }) {
  const t = useT();
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-[42rem]">
        <h1 tabIndex={-1}>{typeof children === "string" ? t(children) : children}</h1>
        {lead && <p className="mt-2 text-soft">{lead}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

export const Card = ({ children, className = "", ...rest }: { children: ReactNode; className?: string; id?: string }) => (
  <section {...rest} className={`rounded-lg border border-line bg-card p-5 ${className}`}>{children}</section>
);

export function Note({ children, tone = "info", role }: { children: ReactNode; tone?: "info" | "check"; role?: "alert" | "status" }) {
  const Icon = tone === "check" ? AlertCircle : Info;
  return (
    <div role={role} className={`flex gap-3 rounded-md border px-4 py-3 ${tone === "check" ? "border-note-line bg-note text-note-ink" : "border-line bg-tint"}`}>
      <Icon className="mt-1 size-5 shrink-0" aria-hidden />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export const Loading = ({ label = "Loading" }: { label?: string }) => (
  <p role="status" className="flex items-center gap-3 py-8 text-soft"><LoaderCircle className="size-5 animate-spin" aria-hidden />{label}…</p>
);

export const ErrorNote = ({ error }: { error: unknown }) => (error ? <Note tone="check" role="alert">{(error as ApiError).message}</Note> : null);

export const Empty = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="rounded-lg border border-dashed border-[#9fb3b1] px-6 py-10 text-center"><p className="text-lg font-bold">{title}</p>{children && <div className="mt-2 text-soft">{children}</div>}</div>
);

export function Field({ label, help, children }: { label: string; help?: string; children: (id: string, helpId?: string) => ReactNode }) {
  const id = useId();
  const helpId = help ? `${id}-help` : undefined;
  return (
    <div>
      <label htmlFor={id} className="label">{label}</label>
      {children(id, helpId)}
      {help && <p id={helpId} className="mt-1 text-sm text-soft">{help}</p>}
    </div>
  );
}

export function Choice<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: Record<T, string>; onChange: (v: T) => void }) {
  const t = useT();
  const name = useId();
  return (
    <fieldset>
      <legend className="label">{t(label)}</legend>
      <div className="flex flex-wrap gap-2">
        {(Object.entries(options) as [T, string][]).map(([k, text]) => (
          <label key={k} className={`flex min-h-11 cursor-pointer items-center gap-2 rounded-md border px-3 py-1.5 ${k === value ? "border-brand bg-tint font-bold" : "border-[#8fa5a4] bg-white"}`}>
            <input type="radio" name={name} checked={k === value} onChange={() => onChange(k)} className="accent-brand size-4" />
            {t(text)}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function Modal({ open, onOpenChange, title, children }: { open: boolean; onOpenChange: (o: boolean) => void; title: string; children: ReactNode }) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-[#0a2a2e]/50" />
        <Dialog.Content aria-describedby={undefined} className="fixed top-1/2 left-1/2 z-50 max-h-[88dvh] w-[min(40rem,calc(100vw-2rem))] -translate-1/2 overflow-y-auto rounded-lg bg-white p-6 shadow-xl">
          <Dialog.Title className="mb-3">{title}</Dialog.Title>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function ConfirmButton({ label, title, children, onConfirm, confirmLabel }: { label: ReactNode; title: string; children: ReactNode; confirmLabel: string; onConfirm: () => Promise<unknown> }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const t = useT();
  const go = async () => {
    setBusy(true);
    setError(null);
    try {
      await onConfirm();
      setOpen(false);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <Button kind="danger" onClick={() => setOpen(true)}>{label}</Button>
      <Modal open={open} onOpenChange={setOpen} title={title}>
        <div className="space-y-4">{children}<ErrorNote error={error} /></div>
        <div className="mt-5 flex flex-wrap justify-end gap-2">
          <Button kind="secondary" onClick={() => setOpen(false)}>{t("Cancel")}</Button>
          <Button kind="danger" busy={busy} onClick={() => void go()}>{confirmLabel}</Button>
        </div>
      </Modal>
    </>
  );
}
