import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createElement } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import { DeliveryLoopPanel, advanceBody, isSyncOnlyResult } from './DeliveryLoopPanel'
import type { DeliveryLoop, DeliveryLoopAction, DeliveryLoopStage } from '../types'

vi.mock('../context', () => ({
  useApp: () => ({ toast: vi.fn(), currentProject: 'DLV' }),
}))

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

const stage = (
  id: string,
  title: string,
  status: DeliveryLoopStage['status'],
  evidence: string[],
  next_action: DeliveryLoopAction | null = null,
): DeliveryLoopStage => ({
  id, title, status, evidence, next_action,
  applicable: true,
  owner_role: 'software',
  owner_name: '合成软件负责人',
  blockers: [],
  details: {},
})

const loop = (): DeliveryLoop => ({
  issue_key: 'DLV-1',
  project_key: 'DLV',
  issue_version: 1,
  work_mode: 'delivery',
  current_stage: 'scheme',
  overall_status: 'blocked',
  stages: [
    stage('intake', '需求起草与分诊', 'done', ['需求资料已齐备']),
    stage('scheme', '方案会签', 'blocked', ['缺少软件签核', '请核对接口约定'], action('remind_missing_signers')),
    stage('handoff', '软件联调与转测', 'pending', ['软件尚未完成上机联调']),
    stage('baseline', '基线与级联风控', 'ready', ['基线已发布']),
  ],
  recent_handoffs: [
    { source: 'ledger', id: 2, at: '2026-12-03T10:00:00Z', kind: 'handoff', actor_name: '合成操作者',
      code: null, message: '状态已流转', from_status_id: 1, to_status_id: 2 },
    { source: 'ledger', id: 1, at: '2026-12-03T09:00:00Z', kind: 'handoff', actor_name: null,
      code: null, message: '方案已复核', from_status_id: null, to_status_id: null },
  ],
})

function renderLoop(data = loop()) {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } })
  client.setQueryData(['delivery-loop', data.issue_key], data)
  render(createElement(QueryClientProvider, { client },
    createElement(MemoryRouter, {}, createElement(DeliveryLoopPanel, { issueKey: data.issue_key })),
  ))
  return client
}

const focus = () => screen.getByRole('region', { name: '阶段详情' })

afterEach(() => vi.restoreAllMocks())

it.each(['manual', 'automatic'])('cancels the prior receipt after %s stage selection changes', async (change) => {
  vi.spyOn(api, 'post').mockResolvedValue({
    action: 'remind_missing_signers', dry_run: true, issue_version: 1, outcome: 'preview',
    blocked: false, reasons: [], from_status_id: 1, target_status_id: null, resulting_status_id: 1,
    effects: {}, preview: null, receipt: null, preview_intent: null, receipt_token: 'synthetic-receipt',
    delivery_loop: loop(),
  })
  const client = renderLoop()
  fireEvent.click(screen.getByTestId('delivery-advance-scheme'))
  await waitFor(() => expect(screen.getByTestId('delivery-confirm')).toBeEnabled())
  if (change === 'manual') fireEvent.click(screen.getByTestId('delivery-stage-intake'))
  else client.setQueryData(['delivery-loop', 'DLV-1'], { ...loop(), current_stage: 'handoff' })
  await waitFor(() => expect(screen.queryByTestId('delivery-preview')).not.toBeInTheDocument())
})

describe('delivery stage focus', () => {
  it('selects the current stage and shows every evidence point before the owner', () => {
    renderLoop()
    expect(screen.getByTestId('delivery-stage-scheme')).toHaveAttribute('aria-pressed', 'true')
    expect(within(focus()).getByText('缺少软件签核')).toBeVisible()
    expect(within(focus()).getByText('请核对接口约定')).toBeVisible()
    expect(focus().textContent!.indexOf('请核对接口约定')).toBeLessThan(focus().textContent!.indexOf('合成软件负责人'))
    expect(within(focus()).getByTestId('delivery-advance-scheme')).toBeEnabled()
    expect(screen.queryByTestId('delivery-preview')).not.toBeInTheDocument()
  })

  it('switches stage details without folding evidence or losing other executable actions', () => {
    renderLoop()
    fireEvent.click(screen.getByTestId('delivery-stage-handoff'))
    expect(screen.getByTestId('delivery-stage-handoff')).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByTestId('delivery-stage-scheme')).toHaveAttribute('aria-pressed', 'false')
    expect(within(focus()).getByText('软件尚未完成上机联调')).toBeVisible()
    expect(within(focus()).queryByText('缺少软件签核')).not.toBeInTheDocument()
    expect(within(focus()).getByTestId('delivery-advance-scheme')).toBeEnabled()
  })

  it.each([
    ['blocked', 'scheme'],
    ['done', 'baseline'],
  ] as const)('falls back to %s stages when there is no current stage', (status, expected) => {
    const data = loop()
    data.current_stage = null
    if (status === 'done') data.stages = data.stages.map((row) => ({ ...row, status: 'done' }))
    renderLoop(data)
    expect(screen.getByTestId(`delivery-stage-${expected}`)).toHaveAttribute('aria-pressed', 'true')
  })

  it('follows the next current stage after the workflow advances', async () => {
    const client = renderLoop()
    fireEvent.click(screen.getByTestId('delivery-stage-intake'))
    client.setQueryData(['delivery-loop', 'DLV-1'], { ...loop(), current_stage: 'handoff' })
    await waitFor(() => expect(screen.getByTestId('delivery-stage-handoff')).toHaveAttribute('aria-pressed', 'true'))
    expect(within(focus()).getByText('软件尚未完成上机联调')).toBeVisible()
  })
})

describe('compact handoff history', () => {
  it('keeps only the latest summary visible until all handoffs are expanded', () => {
    renderLoop()
    expect(screen.getByTestId('delivery-history-bar')).toHaveTextContent('最近交接：状态已流转 · 合成操作者')
    expect(screen.queryByTestId('delivery-history-list')).not.toBeInTheDocument()
    const toggle = screen.getByRole('button', { name: '展开全部 2 条' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(within(screen.getByTestId('delivery-history-list')).getByText('方案已复核')).toBeVisible()
    fireEvent.click(toggle)
    expect(screen.queryByTestId('delivery-history-list')).not.toBeInTheDocument()
  })

  it('shows an empty summary with no expansion button when there are no handoffs', () => {
    renderLoop({ ...loop(), recent_handoffs: [] })
    expect(screen.getByTestId('delivery-history-bar')).toHaveTextContent('暂无交接记录')
    expect(screen.queryByRole('button', { name: /展开全部/ })).not.toBeInTheDocument()
  })

  it('allows a single truncated handoff to be expanded in full', () => {
    const data = loop()
    data.recent_handoffs = data.recent_handoffs.slice(0, 1)
    renderLoop(data)
    fireEvent.click(screen.getByRole('button', { name: '展开全部 1 条' }))
    expect(within(screen.getByTestId('delivery-history-list')).getByText('状态已流转')).toBeVisible()
  })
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
