import { useQuery } from "@tanstack/react-query";
import { ApiError, getPolicy } from "../api/client";
import type { PolicyRule } from "../api/types";
import { ACTION_META, EVIDENCE_LABEL, categoryLabel } from "../lib/risk";

const STATUS_NOTE: Record<string, string> = {
  mock: "Placeholder rules for the demo — not the thesis policy.",
  interim: "Interim rules generated for the interim model — not the frozen thesis policy.",
  draft: "Draft of the thesis policy — thresholds may still change.",
  frozen: "Frozen thesis policy: these exact rules were evaluated.",
};

function when(r: PolicyRule): string {
  const parts = [`score ≥ ${r.when.score_at_least.toFixed(2)}`];
  if (r.when.score_below !== null) parts.push(`and < ${r.when.score_below.toFixed(2)}`);
  if (r.when.evidence.length < 3) parts.push(`found in ${r.when.evidence.map((e) => EVIDENCE_LABEL[e]).join(" or ")}`);
  if (r.when.disagreement_at_least !== null) parts.push(`image and caption differ by ≥ ${r.when.disagreement_at_least.toFixed(2)}`);
  return parts.join(", ");
}

// Read-only view of the policy the API applies right now (plan screen "Policy", D-062):
// rules that others can read and question. Nothing here is a copy — it is fetched from /policy.
export function PolicyView() {
  const q = useQuery({ queryKey: ["policy"], queryFn: getPolicy, retry: 1, staleTime: Infinity });
  if (q.isPending) return <p>Loading the policy…</p>;
  if (q.isError)
    return <p role="alert">⚠ {q.error instanceof ApiError ? q.error.message : "The policy could not be loaded."}</p>;
  const p = q.data;
  return (
    <section aria-labelledby="policy-title">
      <h2 id="policy-title" className="text-2xl font-bold">The written policy</h2>
      <p className="mt-1 text-sm">
        Version <code>{p.version}</code> · status <b>{p.status}</b>. {STATUS_NOTE[p.status]}
      </p>
      <p className="mt-2 text-sm text-stone-600 dark:text-stone-300">
        Each rule checks one category. When several rules fire, the most severe action wins. With the policy
        switched off, the app warns whenever a score reaches {p.baseline.warn_at_least.toFixed(2)}.
      </p>
      <div className="mt-4 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Rules of policy {p.version}</caption>
          <thead>
            <tr className="border-b border-stone-300 dark:border-stone-600">
              <th scope="col" className="py-2 pr-3">Rule</th>
              <th scope="col" className="py-2 pr-3">Category</th>
              <th scope="col" className="py-2 pr-3">When</th>
              <th scope="col" className="py-2 pr-3">Action</th>
              <th scope="col" className="py-2">Reason shown · source</th>
            </tr>
          </thead>
          <tbody>
            {p.rules.map((r) => {
              const m = ACTION_META[r.action];
              return (
                <tr key={r.id} className="border-b border-stone-200 align-top dark:border-stone-700">
                  <td className="py-2 pr-3"><code>{r.id}</code></td>
                  <td className="py-2 pr-3">{categoryLabel(r.category)} <span className="text-xs">({r.risk} risk)</span></td>
                  <td className="py-2 pr-3">{when(r)}</td>
                  <td className="py-2 pr-3 whitespace-nowrap">{m.icon} {m.label}</td>
                  <td className="py-2">{r.reason}<br /><span className="text-xs text-stone-600 dark:text-stone-300">{r.source}</span></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
