import type { z } from "zod";

export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number) {
    super(message);
  }
}

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  let r: Response;
  try {
    r = await fetch(`/api${path}`, { ...init, headers: { "x-medplain": "1", ...init.headers } });
  } catch {
    throw new ApiError("offline", "MedPlain is not running. Please start it again, then reload this page.", 0);
  }
  if (!r.ok) {
    const body = (await r.json().catch(() => null)) as { error?: { code: string; message: string } } | null;
    throw new ApiError(body?.error?.code ?? "error", body?.error?.message ?? "Something went wrong. Please try again.", r.status);
  }
  return r;
}

async function parse<T extends z.ZodType>(schema: T, r: Response): Promise<z.infer<T>> {
  const out = schema.safeParse(await r.json());
  if (!out.success) throw new ApiError("bad_answer", "MedPlain received an answer it did not understand.", 500);
  return out.data;
}

const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body), headers: { "content-type": "application/json" } });

export const get = async <T extends z.ZodType>(schema: T, path: string) => parse(schema, await request(path));
export const post = async <T extends z.ZodType>(schema: T, path: string, body: unknown = {}) => parse(schema, await request(path, json("POST", body)));
export const patch = async <T extends z.ZodType>(schema: T, path: string, body: unknown) => parse(schema, await request(path, json("PATCH", body)));
export const put = async (path: string, body: unknown): Promise<void> => void (await request(path, json("PUT", body)));
export const del = async (path: string): Promise<void> => void (await request(path, { method: "DELETE" }));
export const upload = async <T extends z.ZodType>(schema: T, path: string, file: File) =>
  parse(schema, await request(path, { method: "POST", body: file, headers: { "x-file-name": encodeURIComponent(file.name), "content-type": "application/octet-stream" } }));

export async function download(path: string, filename: string): Promise<void> {
  const url = URL.createObjectURL(await (await request(path)).blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export const qs = (o: Record<string, string>) => new URLSearchParams(o).toString();
