import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api } from '../api'
import { Segmented, Spinner } from '../components/ui'
import { useApp } from '../context'
import { t, tServer } from '../i18n'

type ProviderId = 'ollama' | 'gemini' | 'openai'

interface ProviderPreset {
  base_url: string
  model: string
  models: string[]
  has_api_key: boolean
  api_key_preview: string
}

interface LlmSettingsResponse {
  enabled: boolean
  provider: 'auto' | ProviderId
  resolved_provider: ProviderId
  base_url: string
  model: string
  timeout: number
  has_api_key: boolean
  api_key_preview: string
  source: 'override' | 'env'
  ollama_models: string[]
  presets: Record<ProviderId, ProviderPreset>
}

interface LlmProbeResponse {
  enabled: boolean
  reachable: boolean
  tool_mode: string
  provider?: ProviderId
  model: string
  base_url?: string
  latency_ms?: number
  error?: string
}

const PROVIDER_LABELS: Record<ProviderId, string> = {
  ollama: '本地 Ollama',
  gemini: 'Google Gemini',
  openai: 'OpenAI 兼容',
}

export function LlmSettings() {
  const { user, toast } = useApp()
  const client = useQueryClient()

  const settingsQ = useQuery({
    queryKey: ['admin-llm-settings'],
    queryFn: () => api.get<LlmSettingsResponse>('/api/admin/llm'),
    enabled: user.is_admin,
  })
  const statusQ = useQuery({
    queryKey: ['agent-status-force'],
    queryFn: () => api.get<LlmProbeResponse>('/api/agent/status?force=true'),
    enabled: user.is_admin,
  })

  const [enabled, setEnabled] = useState(true)
  const [provider, setProvider] = useState<ProviderId>('ollama')
  const [baseUrl, setBaseUrl] = useState('')
  const [model, setModel] = useState('')
  const [timeout, setTimeoutVal] = useState(90)
  const [apiKey, setApiKey] = useState('')
  const [clearApiKey, setClearApiKey] = useState(false)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [resetting, setResetting] = useState(false)
  const [testResult, setTestResult] = useState<LlmProbeResponse | null>(null)
  const [initialized, setInitialized] = useState(false)

  useEffect(() => {
    const data = settingsQ.data
    if (!data || initialized) return
    setEnabled(data.enabled)
    setProvider(data.resolved_provider)
    setBaseUrl(data.base_url)
    setModel(data.model)
    setTimeoutVal(data.timeout)
    setApiKey('')
    setClearApiKey(false)
    setInitialized(true)
  }, [settingsQ.data, initialized])

  if (!user.is_admin) {
    return (
      <div className="card card-pad settings-panel">
        <h2>{t('LLM 模型设置')}</h2>
        <div className="callout">{t('仅系统管理员可配置 LLM 模型。')}</div>
      </div>
    )
  }

  const data = settingsQ.data
  const activePreset = data?.presets[provider]
  const providerHasSavedKey = activePreset?.has_api_key ?? false
  const providerKeyPreview = activePreset?.api_key_preview ?? ''
  const quickModels = activePreset?.models ?? []

  const syncFromResponse = (next: LlmSettingsResponse) => {
    client.setQueryData(['admin-llm-settings'], next)
    setEnabled(next.enabled)
    setProvider(next.resolved_provider)
    setBaseUrl(next.base_url)
    setModel(next.model)
    setTimeoutVal(next.timeout)
    setApiKey('')
    setClearApiKey(false)
  }

  const handleProviderChange = (next: ProviderId) => {
    setProvider(next)
    setApiKey('')
    setClearApiKey(false)
    setTestResult(null)
    const preset = data?.presets[next]
    if (preset) {
      setBaseUrl(preset.base_url)
      setModel(preset.model)
    }
  }

  const buildPayload = () => ({
    enabled,
    provider,
    base_url: baseUrl.trim(),
    model: model.trim(),
    timeout: Math.max(5, Math.min(600, Number(timeout) || 90)),
    ...(apiKey.trim() ? { api_key: apiKey.trim() } : {}),
    clear_api_key: clearApiKey,
  })

  const refreshAgentStatus = () => {
    client.invalidateQueries({ queryKey: ['agent-status'] })
    client.invalidateQueries({ queryKey: ['agent-status-force'] })
    statusQ.refetch()
  }

  const handleTest = async () => {
    setTesting(true)
    setTestResult(null)
    try {
      const res = await api.post<LlmProbeResponse>('/api/admin/llm/test', buildPayload())
      setTestResult(res)
      if (res.reachable) {
        toast(t('连接成功'), 'success')
      } else {
        toast(t('连接失败'), 'error')
      }
    } catch (err) {
      toast(tServer((err as Error).message), 'error')
    } finally {
      setTesting(false)
    }
  }

  const handleSave = async () => {
    setSaving(true)
    try {
      const next = await api.put<LlmSettingsResponse>('/api/admin/llm', buildPayload())
      syncFromResponse(next)
      setTestResult(null)
      refreshAgentStatus()
      toast(t('已保存'), 'success')
    } catch (err) {
      toast(tServer((err as Error).message), 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleReset = async () => {
    setResetting(true)
    try {
      const next = await api.del<LlmSettingsResponse>('/api/admin/llm')
      syncFromResponse(next)
      setTestResult(null)
      refreshAgentStatus()
      toast(t('恢复默认'), 'success')
    } catch (err) {
      toast(tServer((err as Error).message), 'error')
    } finally {
      setResetting(false)
    }
  }

  const s = statusQ.data

  return (
    <div className="card card-pad settings-panel">
      <h2>{t('LLM 模型设置')}</h2>
      <p className="settings-lead">
        {t('支持 Ollama、Gemini 与 OpenAI 兼容模型，按提供方自动适配。')}
      </p>

      {settingsQ.isLoading ? (
        <div className="row" style={{ padding: '16px 0' }}>
          <Spinner />
        </div>
      ) : (
        <>
          <div className="callout" style={{ marginBottom: 16 }}>
            <div className="row" style={{ gap: 10, flexWrap: 'wrap' }}>
              <span className="ai-orb" />
              <div>
                <b>
                  {data ? t(PROVIDER_LABELS[data.resolved_provider]) : 'LLM'}
                  {' · '}
                  {s?.model ?? data?.model ?? '—'}
                </b>
                <div className="tiny muted mono">{s?.base_url ?? data?.base_url}</div>
              </div>
              <span className="spacer" />
              {statusQ.isFetching ? (
                <Spinner />
              ) : s?.reachable ? (
                <span className="ok-text small">
                  ●{' '}
                  {t('在线 · {mode}', {
                    mode: s.tool_mode === 'native' ? t('原生工具调用') : t('JSON 工具协议'),
                  })}
                </span>
              ) : (
                <span className="err-text small">
                  ●{' '}
                  {s?.enabled
                    ? t('不可达：{error}', { error: tServer(s.error) })
                    : t('未启用')}
                </span>
              )}
              <button className="btn sm" type="button" onClick={() => statusQ.refetch()}>
                {t('重新检测')}
              </button>
            </div>
          </div>

          <section className="settings-block">
            <label className="checkbox">
              <input
                type="checkbox"
                checked={enabled}
                onChange={(e) => setEnabled(e.target.checked)}
              />
              {t('启用 AI 助手与智能分析')}
            </label>
          </section>

          <div className={enabled ? '' : 'settings-sub disabled'}>
            <section className="settings-block">
              <h3>{t('模型提供方')}</h3>
              <Segmented
                value={provider}
                disabled={!enabled}
                onChange={(v) => handleProviderChange(v as ProviderId)}
                items={[
                  { value: 'ollama', label: t('本地 Ollama') },
                  { value: 'gemini', label: t('Google Gemini') },
                  { value: 'openai', label: t('OpenAI 兼容') },
                ]}
              />
              <p className="tiny muted" style={{ marginTop: 6 }}>
                {provider === 'ollama' && t('本地离线运行，无需 API Key。')}
                {provider === 'gemini' && t('自动适配 Gemini 地址与模型前缀，需 API Key。')}
                {provider === 'openai' && t('支持 DeepSeek、百炼、vLLM 等兼容接口。')}
              </p>
            </section>

            <section className="settings-block">
              <h3>{t('模型名称')}</h3>
              <input
                className="input"
                disabled={!enabled}
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder={
                  provider === 'gemini'
                    ? 'gemini-2.5-flash'
                    : provider === 'ollama'
                      ? 'qwen2.5:14b'
                      : 'deepseek-chat'
                }
              />
              {quickModels.length > 0 && (
                <div className="row" style={{ gap: 6, flexWrap: 'wrap', marginTop: 8 }}>
                  <span className="tiny muted">
                    {provider === 'ollama' && (data?.ollama_models.length ?? 0) > 0
                      ? t('本机已拉取：')
                      : t('推荐模型：')}
                  </span>
                  {quickModels.map((item) => (
                    <button
                      key={item}
                      type="button"
                      disabled={!enabled}
                      className={`btn sm${model === item ? ' primary' : ' ghost'}`}
                      onClick={() => setModel(item)}
                    >
                      {item}
                    </button>
                  ))}
                </div>
              )}
            </section>

            <section className="settings-block">
              <h3>{t('接口地址（Base URL）')}</h3>
              <input
                className="input mono"
                disabled={!enabled}
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder={
                  provider === 'gemini'
                    ? 'https://generativelanguage.googleapis.com/v1beta/openai'
                    : provider === 'ollama'
                      ? 'http://127.0.0.1:11434/v1'
                      : 'https://api.deepseek.com/v1'
                }
              />
              {provider === 'gemini' && (
                <p className="tiny muted" style={{ marginTop: 6 }}>
                  {t('支持官方或代理地址，自动适配 /v1beta/openai。')}
                </p>
              )}
            </section>

            <section className="settings-block">
              <h3>
                {t('API Key')}
                {provider === 'ollama' && (
                  <span className="settings-h3-hint">{t('本地 Ollama 通常留空即可')}</span>
                )}
              </h3>
              <input
                className="input mono"
                type="password"
                autoComplete="new-password"
                disabled={!enabled}
                value={apiKey}
                onChange={(e) => {
                  setApiKey(e.target.value)
                  if (e.target.value) setClearApiKey(false)
                }}
                placeholder={
                  providerHasSavedKey && !clearApiKey
                    ? t('已保存（{preview}），留空不变', {
                        preview: providerKeyPreview,
                      })
                    : provider === 'gemini'
                      ? 'AIza...'
                      : 'sk-...'
                }
              />
              {providerHasSavedKey && (
                <div className="row" style={{ marginTop: 6, gap: 8 }}>
                  <span className="tiny muted">
                    {clearApiKey
                      ? t('保存后清除密钥')
                      : t('已保存（{preview}），按提供方独立存储。', {
                          preview: providerKeyPreview,
                        })}
                  </span>
                  <button
                    type="button"
                    className="btn ghost sm"
                    disabled={!enabled}
                    onClick={() => {
                      setClearApiKey((v) => !v)
                      setApiKey('')
                    }}
                  >
                    {clearApiKey ? t('撤销') : t('清除密钥')}
                  </button>
                </div>
              )}
            </section>

            <section className="settings-block">
              <h3>{t('请求超时（秒）')}</h3>
              <input
                className="input w-mid"
                type="number"
                min={5}
                max={600}
                disabled={!enabled}
                value={timeout}
                onChange={(e) => setTimeoutVal(Number(e.target.value))}
              />
            </section>
          </div>

          {testResult && (
            <div className="callout" style={{ marginTop: 12 }}>
              {testResult.reachable ? (
                <span className="ok-text small">
                  ●{' '}
                  {t('连接成功 · {model} · {mode} · {ms}ms', {
                    model: testResult.model,
                    mode:
                      testResult.tool_mode === 'native'
                        ? t('原生工具调用')
                        : t('JSON 工具协议'),
                    ms: testResult.latency_ms ?? 0,
                  })}
                </span>
              ) : (
                <span className="err-text small">
                  ● {t('连接失败：{error}', { error: tServer(testResult.error) })}
                </span>
              )}
            </div>
          )}

          <div className="row" style={{ marginTop: 16, gap: 8, flexWrap: 'wrap' }}>
            <button
              className="btn primary"
              type="button"
              disabled={saving}
              onClick={handleSave}
            >
              {saving ? t('保存中…') : t('保存')}
            </button>
            <button
              className="btn"
              type="button"
              disabled={testing || !enabled}
              onClick={handleTest}
            >
              {testing ? t('测试中…') : t('测试连接')}
            </button>
            {data?.source === 'override' && (
              <button
                className="btn ghost"
                type="button"
                disabled={resetting}
                onClick={handleReset}
              >
                {t('恢复默认')}
              </button>
            )}
          </div>
        </>
      )}
    </div>
  )
}
