const { readFileSync } = require('node:fs')

const cases = JSON.parse(readFileSync(process.env.HYPERFLOW_TEST_SUITE, 'utf8'))

test.each(cases)('$name', ({ actual, target, direction }) => {
  expect(Number.isFinite(actual)).toBe(true)
  switch (direction) {
    case 'max':
      expect(actual).toBeGreaterThanOrEqual(target)
      break
    case 'min':
      expect(actual).toBeLessThanOrEqual(target)
      break
    default:
      throw new Error('Unknown benchmark direction')
  }
})
