import type { ReactNode } from 'react'

export function HowItWorks({children}: {children: ReactNode}) {
  return <details className="run-disclosure model-how-it-works">
    <summary>How It Works</summary>
    <div className="model-muted">{children}</div>
  </details>
}
