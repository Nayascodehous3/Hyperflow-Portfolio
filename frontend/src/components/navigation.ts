import { Activity, FlaskConical, LayoutGrid, SlidersHorizontal, Sparkles, UsersRound } from 'lucide-react'

export const overview = { path: '/', label: 'Overview', icon: LayoutGrid }

export const features = {
  assistant: {
    path: '/ai-assistant',
    label: 'AI Assistant',
    icon: Sparkles,
    description: 'Get help understanding code and development errors.',
  },
  tuning: {
    path: '/hyperparameter-tuning',
    label: 'Hyperparameter Tuning',
    icon: SlidersHorizontal,
    description: 'Explore model configurations and plan experiments.',
  },
  testing: {
    path: '/automated-testing',
    label: 'Automated Testing',
    icon: FlaskConical,
    description: 'Organize checks for your development workflow.',
  },
  debugging: {
    path: '/collaborative-debugging',
    label: 'Collaborative Debugging',
    icon: UsersRound,
    description: 'Share issues and investigate errors with teammates.',
  },
  performance: {
    path: '/performance-monitoring',
    label: 'Performance Monitoring',
    icon: Activity,
    description: 'Review measured model performance and experiment history.',
  },
}
