import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Star } from "lucide-react";
import { z } from "zod";
import { post } from "../lib/api";
import { Button, ErrorNote } from "./ui";

export function SaveButton({ kind, title, body }: { kind: "text" | "topic" | "term"; title: string; body: Record<string, unknown> }) {
  const qc = useQueryClient();
  const save = useMutation({ mutationFn: () => post(z.object({ id: z.string() }), "/saved", { kind, title, body }), onSuccess: () => qc.invalidateQueries({ queryKey: ["saved"] }) });
  return (
    <>
      <Button kind="secondary" busy={save.isPending} disabled={save.isSuccess} onClick={() => save.mutate()}>{save.isSuccess ? <Check className="size-4" aria-hidden /> : <Star className="size-4" aria-hidden />}{save.isSuccess ? "Saved" : "Save this"}</Button>
      <ErrorNote error={save.error} />
    </>
  );
}
