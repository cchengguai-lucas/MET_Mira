import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { createElement } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import { DeliveryLoopPanel, advanceBody, isSyncOnlyResult } from './DeliveryLoopPanel'
import type { DeliveryAdvanceResult, DeliveryLoop, DeliveryLoopAction, DeliveryLoopStage } from '../types'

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
    createElement(MemoryRouter, {}, createElement('div', { className: 'issue-main' },
      createElement(DeliveryLoopPanel, { issueKey: data.issue_key }),
      createElement('section', { id: `scheme-confirmation-${data.issue_key}`, 'data-section': 'scheme-confirmation', tabIndex: -1 }, '合成方案确认表单'),
    )),
  ))
  return client
}

const focus = () => screen.getByRole('region', { name: '阶段详情' })
const todo = () => screen.getByRole('region', { name: '当前阶段待办' })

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

function reminderResult(code = 'OK'): DeliveryAdvanceResult {
  const ready = code === 'OK'
  return {
    action: 'remind_missing_signers', dry_run: true, issue_version: 1,
    outcome: ready ? 'preview' : 'noop', blocked: false,
    reasons: ready ? [] : [{ code, message: code === 'REMINDER_DEDUPED' ? '近期已提醒' : '没有可通知的签核人员', fields: [] }],
    from_status_id: 1, target_status_id: null, resulting_status_id: 1,
    effects: {}, preview: null, preview_intent: null,
    receipt_token: ready ? 'synthetic-receipt' : null,
    receipt: {
      simulated_at: '2026-12-03T10:00:00Z', fingerprint_version: 'mira-world-v1',
      world_fingerprint: 'synthetic-fingerprint', status: ready ? 'ready' : 'blocked',
      can_confirm: ready, field_diffs: [],
      gate_verdict: { allowed: ready, code, reason: ready ? '可执行此意图' : '近期已提醒', missing_items: [] },
      planned_notifications: ready ? [{ recipient: '合成软件负责人', channel: 'in_app', summary: '等待方案签核' }] : [],
      schedule_impact: { work_mode: 'delivery', status: 'unavailable' },
    },
    delivery_loop: loop(),
  }
}

describe('signer reminder follow-up', () => {
  it('replaces only a deduped reminder with waiting guidance instead of an error receipt', async () => {
    vi.spyOn(api, 'post').mockResolvedValue(reminderResult('REMINDER_DEDUPED'))
    renderLoop()
    fireEvent.click(screen.getByTestId('delivery-advance-scheme'))
    const waiting = await screen.findByRole('status')
    expect(waiting).toHaveTextContent('已提醒缺签人员，等待签核。')
    expect(waiting).not.toHaveClass('danger')
    expect(screen.queryByTestId('action-receipt')).not.toBeInTheDocument()
    expect(screen.queryByTestId('delivery-confirm')).not.toBeInTheDocument()
    expect(within(todo()).getByRole('button', { name: '前往方案确认' })).toBeEnabled()
    expect(todo()).toHaveTextContent('提醒会发送通知，不会代替签核或推进状态。')
  })

  it('does not claim reminders were sent until a confirmable preview is applied', async () => {
    vi.spyOn(api, 'post')
      .mockResolvedValueOnce(reminderResult())
      .mockResolvedValueOnce({ ...reminderResult(), dry_run: false, outcome: 'applied', effects: { notified_user_ids: [2] } })
    renderLoop()
    fireEvent.click(screen.getByTestId('delivery-advance-scheme'))
    await screen.findByTestId('action-receipt')
    expect(screen.queryByText('已提醒缺签人员，等待签核。')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '确认发送提醒' }))
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('已提醒缺签人员，等待签核。'))
    expect(screen.queryByTestId('delivery-preview')).not.toBeInTheDocument()
    expect(within(todo()).getByRole('button', { name: '前往方案确认' })).toBeEnabled()
  })

  it.each(['NO_ELIGIBLE_SIGNERS', 'ALREADY_COMPLETE'])('preserves the real receipt for %s', async (code) => {
    vi.spyOn(api, 'post').mockResolvedValue(reminderResult(code))
    renderLoop()
    fireEvent.click(screen.getByTestId('delivery-advance-scheme'))
    expect(await screen.findByTestId('action-receipt')).toHaveClass('danger')
    expect(screen.getByTestId('delivery-confirm')).toBeDisabled()
    expect(screen.queryByText('已提醒缺签人员，等待签核。')).not.toBeInTheDocument()
  })

  it('does not hide a blocked result even when it contains a dedupe reason', async () => {
    vi.spyOn(api, 'post').mockResolvedValue({ ...reminderResult('REMINDER_DEDUPED'), blocked: true })
    renderLoop()
    fireEvent.click(screen.getByTestId('delivery-advance-scheme'))
    expect(await screen.findByTestId('action-receipt')).toHaveClass('danger')
  })

  it('focuses the current issue scheme confirmation target without executing an action', () => {
    renderLoop()
    const target = screen.getByText('合成方案确认表单')
    target.scrollIntoView = vi.fn()
    fireEvent.click(screen.getByRole('button', { name: '前往方案确认' }))
    expect(target).toHaveFocus()
    expect(screen.queryByTestId('delivery-preview')).not.toBeInTheDocument()
  })

  it('focuses its own form when the same issue is also open in a background view', () => {
    render(createElement('section', { id: 'scheme-confirmation-DLV-1', 'data-section': 'scheme-confirmation', tabIndex: -1 }, '后台方案确认表单'))
    const background = screen.getByText('后台方案确认表单')
    background.scrollIntoView = vi.fn()
    renderLoop()
    const target = screen.getByText('合成方案确认表单')
    target.scrollIntoView = vi.fn()
    fireEvent.click(screen.getByRole('button', { name: '前往方案确认' }))
    expect(target).toHaveFocus()
    expect(background).not.toHaveFocus()
  })

  it('offers development advance guidance only when scheme and target gates are ready', () => {
    const data = loop()
    data.current_stage = 'stage_2_scheme'
    data.stages[1] = stage('stage_2_scheme', '方案会签', 'ready', ['三方已签核'], action('advance_status'))
    renderLoop(data)
    expect(todo()).toHaveTextContent('会签与必填项已齐备，可预检并推进至研发中。')
    expect(within(todo()).getByTestId('delivery-advance-stage_2_scheme')).toBeEnabled()
    expect(screen.queryByRole('button', { name: '前往方案确认' })).not.toBeInTheDocument()
  })

  it('does not carry a reminder notice into a changed scheme version', async () => {
    vi.spyOn(api, 'post').mockResolvedValue(reminderResult('REMINDER_DEDUPED'))
    const client = renderLoop()
    fireEvent.click(screen.getByTestId('delivery-advance-scheme'))
    await screen.findByRole('status')
    client.setQueryData(['delivery-loop', 'DLV-1'], { ...loop(), issue_version: 2 })
    await waitFor(() => expect(screen.queryByText('已提醒缺签人员，等待签核。')).not.toBeInTheDocument())
  })
})

