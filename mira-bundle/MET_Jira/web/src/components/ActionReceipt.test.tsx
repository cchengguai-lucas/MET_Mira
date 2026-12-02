import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { ActionReceipt, receiptTone, type ActionReceiptData } from './ActionReceipt'

const fingerprint = 'a'.repeat(64)

function receipt(overrides: Partial<ActionReceiptData> = {}): ActionReceiptData {
  return {
    simulated_at: '2026-12-02T08:00:00Z',
    fingerprint_version: 'mira-world-v1',
    world_fingerprint: fingerprint,
    status: 'ready',
    can_confirm: true,
    field_diffs: [{ field: 'status_id', label: '状态', old: '研发中', new: '开发完成' }],
    gate_verdict: { allowed: true, code: 'OK', reason: '可以确认', missing_items: [] },
    planned_notifications: [{ recipient: '张工', channel: 'in_app', summary: '状态变更提醒' }],
    schedule_impact: {
      work_mode: 'delivery',
      status: 'comparable',
      target_before: '2026-12-10',
      target_after: '2026-12-12',
      slip_days: 2,
      impacted_count: 3,
    },
    ...overrides,
  }
}

describe('receiptTone', () => {
  it('marks blocked receipts red', () => {
    expect(receiptTone(receipt({ status: 'blocked', can_confirm: false }))).toBe('blocked')
  })

  it('marks allowed receipts with schedule impact yellow', () => {
    expect(receiptTone(receipt())).toBe('warning')
  })

  it('marks clean allowed receipts green', () => {
    expect(
      receiptTone(
        receipt({
          schedule_impact: { work_mode: 'delivery', status: 'unavailable' },
        }),
      ),
    ).toBe('ready')
  })
})

describe('ActionReceipt', () => {
  it('shows diffs, gate details, notifications and a short fingerprint', () => {
    render(<ActionReceipt receipt={receipt()} />)
    expect(screen.getByText('研发中')).toBeInTheDocument()
    expect(screen.getByText('开发完成')).toBeInTheDocument()
    expect(screen.getByText('张工')).toBeInTheDocument()
    expect(screen.getByText('+2 天')).toBeInTheDocument()
    expect(screen.getByTestId('receipt-fingerprint')).toHaveTextContent('aaaaaaaa')
  })

  it('makes a blocked gate unmissable and names missing fields', () => {
    render(
      <ActionReceipt
        receipt={receipt({
          status: 'blocked',
          can_confirm: false,
          field_diffs: [],
          gate_verdict: {
            allowed: false,
            code: 'SCHEME_ELECTRICAL_UNSIGNED',
            reason: '缺少电气签核',
            missing_items: ['electrical_scheme_ok'],
          },
        })}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent('缺少电气签核')
    expect(screen.getByText('electrical_scheme_ok')).toBeInTheDocument()
    expect(screen.getByTestId('receipt-fingerprint')).toHaveTextContent('aaaaaaaa')
  })
})
