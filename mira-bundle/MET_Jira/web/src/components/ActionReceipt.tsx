import '../deliveryLocales'
import { t, tServer } from '../i18n'
import type { AgentReceipt } from '../types'

export type ActionReceiptData = AgentReceipt
export type ReceiptTone = 'ready' | 'warning' | 'blocked'

export function receiptTone(receipt: ActionReceiptData): ReceiptTone {
  if (!receipt.can_confirm || receipt.status === 'blocked' || !receipt.gate_verdict.allowed) {
    return 'blocked'
  }
  if ((receipt.schedule_impact.slip_days ?? 0) > 0) {
    return 'warning'
  }
  return 'ready'
}

const CHANNELS: Record<string, string> = {
  in_app: '站内通知',
  email: '邮件',
}

function value(value: unknown): string {
  if (value === null || value === undefined || value === '') return t('空')
  return String(value)
}

function impact(receipt: ActionReceiptData): { text: string; tone: ReceiptTone } {
  const schedule = receipt.schedule_impact
  if (schedule.status === 'not_applicable') return { text: t('不适用'), tone: 'ready' }
  if (schedule.status !== 'comparable' || schedule.slip_days === null || schedule.slip_days === undefined) {
    return { text: t('暂无法估算'), tone: 'ready' }
  }
  if (schedule.slip_days === 0) return { text: t('无交期影响'), tone: 'ready' }
  if (schedule.slip_days > 0) {
    return { text: t('+{n} 天', { n: schedule.slip_days }), tone: 'warning' }
  }
  return { text: t('{n} 天', { n: schedule.slip_days }), tone: 'ready' }
}

function Shield({ tone }: { tone: ReceiptTone }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="20"
      height="20"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{ flex: 'none' }}
    >
      <path d="M12 2.8 20 6v5.5c0 4.8-3.4 8.2-8 9.7-4.6-1.5-8-4.9-8-9.7V6l8-3.2z" />
      {tone === 'blocked' ? (
        <path d="m8.8 8.8 6.4 6.4m0-6.4-6.4 6.4" />
      ) : (
        <path d="m8.4 12.2 2.4 2.4 4.8-5" />
      )}
    </svg>
  )
}

export function ActionReceipt({ receipt }: { receipt: ActionReceiptData }) {
  const tone = receiptTone(receipt)
  const blocked = tone === 'blocked'
  const schedule = impact(receipt)
  const fingerprint = receipt.world_fingerprint.slice(0, 8)
  return (
    <div
      className={`callout action-receipt ${blocked ? 'danger' : tone === 'warning' ? 'warning' : 'success'}`}
      data-testid="action-receipt"
    >
      <div className="row wrap">
        <b className="row" style={{ gap: 6, color: blocked ? 'var(--danger)' : tone === 'warning' ? 'var(--warning)' : 'var(--success)' }}>
          <Shield tone={tone} />
          {t('副作用预演回执')}
        </b>
        <span className="spacer" />
        <span className={`badge ${blocked ? 'danger' : tone === 'warning' ? 'warning' : 'success'}`}>
          {blocked ? t('已被门禁阻止') : tone === 'warning' ? t('确认前请复核') : t('可安全确认')}
        </span>
      </div>

      {receipt.field_diffs.length > 0 && (
        <div className="receipt-block">
          <div className="receipt-label">{t('将发生的字段变化')}</div>
          {receipt.field_diffs.map((row) => (
            <div className="receipt-diff" key={row.field} data-field={row.field}>
              <span>{tServer(row.label || row.field)}</span>
              <span className="faint" style={{ textDecoration: 'line-through' }}>{value(row.old)}</span>
              <span className="faint">→</span>
              <b className="receipt-diff-new">{value(row.new)}</b>
            </div>
          ))}
        </div>
      )}

      <div className="receipt-block">
        <div className="receipt-label">{t('门禁裁决')}</div>
        <div role={blocked ? 'alert' : undefined} className="row wrap">
          <b>{tServer(receipt.gate_verdict.reason) || receipt.gate_verdict.code}</b>
          <span className="tag">{receipt.gate_verdict.code}</span>
        </div>
        {receipt.gate_verdict.missing_items.length > 0 && (
          <div className="row wrap small" style={{ marginTop: 4 }}>
            <span className="faint">{t('缺少：')}</span>
            {receipt.gate_verdict.missing_items.map((field) => (
              <span className="tag" key={field}>{field}</span>
            ))}
          </div>
        )}
      </div>

      {receipt.planned_notifications.length > 0 && (
        <div className="receipt-block">
          <div className="receipt-label">{t('预计通知')}</div>
          {receipt.planned_notifications.map((row, index) => (
            <div className="receipt-notification" key={`${row.channel}-${row.summary}-${index}`}>
              <b>{row.recipient}</b>
              <span className="tag">{t(CHANNELS[row.channel] ?? row.channel)}</span>
              <span className="muted ellipsis">{row.summary}</span>
            </div>
          ))}
        </div>
      )}

      <div className="receipt-meta">
        <span>
          {t('交期影响')}{' '}
          <b className={schedule.tone === 'warning' ? 'warn-text' : undefined}>{schedule.text}</b>
          {receipt.schedule_impact.status === 'comparable' &&
            receipt.schedule_impact.target_before &&
            receipt.schedule_impact.target_after &&
            ` · ${receipt.schedule_impact.target_before} → ${receipt.schedule_impact.target_after}`}
          {receipt.schedule_impact.impacted_count !== null &&
            receipt.schedule_impact.impacted_count !== undefined &&
            ` · ${t('{n} 项受影响', { n: receipt.schedule_impact.impacted_count })}`}
        </span>
        <span data-testid="receipt-fingerprint" title={receipt.world_fingerprint}>
          {t('世界指纹')} <code>{fingerprint}</code>
        </span>
      </div>
    </div>
  )
}
