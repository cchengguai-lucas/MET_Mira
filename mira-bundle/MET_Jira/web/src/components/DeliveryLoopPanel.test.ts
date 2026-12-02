import { describe, expect, it } from 'vitest'
import { advanceBody } from './DeliveryLoopPanel'
import type { DeliveryLoopAction } from '../types'

const action = (name: string): DeliveryLoopAction => ({
  action: name,
  label: name,
  allowed: true,
  reason: null,
  href: null,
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
