import { describe, expect, it } from 'vitest'
import { formatRemainingTime } from '../lib/slotCountdown'

describe('formatRemainingTime', () => {
  it('returns a neutral placeholder before the clock is initialized', () => {
    const futureExpiry = new Date(Date.now() + 15 * 60 * 1000).toISOString()
    expect(formatRemainingTime(futureExpiry, null)).toBe('--')
  })

  it('formats a live countdown', () => {
    const now = 1_700_000_000_000
    const expiresAt = new Date(now + 125_000).toISOString()
    expect(formatRemainingTime(expiresAt, now)).toBe('2m 05s')
  })

  it('marks an elapsed countdown closed', () => {
    const now = 1_700_000_000_000
    const pastExpiry = new Date(now - 5_000).toISOString()
    expect(formatRemainingTime(pastExpiry, now)).toBe('Closed')
  })

  it('reports invalid expiry values instead of displaying a closed slot', () => {
    expect(formatRemainingTime('not-a-date', Date.now())).toBe('Unavailable')
  })
})
