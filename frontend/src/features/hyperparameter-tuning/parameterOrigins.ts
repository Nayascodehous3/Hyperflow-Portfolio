import type { Changes, Model, Params, Run } from "./types";

export function explicitParameterKeys(model?: Model) {
  if (model?.mode === "contract" && model.params) return new Set(Object.keys(model.params));
  const recipe = model?.recipe;
  if (model?.mode !== "automatic" || !recipe?.steps?.length) return undefined;
  if (!recipe.pipeline) return new Set(Object.keys(recipe.steps[0].params));
  // make_pipeline uses lowercase class names and numbers every repeated step.
  const names = recipe.steps.map(step => step.class.split(".").at(-1)!.toLowerCase());
  const counts = new Map<string, number>();
  for (const name of names) counts.set(name, (counts.get(name) ?? 0) + 1);
  const seen = new Map<string, number>();
  return new Set(recipe.steps.flatMap((step, index) => {
    const name = names[index];
    const ordinal = (seen.get(name) ?? 0) + 1;
    seen.set(name, ordinal);
    const prefix = (counts.get(name) ?? 0) > 1 ? `${name}-${ordinal}` : name;
    return Object.keys(step.params).map(key => `${prefix}__${key}`);
  }));
}

export function parameterOrigins(params: Params, model?: Model, run?: Run, changes?: Record<string, Changes> | null) {
  const response = run?.ai_response;
  const applied = response?.applied_params ?? {};
  const recommended = response?.resolved_params ?? {};
  const explicit = explicitParameterKeys(model);
  const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
  const aiApplied: Record<string, Changes> = {};
  const otherChanges: Record<string, Changes> = {};
  const inherited: Params = {};
  const declared: Params = {};
  const additional: Params = {};
  for (const [key, value] of Object.entries(params)) {
    const change = changes?.[key];
    if (run?.source === "AI_RERUN" && Object.hasOwn(applied, key) && Object.hasOwn(recommended, key) &&
        same(applied[key], recommended[key]) && same(applied[key], value) &&
        (changes == null || change)) {
      aiApplied[key] = change ?? {before: undefined, after: value};
    } else if (change) {
      otherChanges[key] = change;
    } else if (changes != null && run?.parent_run_id && Object.hasOwn(run.model_overrides ?? {}, key)) {
      inherited[key] = value;
    } else if (explicit?.has(key)) {
      declared[key] = value;
    } else {
      additional[key] = value;
    }
  }
  const unapplied = response?.applied_params ? Object.fromEntries(Object.entries(recommended)
    .filter(([key, value]) => !Object.hasOwn(applied, key) || !same(applied[key], value))) : {};
  return { aiApplied, otherChanges, inherited, declared, additional, unapplied, knownSource: explicit !== undefined };
}
