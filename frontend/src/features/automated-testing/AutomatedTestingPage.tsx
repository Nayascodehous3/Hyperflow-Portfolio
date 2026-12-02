import { PageHeader } from '@/components/ui'
import type { TuningHandoff } from '../hyperparameter-tuning/HyperparameterTuningPage'
import { BenchmarkDesigner } from './BenchmarkDesigner'
import '../hyperparameter-tuning/tuning.css'
import './testing.css'

export default function AutomatedTestingPage({onOpenTuning}: {onOpenTuning: (handoff: TuningHandoff) => void}) {
  return <div className="model-testing">
    <PageHeader title="Model Testing" description="Create and manage Jest benchmarks for validation scores."/>
    <BenchmarkDesigner onOpenTuning={onOpenTuning}/>
  </div>
}
