import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { features } from './components/navigation'
import { OverviewPage } from './features/overview/OverviewPage'
import { AiAssistantPage } from './features/ai-assistant/AiAssistantPage'
import { HyperparameterTuningPage } from './features/hyperparameter-tuning/HyperparameterTuningPage'
import { AutomatedTestingPage } from './features/automated-testing/AutomatedTestingPage'
import { CollaborativeDebuggingPage } from './features/collaborative-debugging/CollaborativeDebuggingPage'
import { PerformanceMonitoringPage } from './features/performance-monitoring/PerformanceMonitoringPage'

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<OverviewPage />} />
        <Route path={features.assistant.path} element={<AiAssistantPage />} />
        <Route path={features.tuning.path} element={<HyperparameterTuningPage />} />
        <Route path={features.testing.path} element={<AutomatedTestingPage />} />
        <Route path={features.debugging.path} element={<CollaborativeDebuggingPage />} />
        <Route path={features.performance.path} element={<PerformanceMonitoringPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
