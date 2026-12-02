import '../deliveryLocales'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, ApiError } from '../api'
import { t, tServer } from '../i18n'
import { fmtDateTime } from '../labels'
import { Tabs } from './ui'

export interface LedgerEntry {
  seq: number
  project_key: string
  issue_key: string | null
  event_type: string
  actor_name: string | null
  payload_json: Record<string, unknown>
  created_at: string
  prev_hash: string
  entry_hash: string
}

interface LedgerPage {
  project_key: string
  snapshot: { head_seq: number; head_hash: string }
  entries: LedgerEntry[]
  next_cursor: string | null
}

export interface LedgerVerify {
  valid: boolean
  total: number
  head_seq: number
  head_hash: string | null
  broken_seq?: number | null
  broken_reason?: string | null
}

export type LedgerTab = 'product' | 'meta'
export type LedgerTone = 'valid' | 'broken'

export function ledgerEntriesForTab(entries: LedgerEntry[], tab: LedgerTab): LedgerEntry[] {
  return entries.filter((entry) =>
    tab === 'meta' ? entry.event_type === 'meta_agent_handoff' : entry.event_type !== 'meta_agent_handoff',
  )
}

export function ledgerVerifyTone(result: LedgerVerify): LedgerTone {
  return result.valid ? 'valid' : 'broken'
}

const EVENT_LABELS: Record<string, string> = {
  agent_confirmed: 'AI 操作已确认',
  agent_rejected: 'AI 操作已拒绝',
  gate_denied: '门禁拦截',
  handoff_advanced: '交接推进',
  software_snapshot_synced: '同步软件快照',
  scheme_reviewed: '方案复核',
  cascade_applied: '级联改期',
  meta_agent_handoff: 'Meta-DELIVER 交接',
}

function Shield({ broken }: { broken: boolean }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="28"
      height="28"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{ flex: 'none' }}
    >
      <path d="M12 2.8 20 6v5.5c0 4.8-3.4 8.2-8 9.7-4.6-1.5-8-4.9-8-9.7V6l8-3.2z" />
      {broken ? <path d="m8.8 8.8 6.4 6.4m0-6.4-6.4 6.4" /> : <path d="m8.4 12.2 2.4 2.4 4.8-5" />}
    </svg>
  )
}

function entryDetail(entry: LedgerEntry): string | null {
  const payload = entry.payload_json
  if (entry.event_type === 'meta_agent_handoff') {
    const role = typeof payload.role === 'string' ? payload.role : ''
    const phase = typeof payload.phase === 'string' ? payload.phase : ''
    const commit = typeof payload.commit_sha === 'string' ? payload.commit_sha.slice(0, 8) : ''
    return [role && t('角色 {role}', { role }), phase && t('阶段 {phase}', { phase }), commit]
      .filter(Boolean)
      .join(' · ')
  }
  const outcome = typeof payload.outcome === 'string' ? payload.outcome : ''
  const code = typeof payload.code === 'string' ? payload.code : ''
  return [outcome, code].filter(Boolean).join(' · ')
}

