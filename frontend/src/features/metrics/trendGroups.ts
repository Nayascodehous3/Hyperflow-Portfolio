import type { ExperimentRun } from "../../types";

export function splitLabel(split?: ExperimentRun["dataset_split"]) {
  if (!split) return "Split not recorded";
  if (split.source === "contract") return "Contract-defined split";
  const {percentages, counts, total} = split;
  const values = percentages ?? (counts && total ? {
    train: counts.train * 100 / total, validation: counts.validation * 100 / total, test: counts.test * 100 / total,
  } : undefined);
  return values ? [values.train, values.validation, values.test].map(value =>
    new Intl.NumberFormat(undefined, {maximumFractionDigits: 2}).format(value) + "%").join(" / ") : "Split not recorded";
}

export function trendGroups(experiments: ExperimentRun[]) {
  const groups = new Map<string, {key: string; label: string; runs: ExperimentRun[]; verified: boolean}>();
  for (const run of experiments) {
    const verified = Boolean(run.comparison_scope && !run.comparison_scope.includes('"unverified"'));
    const key = verified
      ? JSON.stringify([run.model_name, run.dataset_id, run.comparison_scope])
      : JSON.stringify([run.id]);
    const model = run.model_name.split(".").at(-1) ?? run.model_name;
    const label = [model, run.dataset_name ?? "Unknown dataset", splitLabel(run.dataset_split)].join(" \u00b7 ");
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
