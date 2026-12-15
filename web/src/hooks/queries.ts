import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { getDatasets, getResults } from "../services/evaluationService";
import { listHistory } from "../services/historyService";
import { getVersion } from "../services/modelService";
import { getPolicy } from "../services/policyService";
import type { HistoryQuery, Variant } from "../types/api";

export const qk = {
  version: ["version"] as const,
  policy: ["policy"] as const,
  results: ["results"] as const,
  datasets: ["datasets"] as const,
  history: (q: HistoryQuery) => ["history", q] as const,
};

export const useVersion = () => useQuery({ queryKey: qk.version, queryFn: getVersion, retry: 2 });

/**
 * The detectors the API serves, loaded first if /version has not answered yet (e.g. a cold
 * start). A check must never guess a detector: guessing M4 on an M1-only model fails with 409.
 */
export function useServedVariants(): () => Promise<Variant[]> {
  const qc = useQueryClient();
  return () => qc.ensureQueryData({ queryKey: qk.version, queryFn: getVersion }).then((v) => v.variants);
}
export const usePolicy = () => useQuery({ queryKey: qk.policy, queryFn: getPolicy });
export const useResults = () => useQuery({ queryKey: qk.results, queryFn: getResults });
export const useDatasets = () => useQuery({ queryKey: qk.datasets, queryFn: getDatasets });
export const useHistory = (q: HistoryQuery, enabled = true) =>
  useQuery({
    queryKey: qk.history(q),
    queryFn: () => listHistory(q),
    enabled,
    placeholderData: keepPreviousData,
  });