export function DeliveryLedgerCard({ projectKey }: { projectKey: string }) {
  const [tab, setTab] = useState<LedgerTab>('product')
  const [verified, setVerified] = useState<LedgerVerify | null>(null)
  const [verifyError, setVerifyError] = useState('')
  const [checking, setChecking] = useState(false)
  const ledger = useQuery({
    queryKey: ['ledger', projectKey],
    queryFn: () => api.get<LedgerPage>(`/api/projects/${projectKey}/ledger?limit=100`),
  })

  const forbidden = ledger.error instanceof ApiError && ledger.error.status === 403
  const entries = ledger.isError ? [] : ledgerEntriesForTab(ledger.data?.entries ?? [], tab)
  const stale = Boolean(verified && ledger.data && verified.head_seq !== ledger.data.snapshot.head_seq)
  const verify = async () => {
    setChecking(true)
    setVerifyError('')
    try {
      setVerified(await api.get<LedgerVerify>(`/api/projects/${projectKey}/ledger/verify`))
    } catch (error) {
      setVerified(null)
      setVerifyError((error as Error).message)
    } finally {
      setChecking(false)
    }
  }

  return (
    <div className="card card-pad delivery-ledger-card" data-testid="ledger-card">
      <div className="row wrap">
        <div style={{ minWidth: 0 }}>
          <h3 style={{ margin: '0 0 2px', fontSize: 15 }}>{t('交付证据链')}</h3>
          <div className="small faint">{t('哈希链式记录，任何篡改都会在断点处暴露。')}</div>
        </div>
        <span className="spacer" />
        {!forbidden && (
          <button
            type="button"
            className="btn sm primary"
            onClick={verify}
            disabled={checking}
            data-testid="ledger-verify"
          >
            {checking ? t('校验中…') : t('校验证据链')}
          </button>
        )}
      </div>

      {verified && stale && (
        <div className="callout warning" role="status" style={{ marginTop: 10 }} data-testid="ledger-stale">
          {t('证据链已追加，旧校验结果已过期，请重新校验。')}
        </div>
      )}
      {verified && !stale && (
        <div
          className={`callout ${verified.valid ? 'success' : 'danger'}`}
          role="status"
          style={{ marginTop: 10 }}
          data-testid={verified.valid ? 'ledger-shield' : 'ledger-broken'}
        >
          <div className="row">
            <span style={{ color: verified.valid ? 'var(--success)' : 'var(--danger)' }}>
              <Shield broken={!verified.valid} />
            </span>
            <div style={{ minWidth: 0 }}>
              <b>
                {verified.valid
                  ? t('证据链校验通过 · 共 {n} 条', { n: verified.total })
                  : t('证据链在序号 {seq} 处断裂', { seq: verified.broken_seq ?? '—' })}
              </b>
              <div className="small faint">
                {verified.valid
                  ? t('头部 #{seq} · {hash}', { seq: verified.head_seq, hash: (verified.head_hash ?? '').slice(0, 10) })
                  : tServer(verified.broken_reason ?? t('请检查该行前后的哈希链'))}
              </div>
            </div>
          </div>
        </div>
      )}
      {verifyError && <div className="callout danger" style={{ marginTop: 10 }}>{tServer(verifyError)}</div>}

      <div style={{ marginTop: 10 }}>
        <Tabs
          value={tab}
          onChange={setTab}
          items={[
            { value: 'product', label: t('产品交付记录') },
            { value: 'meta', label: t('Meta-DELIVER（Qoder 多 Agent 交接）') },
          ]}
        />
      </div>

      <div className="summary-scroll" style={{ marginTop: 4, maxHeight: 300 }}>
        {ledger.isLoading && <div className="small faint">{t('加载中…')}</div>}
        {ledger.isError && (
          <div className="callout danger" role="alert">{tServer((ledger.error as Error).message)}</div>
        )}
        {!ledger.isLoading && !ledger.isError && entries.length === 0 && (
          <div className="small faint">{t('暂无记录')}</div>
        )}
        {entries.slice(0, 8).map((entry) => (
          <div className="activity-item compact" key={entry.seq} data-testid={`ledger-entry-${entry.seq}`}>
            <span className="tag">#{entry.seq}</span>
            <div className="activity-lines">
              <div className="row wrap" style={{ gap: 6 }}>
                <b className="small">{t(EVENT_LABELS[entry.event_type] ?? entry.event_type)}</b>
                {entry.issue_key && <span className="issue-key small">{entry.issue_key}</span>}
              </div>
              <div className="tiny faint">
                {[entry.actor_name, fmtDateTime(entry.created_at), entryDetail(entry)].filter(Boolean).join(' · ')}
              </div>
            </div>
            <code className="tiny faint" title={entry.entry_hash}>
              {entry.entry_hash.slice(0, 8)}
            </code>
          </div>
        ))}
      </div>
    </div>
  )
}
