import '../deliveryLocales'
import { useQuery } from '@tanstack/react-query'
import { api, ApiError } from '../api'
import { t, tServer } from '../i18n'

export interface RateMetric {
  numerator: number
  denominator: number
  rate?: number | null
  details?: Record<string, number>
}

export interface GroupMetric {
  current: { numerator: number; denominator: number }
  history: { numerator: number; denominator: number }
  blocked_issue_keys: string[]
  historical: { blocked_events: number; resign_events: number }
}

export interface HandoffHours {
  numerator: number
  denominator: number
  hours: number | null
  details?: Record<string, { numerator: number; denominator: number; hours: number | null }>
}

export interface DeliveryMetrics {
  project_key: string
  work_mode: string
  cohort: string
  as_of: string
  visible_issue_count: number
  gate_blocks: GroupMetric & { details: Record<string, GroupMetric> }
  ai_adoption: RateMetric
  risk_resolution: RateMetric | null
  avg_handoff_hours: HandoffHours
}

export function formatRate(metric: Pick<RateMetric, 'numerator' | 'denominator' | 'rate'>): string {
  if (metric.rate != null) return `${Math.round(metric.rate * 100)}%`
  if (!metric.denominator) return '—'
  return `${Math.round((metric.numerator / metric.denominator) * 100)}%`
}

export function formatHours(metric: Pick<HandoffHours, 'hours' | 'denominator'>): string {
  if (metric.hours == null || !metric.denominator) return '—'
  return `${metric.hours.toFixed(1)} h`
}

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div
      className="summary-category-chip"
      style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 2, padding: '10px 12px' }}
    >
      <span className="tiny faint">{label}</span>
      <b className="summary-count-value" style={{ fontSize: 19, lineHeight: 1.15 }}>{value}</b>
      {hint && <span className="tiny faint">{hint}</span>}
    </div>
  )
}

export function DeliveryMetricsCard({ projectKey }: { projectKey: string }) {
  const query = useQuery({
    queryKey: ['delivery-metrics', projectKey],
    queryFn: () => api.get<DeliveryMetrics>(`/api/projects/${projectKey}/delivery-metrics`),
  })
  const forbidden = query.error instanceof ApiError && query.error.status === 403
  const data = forbidden ? undefined : query.data
  const ongoing = data?.work_mode === 'ongoing'

  return (
    <div className="card card-pad delivery-metrics-card" data-testid="metrics-card">
      <div className="row wrap" style={{ alignItems: 'flex-start' }}>
        <div style={{ minWidth: 0 }}>
          <h3 style={{ margin: '0 0 2px', fontSize: 15 }}>{t('交付效能指标')}</h3>
          <div className="small faint">
            {data ? t('统计口径：{cohort} · 更新于 {as_of}', { cohort: data.cohort, as_of: data.as_of.slice(0, 16).replace('T', ' ') }) : forbidden ? '' : t('加载中…')}
          </div>
        </div>
        <span className="spacer" />
        {data && <span className="pill">{t('{n} 个可见问题', { n: data.visible_issue_count })}</span>}
      </div>

      {query.isError && (
        <div className={forbidden ? 'callout danger' : 'small faint'} role="alert">
          {tServer((query.error as Error).message)}
        </div>
      )}
      {data && (
        <>
          <div className="summary-counts" style={{ marginTop: 10 }}>
            <Tile
              label={t('门禁拦截率')}
              value={formatRate(data.gate_blocks.history)}
              hint={t('当前受阻 {blocked} / {eligible} 项', {
                blocked: data.gate_blocks.current.numerator,
                eligible: data.gate_blocks.current.denominator,
              })}
            />
            <Tile
              label={t('AI 采纳率')}
              value={formatRate(data.ai_adoption)}
              hint={t('{done} / {total} 个 AI 操作被采纳', {
                done: data.ai_adoption.numerator,
                total: data.ai_adoption.denominator,
              })}
            />
            <Tile
              label={t('风险闭环率')}
              value={ongoing ? '—' : formatRate(data.risk_resolution ?? { numerator: 0, denominator: 0 })}
              hint={ongoing ? t('持续运维模式未启用交付基线风控') : t('已闭环 / 全部风险')}
            />
            <Tile
              label={t('平均交接耗时')}
              value={formatHours(data.avg_handoff_hours)}
              hint={t('基于 {n} 次完整交接', { n: data.avg_handoff_hours.denominator })}
            />
          </div>
          {ongoing && (
            <div className="callout" data-testid="metrics-ongoing" style={{ marginTop: 10 }}>
              {t('当前项目处于 ongoing（持续运维）模式，不启用交付基线风控，风险闭环率不参与评估。')}
            </div>
          )}
        </>
      )}
    </div>
  )
}
