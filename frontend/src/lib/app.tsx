import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { get, patch } from "./api";
import { NE } from "./ne";
import * as s from "./schemas";

export const usePrefs = () => useQuery({ queryKey: ["prefs"], queryFn: () => get(s.prefs, "/settings"), staleTime: Infinity });
export const useStatus = () => useQuery({ queryKey: ["status"], queryFn: () => get(s.status, "/status") });

export function useSetPrefs() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (p: Partial<s.Prefs>) => patch(s.prefs, "/settings", p),
    onSuccess: (p) => {
      qc.setQueryData(["prefs"], p);
      void qc.invalidateQueries({ queryKey: ["status"] });
      void qc.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

/** Interface text. English is the key; anything not yet translated stays in English. */
export function useT(): (en: string) => string {
  const { data } = usePrefs();
  return data?.ui_language === "ne" ? (en) => NE[en] ?? en : (en) => en;
}
