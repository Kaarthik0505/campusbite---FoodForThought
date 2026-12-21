import test from 'node:test'
import assert from 'node:assert/strict'
import { formatRemainingTime } from '../lib/slotCountdown.ts'

test('returns neutral placeholder when now is null to prevent epoch flash', () => {
  const futureExpiry = new Date(Date.now() + 15 * 60 * 1000).toISOString()
  assert.equal(formatRemainingTime(futureExpiry, null), '--')
})

test('formats remaining countdown when now is initialized', () => {
  const now = 1_700_000_000_000
  const expiresAt = new Date(now + 125_000).toISOString()
  assert.equal(formatRemainingTime(expiresAt, now), '2m 05s')
})

test('returns Closed for already-expired slots', () => {
  const now = 1_700_000_000_000
  const pastExpiry = new Date(now - 5_000).toISOString()
  assert.equal(formatRemainingTime(pastExpiry, now), 'Closed')
})
