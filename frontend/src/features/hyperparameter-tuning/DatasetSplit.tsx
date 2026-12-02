import type { DatasetSplit, Model, SplitPercentages } from './types'

const parts = ['train', 'validation', 'test'] as const
const labels = {train: 'Training', validation: 'Validation', test: 'Test'}
export type SplitDraft = Record<keyof SplitPercentages, string>
export const toSplitDraft = (value: SplitPercentages): SplitDraft => ({
  train: String(value.train), validation: String(value.validation), test: String(value.test),
})

export function parseSplit(draft?: SplitDraft): SplitPercentages | undefined {
  if (!draft) return undefined
  const result = {train: Number(draft.train), validation: Number(draft.validation), test: Number(draft.test)}
  if (!Object.values(result).every(value => Number.isFinite(value) && value > 0 && value < 100)) return undefined
  return Math.abs(result.train + result.validation + result.test - 100) <= 1e-8 ? result : undefined
}

function scriptPercentages(model?: Model): SplitPercentages | undefined {
  const options = model?.recipe?.split
  if (!options) return undefined
  const {train_size, test_size} = options
  const fraction = (value: number) => value > 0 && value < 1
  if ((train_size != null && !fraction(train_size)) || (test_size != null && !fraction(test_size))) return undefined
  const test = test_size ?? (train_size == null ? .25 : 1 - train_size)
  const pool = train_size ?? 1 - test
  if (Math.abs(pool + test - 1) > 1e-8) return undefined
  return {train: pool * 75, validation: pool * 25, test: test * 100}
}

const percent = (value: number) => new Intl.NumberFormat(undefined, {maximumFractionDigits: 2}).format(value) + '%'

export function SplitSummary({split, estimated, saved = false}: {
  split?: DatasetSplit | null; estimated?: SplitPercentages; saved?: boolean
}) {
  if (split?.source === 'contract') return <p className="model-muted">The custom model contract controls splitting. HyperFlow cannot safely set or verify its percentages.</p>
  const {counts, total} = split ?? {}
  const actual = counts && total ? {
    train: counts.train / total * 100, validation: counts.validation / total * 100, test: counts.test / total * 100,
  } : undefined
  const display = actual ?? split?.percentages ?? estimated
  if (!display) return saved
    ? <p className="model-muted">Split percentages were not recorded for this run.</p> : null
  const unused = counts && total ? total - counts.train - counts.validation - counts.test : 0
  return <div className="dataset-split-summary">
    {parts.map(part => <span key={part}><strong>{labels[part]}</strong> {percent(display[part])}</span>)}
    {!!unused && total && <span><strong>Unused</strong> {percent(unused / total * 100)}</span>}
  </div>
}

export function DatasetSplitEditor({model, draft, onChange}: {
  model: Model
  draft?: SplitDraft
  onChange: (value?: SplitDraft) => void
}) {
  if (model.mode === 'contract') return <section className="dataset-split"><h3>Dataset Split</h3><SplitSummary split={{source: 'contract'}}/></section>
  const parsed = parseSplit(draft)
  const defaults = scriptPercentages(model)
  return <section className="dataset-split" aria-label="Dataset Split">
    <h3>Dataset Split</h3>
    <label><input type="checkbox" checked={!!draft} onChange={event => onChange(event.target.checked
      ? toSplitDraft(defaults ? {train: Number(defaults.train.toFixed(6)), validation: Number(defaults.validation.toFixed(6)),
        test: Number((100 - Number(defaults.train.toFixed(6)) - Number(defaults.validation.toFixed(6))).toFixed(6))}
        : {train: 60, validation: 20, test: 20}) : undefined)}/> Use custom percentages</label>
    <p className="model-muted">{draft
      ? 'Overrides the script’s split sizes for this experiment. Percentages refer to the entire dataset.'
      : 'Uses the script’s test split and reserves 25% of the remaining pool for validation.'}</p>
    {draft && <div className="dataset-split-fields">
      {parts.map(part => <label key={part}>{labels[part]} (%)<input type="number" min="0" max="100" step="any"
        value={draft[part]} onChange={event => onChange({...draft, [part]: event.target.value})}/></label>)}
    </div>}
    {draft && !parsed && <p className="model-muted">Enter three positive percentages that add up to 100%.</p>}
    {!draft && <SplitSummary estimated={defaults}/>}
  </section>
}
