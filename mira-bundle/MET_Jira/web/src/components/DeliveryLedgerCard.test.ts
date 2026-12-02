import { describe, expect, it } from 'vitest'
import {
  ledgerEntriesForTab,
  ledgerVerifyTone,
  type LedgerEntry,
} from './DeliveryLedgerCard'

const entry = (seq: number, event_type: string): LedgerEntry => ({
  seq,
  project_key: 'DELIVER',
  issue_key: seq === 1 ? 'DELIVER-1' : null,
  event_type,
  actor_name: '合成演示',
  payload_json: {},
  created_at: '2026-12-02T08:00:00Z',
  prev_hash: '0'.repeat(64),
  entry_hash: `${seq}`.padStart(64, '0'),
})

describe('ledgerEntriesForTab', () => {
  it('separates product events from Meta-DELIVER handoffs', () => {
    const rows = [entry(1, 'agent_confirmed'), entry(2, 'meta_agent_handoff'), entry(3, 'gate_denied')]
    expect(ledgerEntriesForTab(rows, 'product').map((row) => row.seq)).toEqual([1, 3])
    expect(ledgerEntriesForTab(rows, 'meta').map((row) => row.seq)).toEqual([2])
  })
})

describe('ledgerVerifyTone', () => {
  it('is green only for a valid chain', () => {
    expect(ledgerVerifyTone({ valid: true, total: 3, head_seq: 3, head_hash: 'a'.repeat(64) })).toBe(
      'valid',
    )
    expect(
      ledgerVerifyTone({
        valid: false,
        total: 3,
        head_seq: 3,
        head_hash: 'a'.repeat(64),
        broken_seq: 2,
        broken_reason: 'PREV_HASH_MISMATCH',
      }),
    ).toBe('broken')
  })
})
