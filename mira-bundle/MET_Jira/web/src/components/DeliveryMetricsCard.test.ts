import { describe, expect, it } from 'vitest'
import { formatRate, formatHours } from './DeliveryMetricsCard'

describe('delivery metric formatting', () => {
  it('shows a percentage from rate or numerator/denominator', () => {
    expect(formatRate({ numerator: 3, denominator: 4, rate: 0.75 })).toBe('75%')
    expect(formatRate({ numerator: 0, denominator: 0 })).toBe('—')
  })

  it('shows hours with one decimal, or a dash when empty', () => {
    expect(formatHours({ hours: 3.456, denominator: 2 })).toBe('3.5 h')
    expect(formatHours({ hours: null, denominator: 0 })).toBe('—')
  })
})
