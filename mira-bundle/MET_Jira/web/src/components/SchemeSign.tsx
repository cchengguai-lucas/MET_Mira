import '../deliveryLocales'
import { useEffect } from 'react'
import caveatWoff2 from '@fontsource/caveat/files/caveat-latin-600-normal.woff2?url'
import { t, tServer } from '../i18n'
import type { UserBrief } from '../types'
import { Avatar } from './ui'

let injected = false

function ensureSignatureFont() {
  if (injected || typeof document === 'undefined') return
  injected = true
  const style = document.createElement('style')
  style.textContent = `@font-face{font-family:'Scheme Sign';font-style:normal;font-weight:600;font-display:swap;src:url(${JSON.stringify(caveatWoff2)}) format('woff2')}`
  document.head.appendChild(style)
}

export function englishSignature(user: UserBrief): string {
  const display = user.display_name.trim()
  if (/^[A-Za-z][A-Za-z .'-]*$/.test(display)) return display
  const source = user.username.includes('@') ? user.username.split('@')[0] : user.username
  const parts = source.split(/[._\-\s]+/).filter(Boolean)
  if (parts.length && parts.every((part) => /^[A-Za-z]/.test(part))) {
    return parts.map((part) => part.charAt(0).toUpperCase() + part.slice(1).toLowerCase()).join(' ')
  }
  return display || source
}

export interface SchemeReview {
  changed: boolean
  kind: string
  reason: string
  affected_domains: string[]
  interface_changes: string[]
}

export interface SchemeConflict {
  field: string
  summary: string
  values?: (string | number)[]
}

function conflictSummary(conflict: SchemeConflict): string {
  const values = conflict.values ?? []
  if (values.length === 2 && conflict.field !== '通信参数') {
    return t('同时出现 {a} 与 {b}', { a: values[0], b: values[1] })
  }
  if (values.length >= 2 && conflict.field === '通信参数') {
    return t('同时出现 {rates} 波特率', { rates: values.join(' / ') })
  }
  return tServer(conflict.summary)
}

const DOMAIN_LABELS: Record<string, string> = {
  electrical: '电气',
  process: '工艺',
  software: '软件',
}

export function SchemeReviewNotice({ review }: { review: SchemeReview | null | undefined }) {
  if (!review?.changed || review.kind === 'wording') return null
  return (
    <div className="callout" data-testid="scheme-review-domains" style={{ gridColumn: '1 / -1' }}>
      <div className="row wrap">
        <b>{t('重点复核提示')}</b>
        <span className={`badge ${review.kind === 'failed' ? 'danger' : 'accent'}`}>
          {review.kind === 'failed' ? t('需重新签核') : t('方案已变更')}
        </span>
      </div>
      <div className="small muted" style={{ marginTop: 2 }}>{tServer(review.reason)}</div>
      {review.affected_domains.length > 0 && (
        <div className="row wrap" style={{ marginTop: 6 }}>
          {review.affected_domains.map((domain) => (
            <span className={`badge ${domain === 'electrical' ? 'accent' : domain === 'software' ? 'success' : ''}`} key={domain}>
              {t(DOMAIN_LABELS[domain] ?? domain)}
            </span>
          ))}
          <span className="tiny faint">{t('受影响专业域')}</span>
        </div>
      )}
      {review.interface_changes.length > 0 && (
        <div style={{ marginTop: 6 }}>
          <div className="tiny faint">{t('接口变更要点')}</div>
          <ul className="small" style={{ margin: '2px 0 0', paddingLeft: 18 }}>
            {review.interface_changes.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export function SchemeConflictNotice({ conflicts }: { conflicts: SchemeConflict[] | null | undefined }) {
  if (!conflicts?.length) return null
  return (
    <div className="callout danger" data-testid="scheme-conflict" role="alert" style={{ gridColumn: '1 / -1' }}>
      <div className="row wrap">
        <span aria-hidden="true">!</span>
        <b>{t('方案说明存在互相矛盾的接口描述，已阻止发起会签')}</b>
      </div>
      <p className="small" style={{ margin: '4px 0' }}>{t('请先修正下列冲突，再重新发起会签。')}</p>
      {conflicts.map((conflict) => (
        <div className="row wrap small" key={`${conflict.field}-${conflict.summary}`} style={{ marginTop: 4 }}>
          <span className="tag">{tServer(conflict.field)}</span>
          <span>{conflictSummary(conflict)}</span>
          {conflict.values?.map((item) => <code key={String(item)}>{String(item)}</code>)}
        </div>
      ))}
    </div>
  )
}

export function SchemeSign({ user, size = 22 }: { user: UserBrief; size?: number }) {
  useEffect(() => { ensureSignatureFont() }, [])
  return (
    <span title={user.display_name} style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
      <Avatar user={user} size={size} />
      <span style={{
        fontFamily: '"Scheme Sign", Caveat, "Segoe Script", "Apple Chancery", cursive',
        fontSize: size, fontWeight: 600, lineHeight: 1, color: 'var(--text)',
      }}>{englishSignature(user)}</span>
    </span>
  )
}
