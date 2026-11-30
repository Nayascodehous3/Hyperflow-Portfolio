import { FeaturePlaceholder } from '@/components/FeaturePlaceholder'
import { features } from '@/components/navigation'

export function AutomatedTestingPage() {
  return <FeaturePlaceholder feature={features.testing} detail="Test runs and check results will appear here once the testing workflow is connected." />
}
