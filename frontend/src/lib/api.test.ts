import { afterEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";
import { ApiError, get, post, qs, upload } from "./api";
import { REASONS } from "./wording";

afterEach(() => vi.restoreAllMocks());
const reply = (body: string, status = 200) => vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(body, { status, headers: { "content-type": "application/json" } }));

describe("api", () => {
  it("passes on the server's message", async () => {
    reply('{"error":{"code":"too_large","message":"Too big."}}', 413);
    await expect(get(z.unknown(), "/x")).rejects.toMatchObject({ code: "too_large", message: "Too big.", status: 413 });
  });
  it("explains an unreachable server and an unreadable answer", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const e = await get(z.unknown(), "/x").catch((x: unknown) => x);
    expect(e).toBeInstanceOf(ApiError);
    expect((e as ApiError).message).not.toContain("Failed to fetch");
    reply("<html>", 500);
    await expect(get(z.unknown(), "/x")).rejects.toBeInstanceOf(ApiError);
  });
  it("rejects data that does not match the schema", async () => {
    reply('{"value": 5}');
    await expect(get(z.object({ value: z.string() }), "/x")).rejects.toBeInstanceOf(ApiError);
  });
  it("sends the header that protects against other websites", async () => {
    const f = reply("{}");
    await post(z.unknown(), "/x", { a: 1 });
    expect(new Headers(f.mock.calls[0]?.[1]?.headers).get("x-medplain")).toBe("1");
    f.mockResolvedValue(new Response("{}"));
    await upload(z.unknown(), "/reports", new File(["x"], "रिपोर्ट é.pdf"));
    expect(new Headers(f.mock.calls[1]?.[1]?.headers).get("x-file-name")).toBe(encodeURIComponent("रिपोर्ट é.pdf"));
  });
  it("encodes search words", () => expect(qs({ q: "a&b c" })).toMatch(/^q=a%26b(\+|%20)c$/));
  it("has plain wording for every reason", () => expect(Object.values(REASONS).every((r) => r.endsWith("."))).toBe(true));
});
