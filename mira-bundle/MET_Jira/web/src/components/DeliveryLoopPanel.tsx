import '../deliveryLocales'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../api'
import { useApp } from '../context'
import { t, tServer } from '../i18n'
import { fmtDateTime } from '../labels'
import type {
  DeliveryAdvanceResult,
  DeliveryLoop,
  DeliveryLoopAction,
  DeliveryLoopStage,
} from '../types'
import { ActionReceipt } from './ActionReceipt'

const STATUS_LABELS: Record<DeliveryLoopStage['status'], string> = {
  done: '已完成',
  ready: '可推进',
  pending: '待前序',
  blocked: '受阻',
  not_applicable: '不适用',
}

const STATUS_TONES: Record<DeliveryLoopStage['status'], string> = {
  done: 'success',
  ready: 'accent',
  pending: '',
  blocked: 'danger',
  not_applicable: '',
}

export function advanceBody(
  action: Pick<DeliveryLoopAction, 'action'>,
  token: string | null,
  version: number,
) {
  return token
    ? {
        action: action.action,
        dry_run: false,
        expected_version: version,
        receipt_token: token,
      }
    : { action: action.action, dry_run: true }
}

export function isSyncOnlyResult(
  result: Pick<DeliveryAdvanceResult, 'preview_intent' | 'outcome' | 'effects'>,
) {
  if (result.preview_intent === 'sync_only') return true
  return (
    result.outcome === 'partial' &&
    result.effects.snapshot_saved === true &&
    result.effects.status_changed !== true
  )
}

