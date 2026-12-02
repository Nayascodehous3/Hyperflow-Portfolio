import type { ExperimentRun } from "../../types";

export function trendGroups(experiments: ExperimentRun[]) {
  const groups = new Map<string, {key: string; label: string; runs: ExperimentRun[]; verified: boolean}>();
  for (const run of experiments) {
    const verified = Boolean(run.comparison_scope && !run.comparison_scope.includes('"unverified"'));
    const key = verified
      ? JSON.stringify([run.model_name, run.dataset_id, run.comparison_scope])
      : JSON.stringify([run.id]);
    const model = run.model_name.split(".").at(-1) ?? run.model_name;
    const label = model + " \u00b7 " + (run.dataset_name ?? "Unknown dataset");
    const group = groups.get(key);
    if (group) group.runs.push(run);
    else groups.set(key, {key, label, runs: [run], verified});
  }
  const labels = new Map<string, number>();
  for (const group of groups.values()) labels.set(group.label, (labels.get(group.label) ?? 0) + 1);
  return [...groups.values()].map(group => {
    const suffix = !group.verified ? ` (unverified run ${group.runs[0].id.slice(0, 8)})`
      : (labels.get(group.label) ?? 0) > 1 ? ` (run ${group.runs[0].id.slice(0, 8)} group)` : "";
    return {...group, label: group.label + suffix};
  });
}
