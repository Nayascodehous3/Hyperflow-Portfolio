import type { ReactNode } from 'react'

type Tone = 'neutral' | 'blue' | 'positive' | 'negative' | 'warning'

export function DisplayChip({children, tone = 'neutral', title}: {children: ReactNode; tone?: Tone; title?: string}) {
  return <span className="model-chip" data-tone={tone} title={title}>{children}</span>
}

export function BenchmarkChip({status = 'Not Tested', count}: {status?: string; count?: string}) {
  const tone = status === 'Pass' ? 'positive' : status === 'Fail' || status === 'Test Error' ? 'negative'
    : status === 'Outdated' ? 'warning' : 'neutral'
  return <DisplayChip tone={tone}>{status}{count && <span className="model-chip-count">{count}</span>}</DisplayChip>
}
