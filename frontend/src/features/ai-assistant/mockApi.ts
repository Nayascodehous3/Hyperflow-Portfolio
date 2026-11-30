import type { AiAssistantApi } from './api'

const simulateResponse = () => new Promise<void>(resolve => setTimeout(resolve, 250))

export const mockAiAssistantApi: AiAssistantApi = {
  async suggestCode() {
    await simulateResponse()
    return {
      suggested_code: 'def mean(values):\n    if not values:\n        return None\n    return sum(values) / len(values)',
      explanation: 'This sample checks for an empty list before computing its mean.',
      improvements: [
        'Handle empty input before dividing by the number of values.',
        'Add a test for the empty-list case.',
      ],
    }
  },
  async explainError() {
    await simulateResponse()
    return {
      root_cause: 'ZeroDivisionError occurs when the sample function divides by the length of an empty list.',
      plain_english_explanation: 'An empty list has zero items, so there is no mean to calculate.',
      suggested_fix_code: 'if not values:\n    return None\nreturn sum(values) / len(values)',
    }
  },
}