describe('current stage todo', () => {
  it('keeps actions in a separate region between the stage cards and details', () => {
    renderLoop()
    const cards = screen.getByTestId('delivery-stage-baseline').parentElement!
    expect(cards.nextElementSibling).toBe(todo())
    expect(todo().nextElementSibling).toBe(focus())
    expect(within(todo()).getByText('方案会签')).toBeVisible()
    expect(within(todo()).getByTestId('delivery-advance-scheme')).toBeEnabled()
    expect(within(focus()).queryByRole('button')).not.toBeInTheDocument()
    expect(focus()).not.toHaveTextContent('下一步：')
  })

  it('keeps action order and signer guidance independent of the selected details', () => {
    const data = loop()
    data.stages[2].next_action = action('sync_software_and_handoff')
    renderLoop(data)
    const actions = () => within(todo()).getAllByTestId(/^delivery-advance-/).map((button) => button.dataset.testid)
    expect(actions()).toEqual(['delivery-advance-scheme', 'delivery-advance-handoff'])
    fireEvent.click(screen.getByTestId('delivery-stage-handoff'))
    expect(actions()).toEqual(['delivery-advance-scheme', 'delivery-advance-handoff'])
    expect(within(todo()).getByRole('button', { name: '前往方案确认' })).toBeEnabled()
    expect(todo()).toHaveTextContent('等待签核')
    expect(within(focus()).queryByRole('button')).not.toBeInTheDocument()
  })

  it('preserves a sent reminder when browsing other stage details', async () => {
    vi.spyOn(api, 'post').mockResolvedValue(reminderResult('REMINDER_DEDUPED'))
    renderLoop()
    fireEvent.click(screen.getByTestId('delivery-advance-scheme'))
    await screen.findByRole('status')
    fireEvent.click(screen.getByTestId('delivery-stage-handoff'))
    expect(within(todo()).getByRole('status')).toHaveTextContent('已提醒缺签人员，等待签核。')
  })

  it('preserves disabled action permissions and their explanation', () => {
    const data = loop()
    data.stages[1].next_action = {
      ...action('remind_missing_signers'), allowed: false,
      reason: { code: 'COMMENT_FORBIDDEN', message: '没有权限评论此问题', fields: [] },
    }
    renderLoop(data)
    expect(within(todo()).getByTestId('delivery-advance-scheme')).toBeDisabled()
    expect(todo()).toHaveTextContent('没有权限评论此问题')
  })

  it('shows an empty todo without inventing an action', () => {
    const data = loop()
    data.stages[1].next_action = null
    renderLoop(data)
    expect(todo()).toHaveTextContent('暂无可执行操作')
    expect(within(todo()).queryByRole('button')).not.toBeInTheDocument()
  })
})

describe('delivery stage focus', () => {
  it('selects the current stage and shows every evidence point before the owner', () => {
    renderLoop()
    expect(screen.getByTestId('delivery-stage-scheme')).toHaveAttribute('aria-pressed', 'true')
    expect(within(focus()).getByText('缺少软件签核')).toBeVisible()
    expect(within(focus()).getByText('请核对接口约定')).toBeVisible()
    expect(focus().textContent!.indexOf('请核对接口约定')).toBeLessThan(focus().textContent!.indexOf('合成软件负责人'))
    expect(within(todo()).getByTestId('delivery-advance-scheme')).toBeEnabled()
    expect(screen.queryByTestId('delivery-preview')).not.toBeInTheDocument()
  })

  it('switches stage details without folding evidence or losing other executable actions', () => {
    renderLoop()
    fireEvent.click(screen.getByTestId('delivery-stage-handoff'))
    expect(screen.getByTestId('delivery-stage-handoff')).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByTestId('delivery-stage-scheme')).toHaveAttribute('aria-pressed', 'false')
    expect(within(focus()).getByText('软件尚未完成上机联调')).toBeVisible()
    expect(within(focus()).queryByText('缺少软件签核')).not.toBeInTheDocument()
    expect(within(todo()).getByTestId('delivery-advance-scheme')).toBeEnabled()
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
