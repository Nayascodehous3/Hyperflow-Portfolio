import { HowItWorks } from '@/components/HowItWorks'
import { PageHeader } from '@/components/ui'
import type { TuningHandoff } from '../hyperparameter-tuning/HyperparameterTuningPage'
import { BenchmarkDesigner } from './BenchmarkDesigner'
import '../hyperparameter-tuning/tuning.css'
import './testing.css'

export default function AutomatedTestingPage({onOpenTuning}: {onOpenTuning: (handoff: TuningHandoff) => void}) {
  return <div className="model-testing">
    <PageHeader title="Model Testing" description="Create and manage Jest benchmarks for validation scores."/>
    <HowItWorks><p>Choose metrics and acceptable thresholds for a model and dataset. HyperFlow generates Jest cases and applies the suite across dataset splits when the selected validation metrics are available. During tuning, Jest checks recorded validation scores against the thresholds while test scores stay separate. You can revise a suite and retest saved validation scores from the run details without retraining.</p></HowItWorks>
    <BenchmarkDesigner onOpenTuning={onOpenTuning}/>
  </div>
}
