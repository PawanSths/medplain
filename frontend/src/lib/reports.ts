import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, patch, post } from "./api";
import * as s from "./schemas";

export const useReport = (id: string) =>
  useQuery({ queryKey: ["report", id], queryFn: () => get(s.report, `/reports/${id}`), refetchInterval: (q) => (q.state.data?.status === "processing" ? 700 : false) });

export function useDeleteReport() {
  const qc = useQueryClient();
  return async (id: string) => {
    await del(`/reports/${id}`);
    for (const key of ["report", "explanation", "questions"]) qc.removeQueries({ queryKey: [key, id] });
    await qc.invalidateQueries({ queryKey: ["reports"] });
  };
}

export type Edit = Partial<Record<"name" | "value" | "unit" | "range" | "flag", string>> & { status?: "confirmed" | "unreviewed" | "excluded" };

export function useEditResult(reportId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, edit }: { id: string; edit: Edit }) => patch(s.labResult, `/reports/${reportId}/results/${id}`, edit),
    onSuccess: () => {
      qc.removeQueries({ queryKey: ["explanation", reportId] });
      return qc.invalidateQueries({ queryKey: ["report", reportId] });
    },
  });
}

export function useAddResult(reportId: string) {
  const qc = useQueryClient();
  return useMutation({ mutationFn: (r: Edit) => post(s.labResult, `/reports/${reportId}/results`, r), onSuccess: () => qc.invalidateQueries({ queryKey: ["report", reportId] }) });
}
