import { describe, expect, it } from 'vitest'
import { advanceBody, isSyncOnlyResult } from './DeliveryLoopPanel'
import type { DeliveryLoopAction } from '../types'

const action = (name: string): DeliveryLoopAction => ({
  action: name,
  label: name,
  allowed: true,
  reason: null,
  href: null,
})

const result = (outcome: 'applied' | 'partial' | 'noop', effects: Record<string, unknown>) => ({
  outcome,
  effects,
  preview_intent: null,
})

describe('advanceBody', () => {
  it('previews without a token or expected version', () => {
    expect(advanceBody(action('advance_status'), null, 7)).toEqual({
      action: 'advance_status',
      dry_run: true,
    })
  })

  it('confirms with the receipt token and issued version', () => {
    expect(advanceBody(action('sync_software_and_handoff'), 'token-1', 7)).toEqual({
      action: 'sync_software_and_handoff',
      dry_run: false,
      expected_version: 7,
      receipt_token: 'token-1',
    })
  })
})

describe('isSyncOnlyResult', () => {
  it('detects the partial sync that saves a snapshot without moving status', () => {
    expect(
      isSyncOnlyResult(
        result('partial', { snapshot_saved: true, status_changed: false }),
      ),
    ).toBe(true)
  })

  it('does not treat a partial handoff that moved status as sync only', () => {
    expect(
      isSyncOnlyResult(
        result('partial', { snapshot_saved: true, status_changed: true }),
      ),
    ).toBe(false)
  })

  it('does not treat a fully applied handoff as sync only', () => {
    expect(
      isSyncOnlyResult(result('applied', { snapshot_saved: true, status_changed: true })),
    ).toBe(false)
  })
})
