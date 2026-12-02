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

function Stage({ stage, index, current }: { stage: DeliveryLoopStage; index: number; current: boolean }) {
  const [open, setOpen] = useState(false)
  const owner = [
    stage.owner_role && tServer(stage.owner_role),
    stage.owner_name,
  ].filter(Boolean).join(' · ')
  const primary = stage.blockers[0] ?? stage.evidence[0]
  const summary = [
    owner && t('责任方：{owner}', { owner }),
    primary && tServer(primary),
    stage.status === 'not_applicable' && t('此阶段不适用于当前项目模式。'),
  ].filter(Boolean).join(' · ')
  const expandable = stage.evidence.length > 0
  return (
    <div
      className={`delivery-stage${current ? ' current' : ''}`}
      style={stage.status === 'not_applicable' ? { opacity: 0.68 } : undefined}
      data-testid={`delivery-stage-${stage.id}`}
      onClick={expandable ? () => setOpen((value) => !value) : undefined}
    >
      <button
        type="button"
        className="delivery-stage-toggle"
        aria-expanded={expandable ? open : undefined}
        aria-controls={expandable ? `delivery-evidence-${stage.id}` : undefined}
      >
        <span className="delivery-stage-head">
          <span className="delivery-stage-index">{index + 1}</span>
          <b title={tServer(stage.title)}>{tServer(stage.title)}</b>
          <span className={`badge ${STATUS_TONES[stage.status]}`}>{t(STATUS_LABELS[stage.status])}</span>
        </span>
        {summary && (
          <span className="delivery-stage-summary tiny faint" title={summary}>
            <span className="delivery-stage-summary-text">{summary}</span>
            {expandable && <span aria-hidden="true">{open ? '▴' : '▾'}</span>}
          </span>
        )}
      </button>
      {open && expandable && (
        <ul
          id={`delivery-evidence-${stage.id}`}
          className="delivery-stage-evidence"
          onClick={(entry) => entry.stopPropagation()}
        >
          {stage.evidence.map((item) => (
            <li key={item}>{tServer(item)}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function DeliveryLoopPanel({ issueKey }: { issueKey: string }) {
  const { toast, currentProject } = useApp()
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: ['delivery-loop', issueKey],
    queryFn: () => api.get<DeliveryLoop>(`/api/issues/${issueKey}/delivery-loop`),
  })
  const [preview, setPreview] = useState<DeliveryAdvanceResult | null>(null)
  const [pendingAction, setPendingAction] = useState<DeliveryLoopAction | null>(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [historyOpen, setHistoryOpen] = useState(false)
  const previewRef = useRef<HTMLDivElement>(null)
  const forbidden = query.error instanceof ApiError && query.error.status === 403

  useEffect(() => {
    if (preview) previewRef.current?.focus()
  }, [preview])

  const data = forbidden ? undefined : query.data

  const runPreview = async (next: DeliveryLoopAction) => {
    setBusy(next.action)
    setError('')
    setNotice('')
    try {
      const result = await api.post<DeliveryAdvanceResult>(
        `/api/issues/${issueKey}/delivery-loop/advance`,
        advanceBody(next, null, data?.issue_version ?? 0),
      )
      setPendingAction(next)
      setPreview(result)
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
      const syncOnly = isSyncOnlyResult(result)
      const message = syncOnly
        ? t('仅同步软件快照，未转测')
        : result.outcome === 'applied'
          ? t('交接已执行，证据链已记录。')
          : result.outcome === 'noop'
            ? t('未发生改变')
            : t('交接部分执行，请查看阶段状态。')
      setNotice(message)
      toast(message, result.outcome === 'applied' || result.outcome === 'partial' ? 'success' : 'info')
      setPreview(null)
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
        setPreview(null)
        setPendingAction(null)
      }
      if (apiError.status === 403) toast(t('没有权限执行该操作'), 'error')
      setError(tServer(apiError.message))
    } finally {
      setBusy('')
    }
  }

  if (query.isLoading) return <div className="card card-pad col">{t('加载交付闭环…')}</div>
  if (!data) {
    return (
      <div className={forbidden ? 'card card-pad col callout danger' : 'card card-pad col'} role="alert">
        {tServer((query.error as Error)?.message)}
      </div>
    )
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
        <div className="row">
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
          <Stage key={stage.id} stage={stage} index={index} current={stage.id === data.current_stage} />
        ))}
      </div>

      {data.stages.some((stage) => stage.next_action && !stage.next_action.href) && (
        <div className="row wrap">
          {data.stages
            .filter((stage) => stage.next_action && !stage.next_action.href)
            .map((stage) => {
              const next = stage.next_action!
              return (
                <span className="row" key={stage.id}>
                  <button
                    type="button"
                    className="btn sm primary"
                    disabled={!next.allowed || busy !== ''}
                    title={next.reason ? tServer(next.reason.message) : undefined}
                    onClick={() => runPreview(next)}
                    data-testid={`delivery-advance-${stage.id}`}
                  >
                    {busy === next.action ? t('预演中…') : tServer(next.label)}
                  </button>
                  {next.reason && !next.allowed && (
                    <span className="small faint">{tServer(next.reason.message)}</span>
                  )}
                </span>
              )
            })}
        </div>
      )}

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
            <button type="button" className="btn sm ghost" onClick={() => setPreview(null)}>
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
              {busy === 'confirm' ? t('执行中…') : t('确认推进')}
            </button>
          </div>
          {preview.receipt?.can_confirm === false && (
            <div className="small danger-text">{tServer(preview.receipt.gate_verdict.reason)}</div>
          )}
        </div>
      )}

      <div style={{ paddingTop: 8, borderTop: '1px solid var(--border)' }}>
        <div className="row">
          <h4 style={{ margin: 0, fontSize: 13 }}>{t('最近交接记录')}</h4>
          <span className="spacer" />
          {data.recent_handoffs.length > 1 && (
            <button
              type="button"
              className="btn sm ghost"
              onClick={() => setHistoryOpen((value) => !value)}
            >
              {historyOpen
                ? t('收起交接记录')
                : t('展开全部 {n} 条', { n: data.recent_handoffs.length })}
            </button>
          )}
        </div>
        {data.recent_handoffs.length === 0 && <div className="small faint">{t('暂无交接记录')}</div>}
        <div className="col" style={{ gap: 6 }}>
          {data.recent_handoffs.map((event, index) => (
            <div
              className="row delivery-history-row"
              key={`${event.source}-${event.id}`}
              hidden={!historyOpen && index > 0}
              style={{ alignItems: 'flex-start' }}
            >
              <span
                aria-hidden="true"
                style={{ flex: 'none', width: 7, height: 7, marginTop: 6, borderRadius: '50%', background: 'var(--accent)' }}
              />
              <div style={{ minWidth: 0 }}>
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
      </div>
    </div>
  )
}