export function DeliveryLoopPanel({ issueKey }: { issueKey: string }) {
  const { toast, currentProject } = useApp()
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['delivery-loop', issueKey],
    queryFn: () => api.get<DeliveryLoop>(`/api/issues/${issueKey}/delivery-loop`),
  })
  const [issuedPreview, setIssuedPreview] = useState<{
    issueKey: string; stageId: string; result: DeliveryAdvanceResult
  } | null>(null)
  const [pendingAction, setPendingAction] = useState<DeliveryLoopAction | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [reminderSent, setReminderSent] = useState<{
    issueKey: string; stageId: string; version: number
  } | null>(null)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [selection, setSelection] = useState<{
    issueKey: string; currentStage: string | null; id: string
  } | null>(null)
  const previewRef = useRef<HTMLDivElement>(null)
  const forbidden = query.error instanceof ApiError && query.error.status === 403

  const data = forbidden ? undefined : query.data
  const selected = data && (data.stages.find((stage) =>
    selection?.issueKey === issueKey &&
    selection.currentStage === data.current_stage &&
    stage.id === selection.id,
  ) ?? data.stages.find((stage) => stage.id === data.current_stage)
    ?? data.stages.find((stage) => stage.status === 'blocked')
    ?? data.stages[data.stages.length - 1])
  const preview = issuedPreview?.issueKey === issueKey && issuedPreview.stageId === selected?.id
    ? issuedPreview.result : null

  useEffect(() => {
    if (preview) previewRef.current?.focus()
    else if (issuedPreview) {
      setIssuedPreview(null)
      setPendingAction(null)
    }
  }, [preview, issuedPreview])

  const runPreview = async (next: DeliveryLoopAction, stageId: string) => {
    setBusy(next.action)
    setError('')
    setNotice('')
    try {
      const result = await api.post<DeliveryAdvanceResult>(
        `/api/issues/${issueKey}/delivery-loop/advance`,
        advanceBody(next, null, data?.issue_version ?? 0),
      )
      if (
        next.action === 'remind_missing_signers' &&
        result.outcome === 'noop' && !result.blocked &&
        result.reasons.length === 1 && result.reasons[0].code === 'REMINDER_DEDUPED'
      ) {
        setIssuedPreview(null)
        setPendingAction(null)
        setReminderSent({ issueKey, stageId, version: result.issue_version })
      } else {
        setPendingAction(next)
        setIssuedPreview({ issueKey, stageId, result })
      }
    } catch (caught) {
      setError((caught as Error).message)
    } finally {
      setBusy('')
    }
  }

  const confirm = async () => {
    if (!preview?.receipt_token || !pendingAction) return
    setBusy('confirm')
    setError('')
    try {
      const result = await api.post<DeliveryAdvanceResult>(
        `/api/issues/${issueKey}/delivery-loop/advance`,
        advanceBody(pendingAction, preview.receipt_token, preview.issue_version),
      )
      const reminded = pendingAction.action === 'remind_missing_signers' && result.outcome === 'applied'
      if (reminded) setReminderSent({ issueKey, stageId: selected!.id, version: result.issue_version })
      const syncOnly = isSyncOnlyResult(result)
      const message = reminded
        ? t('已提醒缺签人员，等待签核。')
        : syncOnly
        ? t('仅同步软件快照，未转测')
        : result.outcome === 'applied'
          ? t('交接已执行，证据链已记录。')
          : result.outcome === 'noop'
            ? t('未发生改变')
            : t('交接部分执行，请查看阶段状态。')
      setNotice(reminded ? '' : message)
      toast(message, result.outcome === 'applied' || result.outcome === 'partial' ? 'success' : 'info')
      setIssuedPreview(null)
      setPendingAction(null)
      await queryClient.invalidateQueries({ queryKey: ['delivery-loop', issueKey] })
      await queryClient.invalidateQueries({ queryKey: ['issue', issueKey] })
      await queryClient.invalidateQueries({ queryKey: ['comments', issueKey] })
      await queryClient.invalidateQueries({ queryKey: ['activity', issueKey] })
      if (currentProject) {
        await queryClient.invalidateQueries({ queryKey: ['delivery-metrics', currentProject] })
        await queryClient.invalidateQueries({ queryKey: ['ledger', currentProject] })
      }
    } catch (caught) {
      const apiError = caught as ApiError
      if (apiError.code === 'world_state_drifted' || apiError.code === 'STALE_WRITE') {
        setIssuedPreview(null)
        setPendingAction(null)
      }
      if (apiError.status === 403) toast(t('没有权限执行该操作'), 'error')
      setError(tServer(apiError.message))
    } finally {
      setBusy('')
    }
  }

  if (query.isLoading) return <div className="card card-pad col">{t('加载交付闭环…')}</div>
  if (!data || !selected) {
    return (
      <div className={forbidden ? 'card card-pad col callout danger' : 'card card-pad col'} role="alert">
        {tServer((query.error as Error)?.message)}
      </div>
    )
  }

  const owner = [selected.owner_role && tServer(selected.owner_role), selected.owner_name]
    .filter(Boolean).join(' · ')
  const actions = data.stages.filter((stage) => stage.next_action && !stage.next_action.href)
  const latest = data.recent_handoffs[0]
  const latestSummary = latest
    ? [tServer(latest.message), latest.actor_name, fmtDateTime(latest.at)].filter(Boolean).join(' · ')
    : t('暂无交接记录')
  const selectStage = (id: string) => {
    setSelection({ issueKey, currentStage: data.current_stage, id })
    setIssuedPreview(null)
    setPendingAction(null)
  }

  return (
    <div className="card card-pad col" data-testid="delivery-loop">
      <div className="row wrap">
        <h3 style={{ margin: 0, fontSize: 15 }}>
          {t('交付闭环')}{' '}
          <span
            className="badge"
            style={{ height: 15, padding: '0 5px', fontSize: 10, borderRadius: '50%' }}
            title={t('四阶段推进 · 每次推进先预演副作用并绑定世界指纹')}
            aria-label={t('四阶段推进 · 每次推进先预演副作用并绑定世界指纹')}
          >
            ?
          </span>
        </h3>
        <span className="spacer" />
        <div className="row wrap" style={{ marginLeft: 'auto', justifyContent: 'flex-end' }}>
          <span className="pill">
            {t('当前阶段：{stage}', {
              stage: data.current_stage
                ? tServer(data.stages.find((row) => row.id === data.current_stage)?.title ?? '已完成')
                : t('已完成'),
            })}
          </span>
          {data.stages
            .filter((stage) => stage.next_action?.href)
            .map((stage) => (
              <Link key={stage.id} className="small" to={stage.next_action!.href!}>
                {tServer(stage.next_action!.label)}
              </Link>
            ))}
        </div>
      </div>

      <div className="delivery-stages">
        {data.stages.map((stage, index) => (
          <button
            key={stage.id}
            type="button"
            className={`btn col delivery-stage${stage.id === selected.id ? ' current' : ''}`}
            style={stage.status === 'not_applicable' ? { opacity: 0.68 } : undefined}
            data-testid={`delivery-stage-${stage.id}`}
            aria-pressed={stage.id === selected.id}
            aria-current={stage.id === data.current_stage ? 'step' : undefined}
            aria-controls={`delivery-focus-${issueKey}`}
            disabled={busy !== ''}
            onClick={() => selectStage(stage.id)}
          >
            <span className="row" style={{ alignItems: 'flex-start', gap: 6 }}>
              <span
                className={`badge ${STATUS_TONES[stage.status]}`}
                aria-hidden="true"
                style={{ flex: 'none', width: 20, justifyContent: 'center', padding: 0, borderRadius: '50%' }}
              >
                {stage.status === 'done' ? '✓' : stage.status === 'blocked' ? '!' : index + 1}
              </span>
              <b style={{ fontSize: 13, lineHeight: 1.4, overflowWrap: 'anywhere' }}>{tServer(stage.title)}</b>
            </span>
            <span className="row wrap" style={{ gap: 4 }}>
              <span className={`badge ${STATUS_TONES[stage.status]}`}>{t(STATUS_LABELS[stage.status])}</span>
              {stage.id === data.current_stage && <span className="tiny faint">{t('当前阶段')}</span>}
            </span>
          </button>
        ))}
      </div>

      <div className="callout col" role="region" aria-label={t('当前阶段待办')} data-testid="delivery-todo">
        <b>{t('当前阶段待办')}</b>
        {actions.length === 0 && <span className="small faint">{t('暂无可执行操作')}</span>}
        {actions.map((stage) => {
          const next = stage.next_action!
          const waitingForSigners = next.action === 'remind_missing_signers'
          const reminded = waitingForSigners && reminderSent?.issueKey === issueKey &&
            reminderSent.stageId === stage.id && reminderSent.version === data.issue_version
          const schemeReady = stage.id === 'stage_2_scheme' && stage.status === 'ready' &&
            next.action === 'advance_status' && next.allowed
          return (
            <div className="row wrap" key={stage.id} style={{ alignItems: 'flex-start' }}>
              <div className="col" style={{ flex: '1 1 260px', minWidth: 0, gap: 4, overflowWrap: 'anywhere' }}>
                <div className="row wrap">
                  <b>{tServer(stage.title)}</b>
                  <span className={`badge ${STATUS_TONES[stage.status]}`}>{t(STATUS_LABELS[stage.status])}</span>
                  {stage.id === data.current_stage && <span className="tiny faint">{t('当前阶段')}</span>}
                </div>
                {waitingForSigners && (
                  <div className="col" style={{ gap: 4 }}>
                    <b>{t('等待签核')}</b>
                    {reminded && <span role="status">{t('已提醒缺签人员，等待签核。')}</span>}
                    <span className="small">{t('下一步：缺签人员在「方案确认」中完成签核；签核与必填项齐备后，预检并推进至研发中。')}</span>
                    <span className="tiny faint">{t('提醒会发送通知，不会代替签核或推进状态。')}</span>
                  </div>
                )}
                {schemeReady && <span className="small">{t('会签与必填项已齐备，可预检并推进至研发中。')}</span>}
                {next.reason && !next.allowed && <span className="small faint">{tServer(next.reason.message)}</span>}
              </div>
              <div className="row wrap" style={{ marginLeft: 'auto' }}>
                {waitingForSigners && (
                  <button
                    type="button"
                    className="btn sm primary"
                    onClick={(event) => {
                      const target = event.currentTarget.closest('.issue-main')
                        ?.querySelector<HTMLElement>('[data-section="scheme-confirmation"]')
                      target?.scrollIntoView({ block: 'start' })
                      target?.focus({ preventScroll: true })
                    }}
                  >
                    {t('前往方案确认')}
                  </button>
                )}
                <button
                  type="button"
                  className={`btn sm${waitingForSigners ? '' : ' primary'}`}
                  style={{ height: 'auto', minHeight: 28, padding: '4px 10px', whiteSpace: 'normal', textAlign: 'left' }}
                  disabled={!next.allowed || busy !== ''}
                  title={next.reason ? tServer(next.reason.message) : undefined}
                  onClick={() => { selectStage(stage.id); void runPreview(next, stage.id) }}
                  data-testid={`delivery-advance-${stage.id}`}
                >
                  {busy === next.action ? t('预演中…') : tServer(next.label)}
                </button>
              </div>
            </div>
          )
        })}
      </div>

      <div
        id={`delivery-focus-${issueKey}`}
        className={`callout col${selected.status === 'blocked' && selected.next_action?.action !== 'remind_missing_signers' ? ' danger' : ''}`}
        style={{
          minWidth: 0,
          overflowWrap: 'anywhere',
          ...(selected.status === 'ready' ? { background: 'var(--accent-soft)' } : {}),
        }}
        role="region"
        aria-label={t('阶段详情')}
      >
        <div className="row wrap">
          <span className={`badge ${STATUS_TONES[selected.status]}`}>{t(STATUS_LABELS[selected.status])}</span>
          <b>{tServer(selected.title)}</b>
        </div>
        {selected.evidence.length > 0 && (
          <ul className="col" style={{ margin: 0, paddingLeft: 18, gap: 3 }}>
            {selected.evidence.map((item) => <li key={item}>{tServer(item)}</li>)}
          </ul>
        )}
        {selected.status === 'not_applicable' && <span>{t('此阶段不适用于当前项目模式。')}</span>}
        {owner && <span className="tiny faint">{t('责任方：{owner}', { owner })}</span>}
      </div>

      {error && (
        <div className="callout danger" role="alert">
          {error}
          <span className="small faint">{t('世界状态变化后必须重新预演，不能复用旧回执。')}</span>
        </div>
      )}
      {notice && (
        <div className="callout success" role="status">
          {notice}
        </div>
      )}

      {preview && (
        <div
          className="col"
          data-testid="delivery-preview"
          ref={previewRef}
          tabIndex={-1}
          role="region"
          aria-live="polite"
          aria-label={t('副作用预演回执')}
        >
          {preview.receipt && <ActionReceipt receipt={preview.receipt} />}
          {preview.reasons.length > 0 && (
            <div className="small faint">
              {preview.reasons.map((row) => tServer(row.message)).join('；')}
            </div>
          )}
          <div className="row" style={{ gap: 8, justifyContent: 'flex-end' }}>
            <button type="button" className="btn sm ghost" onClick={() => setIssuedPreview(null)}>
              {t('取消预演')}
            </button>
            <button
              type="button"
              className="btn sm primary"
              disabled={
                busy !== '' ||
                !preview.receipt_token ||
                preview.receipt?.can_confirm === false ||
                preview.outcome === 'noop'
              }
              title={preview.receipt ? tServer(preview.receipt.gate_verdict.reason) : undefined}
              onClick={confirm}
              data-testid="delivery-confirm"
            >
              {busy === 'confirm' ? t('执行中…') : pendingAction?.action === 'remind_missing_signers' ? t('确认发送提醒') : t('确认推进')}
            </button>
          </div>
          {preview.receipt?.can_confirm === false && (
            <div className="small danger-text">{tServer(preview.receipt.gate_verdict.reason)}</div>
          )}
        </div>
      )}

      <div className="col" style={{ paddingTop: 8, borderTop: '1px solid var(--border)' }}>
        <div className="row" data-testid="delivery-history-bar">
          <span
            className="small faint"
            style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
            title={latestSummary}
          >
            {t('最近交接：{summary}', { summary: latestSummary })}
          </span>
          {data.recent_handoffs.length > 0 && (
            <button
              type="button"
              className="btn sm ghost"
              style={{ flex: 'none' }}
              aria-expanded={historyOpen}
              aria-controls={`delivery-handoffs-${issueKey}`}
              onClick={() => setHistoryOpen((value) => !value)}
            >
              {historyOpen
                ? t('收起交接记录')
                : t('展开全部 {n} 条', { n: data.recent_handoffs.length })}
            </button>
          )}
        </div>
        {historyOpen && (
          <div id={`delivery-handoffs-${issueKey}`} className="col" style={{ gap: 6 }} data-testid="delivery-history-list">
            {data.recent_handoffs.map((event) => (
              <div className="row" key={`${event.source}-${event.id}`} style={{ alignItems: 'flex-start' }}>
                <span
                  aria-hidden="true"
                  style={{ flex: 'none', width: 7, height: 7, marginTop: 6, borderRadius: '50%', background: 'var(--accent)' }}
                />
                <div style={{ minWidth: 0, overflowWrap: 'anywhere' }}>
                  <div className="small">
                    <b>{tServer(event.message)}</b>
                    {event.code && <code className="tiny faint" style={{ marginLeft: 6 }}>{event.code}</code>}
                  </div>
                  <div className="tiny faint">
                    {[event.actor_name, fmtDateTime(event.at)].filter(Boolean).join(' · ')}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
