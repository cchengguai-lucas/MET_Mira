import { expect, test, type Page } from '@playwright/test'

const MOCK_PORT = Number(process.env.METJIRA_E2E_MOCK_PORT ?? 18821)
const MOCK_URL = `http://127.0.0.1:${MOCK_PORT}`
const MOCK_TOKEN = process.env.METJIRA_E2E_MOCK_TOKEN ?? 'mira-e2e-synthetic-token'

function day(offset: number) {
  return new Date(Date.now() + offset * 86_400_000).toISOString().slice(0, 10)
}

async function api(page: Page, method: string, path: string, data?: unknown) {
  const response = await page.request.fetch(path, { method, data })
  if (!response.ok()) {
    throw new Error(`${method} ${path} -> ${response.status()} ${await response.text()}`)
  }
  return response.json()
}

async function mockApi(page: Page, method: string, path: string, data?: unknown) {
  const response = await page.request.fetch(`${MOCK_URL}${path}`, {
    method,
    data,
    headers: { 'X-Api-Key': MOCK_TOKEN },
  })
  if (!response.ok()) {
    throw new Error(`mock ${method} ${path} -> ${response.status()} ${await response.text()}`)
  }
  return response.json()
}

test('signer reminder leads to scheme sign-off and a gated development advance', async ({ page }, testInfo) => {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => { if (message.type() === 'error') errors.push(message.text()) })
  page.on('response', (response) => { if (response.status() >= 500) errors.push(`${response.status()} ${response.url()}`) })
  await api(page, 'POST', '/api/auth/login', { username: 'admin', password: 'admin-pass' })
  const key = `SGN${Date.now().toString().slice(-6)}`
  const signer = await api(page, 'POST', '/api/admin/users', {
    username: `signer-${key}`, display_name: '合成软件签核人员', password: 'signer-pass',
  })
  await api(page, 'POST', '/api/projects', {
    key, name: `[E2E] 提醒与签核 ${key}`, profile: 'electrical', work_mode: 'delivery',
    visibility: 'members', plan_start_date: day(0), target_date: day(20),
  })
  await api(page, 'POST', `/api/projects/${key}/members`, { user_id: signer.id, role: 'member' })
  const me = (await api(page, 'GET', '/api/auth/me')).user.id
  const created = await api(page, 'POST', '/api/issues', {
    project: key, type: 'requirement', title: '[E2E] 等待软件签核', description: '仅使用合成测试数据。',
    assignee_id: me, due_date: day(9), involves_software: true, software_owner_id: signer.id,
    software_jira_key: 'SWJIRA-2048', update_scope: ['合成接口'], verify_method: '本地合成验证',
  })
  const issueKey = created.key as string
  const project = await api(page, 'GET', `/api/projects/${key}`)
  const schemeStatus = project.statuses.find((row: { name: string }) => row.name === '方案讨论').id
  await api(page, 'PATCH', `/api/issues/${issueKey}`, { status_id: schemeStatus })
  await api(page, 'PATCH', `/api/issues/${issueKey}`, { scheme_note: '合成接口与验收步骤。' })
  await api(page, 'PATCH', `/api/issues/${issueKey}`, { scheme_action: 'submit' })
  await api(page, 'PATCH', `/api/issues/${issueKey}`, { electrical_scheme_ok: true, process_scheme_ok: true })
  await page.goto(`/issues/${issueKey}`)
  const panel = page.getByTestId('delivery-loop')
  const todo = panel.getByRole('region', { name: '当前阶段待办' })
  const focus = panel.getByRole('region', { name: '阶段详情' })
  const reminder = todo.getByTestId('delivery-advance-stage_2_scheme')
  const waiting = todo.getByRole('status')
  await expect(todo).toContainText('方案会签')
  await expect(todo).toContainText('等待签核')
  await expect(focus.getByRole('button')).toHaveCount(0)
  await panel.getByTestId('delivery-stage-stage_3_software_handoff').click()
  await expect(focus).toContainText('软件联调与转测')
  await expect(todo.getByRole('button', { name: '前往方案确认' })).toBeEnabled()
  await expect(reminder).toBeEnabled()
  await reminder.click()
  await expect(panel.getByTestId('action-receipt')).toContainText('可安全确认')
  await expect(waiting).toHaveCount(0)
  await panel.getByRole('button', { name: '确认发送提醒' }).click()
  await expect(waiting).toContainText('已提醒缺签人员，等待签核。')
  await panel.getByTestId('delivery-stage-stage_3_software_handoff').click()
  await expect(focus).toContainText('软件联调与转测')
  await expect(focus.getByRole('button')).toHaveCount(0)
  await expect(waiting).toContainText('已提醒缺签人员，等待签核。')
  await reminder.click()
  await expect(waiting).toContainText('已提醒缺签人员，等待签核。')
  await expect(panel.getByTestId('delivery-preview')).toHaveCount(0)
  await expect(panel.getByTestId('delivery-confirm')).toHaveCount(0)
  expect((await api(page, 'GET', `/api/issues/${issueKey}`)).status.name).toBe('方案讨论')
  const screenshot = testInfo.outputPath('reminder-waiting-desktop.png')
  await panel.screenshot({ path: screenshot })
  await testInfo.attach('reminder-waiting-desktop', { path: screenshot, contentType: 'image/png' })
  await page.setViewportSize({ width: 390, height: 844 })
  const mobile = testInfo.outputPath('reminder-waiting-mobile.png')
  await panel.screenshot({ path: mobile })
  await testInfo.attach('reminder-waiting-mobile', { path: mobile, contentType: 'image/png' })
  await page.setViewportSize({ width: 1280, height: 720 })
  await panel.getByRole('button', { name: '前往方案确认' }).click()
  const target = page.locator('.issue-main [data-section="scheme-confirmation"]')
  await expect(target).toBeFocused()
  await expect(target).toBeInViewport()
  await expect(target.locator('.fv[data-field="software_scheme_ok"]').getByRole('button', { name: '是', exact: true })).toBeEnabled()
  await page.goto(`/issues/${issueKey}?issue=${issueKey}`)
  const overlay = page.getByRole('dialog')
  await overlay.getByRole('button', { name: '前往方案确认' }).click()
  await expect(overlay.locator('[data-section="scheme-confirmation"]')).toBeFocused()
  await page.goto(`/issues/${issueKey}`)
  await api(page, 'POST', '/api/auth/login', { username: `signer-${key}`, password: 'signer-pass' })
  await page.reload()
  await panel.getByRole('button', { name: '前往方案确认' }).click()
  await expect(target.locator('.fv[data-field="electrical_scheme_ok"]').getByRole('button', { name: '是', exact: true })).toBeDisabled()
  await target.locator('.fv[data-field="software_scheme_ok"]').getByRole('button', { name: '是', exact: true }).click()
  await expect(target.locator('.fv[data-field="software_scheme_ok"] span[title="合成软件签核人员"]:not(.avatar)')).toBeVisible()
  await api(page, 'POST', '/api/auth/login', { username: 'admin', password: 'admin-pass' })
  await page.reload()
  await expect(panel).toContainText('会签与必填项已齐备，可预检并推进至研发中。')
  await reminder.click()
  await expect(panel.getByTestId('action-receipt')).toContainText('可安全确认')
  await panel.getByTestId('delivery-confirm').click()
  await expect(panel.getByTestId('delivery-stage-stage_3_software_handoff')).toHaveAttribute('aria-pressed', 'true')
  expect((await api(page, 'GET', `/api/issues/${issueKey}`)).status.name).toBe('研发中')
  expect(errors, errors.join('\n')).toEqual([])
})

test('delivery loop: red receipt, authorized sync, green handoff and ledger', async ({ page }, testInfo) => {
  test.setTimeout(120_000)
  const consoleErrors: string[] = []
  const serverErrors: string[] = []
  page.on('console', (message) => {
    if (message.type() === 'error' && !message.text().startsWith('Failed to load resource')) {
      consoleErrors.push(message.text())
    }
  })
  page.on('pageerror', (error) => consoleErrors.push(error.message))
  page.on('response', (response) => {
    if (response.status() >= 500) serverErrors.push(`${response.status()} ${response.url()}`)
  })

  await page.goto('/login')
  await page.locator('input[autocomplete="username"]').fill('admin')
  await page.locator('input[type="password"]').fill('admin-pass')
  await page.getByRole('button', { name: /登录|Sign in/ }).click()
  await expect(page.locator('.page-header').first()).toBeVisible()

  const key = `DLV${Date.now().toString().slice(-6)}`
  await api(page, 'POST', '/api/projects', {
    key,
    name: `交付闭环 ${key}`,
    profile: 'electrical',
    work_mode: 'delivery',
    visibility: 'members',
    plan_start_date: day(0),
    target_date: day(20),
  })
  const project = await api(page, 'GET', `/api/projects/${key}`)
  const statuses = Object.fromEntries(
    (project.statuses as { name: string; id: number }[]).map((row) => [row.name, row.id]),
  )
  const me = (await api(page, 'GET', '/api/auth/me')).user.id as number
  const created = await api(page, 'POST', '/api/issues', {
    project: key,
    type: 'requirement',
    title: '[E2E] 软件联调交接',
    description: '本地合成交付链路，不含企业数据。',
    due_date: day(9),
    assignee_id: me,
    tester_id: me,
    involves_software: true,
    software_jira_key: 'SWJIRA-2048',
    software_owner_id: me,
    update_scope: ['合成联调接口'],
    verify_method: '本地合成上机验证',
  })
  const issueKey = created.key as string

  await api(page, 'PATCH', `/api/issues/${issueKey}`, { status_id: statuses['方案讨论'] })
  await api(page, 'PATCH', `/api/issues/${issueKey}`, {
    scheme_note: '合成接口保留现有数据映射和本地联调步骤。',
  })
  await api(page, 'PATCH', `/api/issues/${issueKey}`, { scheme_action: 'submit' })
  await api(page, 'PATCH', `/api/issues/${issueKey}`, {
    electrical_scheme_ok: true,
    process_scheme_ok: true,
    software_scheme_ok: true,
  })
  await api(page, 'PATCH', `/api/issues/${issueKey}`, { status_id: statuses['研发中'] })

  const mock = await mockApi(page, 'GET', '/api/mock/issues')
  const row = mock.issues.find((item: { key: string }) => item.key === 'SWJIRA-2048')
  await mockApi(page, 'POST', '/api/mock/issues/SWJIRA-2048', {
    status: '待上机验证',
    expected_version: row.version,
    expected_generation: row.generation,
  })
  await api(page, 'POST', `/api/issues/${issueKey}/software-jira/refresh`)
  await api(page, 'PATCH', `/api/issues/${issueKey}`, { status_id: statuses['开发完成'] })

  await page.goto(`/issues/${issueKey}`)
  const panel = page.getByTestId('delivery-loop')
  await expect(panel).toBeVisible()
  const handoffStage = page.getByTestId('delivery-stage-stage_3_software_handoff')
  await expect(handoffStage).toContainText('受阻')
  await expect(handoffStage).toHaveAttribute('aria-pressed', 'true')
  const focus = panel.getByRole('region', { name: '阶段详情' })
  const loop = await api(page, 'GET', `/api/issues/${issueKey}/delivery-loop`)
  const handoff = loop.stages.find((stage: { id: string }) => stage.id === 'stage_3_software_handoff')
  for (const evidence of handoff.evidence) {
    await expect(focus.getByText(evidence, { exact: true })).toBeVisible()
  }
  const todo = panel.getByRole('region', { name: '当前阶段待办' })
  await expect(todo.getByTestId('delivery-advance-stage_3_software_handoff')).toBeEnabled()
  await expect(focus.getByRole('button')).toHaveCount(0)
  expect(await panel.evaluate((node) => {
    const cards = node.querySelector('.delivery-stages')
    const actions = node.querySelector('[data-testid="delivery-todo"]')
    const details = node.querySelector('[aria-label="阶段详情"]')
    return cards?.nextElementSibling === actions && actions?.nextElementSibling === details
  })).toBe(true)
  await expect(page.getByTestId('delivery-preview')).toHaveCount(0)
  const stepperHeight = await panel.locator('.delivery-stages').evaluate((node) => node.getBoundingClientRect().height)
  const intakeStage = panel.getByTestId('delivery-stage-stage_1_intake')
  await intakeStage.focus()
  await page.keyboard.press('Enter')
  await expect(intakeStage).toHaveAttribute('aria-pressed', 'true')
  await expect(handoffStage).toHaveAttribute('aria-pressed', 'false')
  await expect(focus).toContainText('需求起草与分诊')
  await expect(focus.getByRole('button')).toHaveCount(0)
  await expect(todo.getByTestId('delivery-advance-stage_3_software_handoff')).toBeEnabled()
  expect(await panel.locator('.delivery-stages').evaluate((node) => node.getBoundingClientRect().height)).toBe(stepperHeight)
  await handoffStage.click()
  for (const evidence of handoff.evidence) {
    await expect(focus.getByText(evidence, { exact: true })).toBeVisible()
  }
  for (const stage of loop.stages) {
    const title = panel.getByTestId(`delivery-stage-${stage.id}`).locator('b')
    await expect(title).toHaveText(stage.title)
    expect(await title.evaluate((node) => getComputedStyle(node).textOverflow)).not.toBe('ellipsis')
  }
  const historyBar = panel.getByTestId('delivery-history-bar')
  await expect(historyBar).toContainText(`最近交接：${loop.recent_handoffs[0].message}`)
  await expect(panel.getByTestId('delivery-history-list')).toHaveCount(0)
  const historyToggle = historyBar.getByRole('button', { name: /展开全部|收起交接记录/ })
  await expect(historyToggle).toHaveAttribute('aria-expanded', 'false')
  await historyToggle.click()
  await expect(historyToggle).toHaveText('收起交接记录')
  await expect(panel.getByTestId('delivery-history-list')).toBeVisible()
  await historyToggle.click()
  await expect(historyToggle).toHaveAttribute('aria-expanded', 'false')
  await expect(panel.getByTestId('delivery-history-list')).toHaveCount(0)

  const desktopScreenshot = testInfo.outputPath('delivery-stepper-desktop.png')
  await panel.screenshot({ path: desktopScreenshot })
  await testInfo.attach('delivery-stepper-desktop', { path: desktopScreenshot, contentType: 'image/png' })
  await page.setViewportSize({ width: 390, height: 844 })
  const stepPositions = await panel.locator('.delivery-stages > button').evaluateAll((nodes) =>
    nodes.map((node) => ({ x: node.getBoundingClientRect().x, y: node.getBoundingClientRect().y })),
  )
  expect(stepPositions).toHaveLength(4)
  expect(stepPositions[0].y).toBe(stepPositions[1].y)
  expect(stepPositions[2].y).toBe(stepPositions[3].y)
  expect(stepPositions[2].y).toBeGreaterThan(stepPositions[0].y)
  for (const evidence of handoff.evidence) {
    await expect(focus.getByText(evidence, { exact: true })).toBeVisible()
  }
  expect(await historyBar.locator('span').first().evaluate((node) => getComputedStyle(node).whiteSpace)).toBe('nowrap')
  const mobileScreenshot = testInfo.outputPath('delivery-stepper-mobile.png')
  await panel.screenshot({ path: mobileScreenshot })
  await testInfo.attach('delivery-stepper-mobile', { path: mobileScreenshot, contentType: 'image/png' })
  await page.setViewportSize({ width: 1280, height: 720 })

  await page.getByTestId('delivery-advance-stage_3_software_handoff').click()
  const preview = page.getByTestId('delivery-preview')
  await expect(preview).toBeVisible()
  await expect(preview).toBeFocused()
  await expect(preview).toContainText('已被门禁阻止')
  await expect(preview).toContainText('TEST_FIELDS_REQUIRED')
  await expect(preview).toContainText('verify_criteria')
  await expect(page.getByTestId('delivery-confirm')).toBeDisabled()

  // A fresh ready snapshot gives the authorized partial sync; standards are
  // still missing so the status must not move.
  const fresh = await mockApi(page, 'GET', '/api/mock/issues')
  const freshRow = fresh.issues.find((item: { key: string }) => item.key === 'SWJIRA-2048')
  await mockApi(page, 'POST', '/api/mock/issues/SWJIRA-2048', {
    due_date: day(12),
    expected_version: freshRow.version,
    expected_generation: freshRow.generation,
  })

  await page.getByTestId('delivery-advance-stage_3_software_handoff').click()
  await expect(preview).toContainText('可安全确认')
  await expect(preview).toContainText('请补齐测试资料')
  const syncConfirm = page.getByTestId('delivery-confirm')
  await expect(syncConfirm).toBeEnabled()
  await syncConfirm.click()
  await expect(page.getByText('仅同步软件快照，未转测').first()).toBeVisible()

  const synced = await api(page, 'GET', `/api/issues/${issueKey}`)
  expect(synced.status.name).toBe('开发完成')
  expect(synced.software_ready).toBe(true)

  // Snapshot is now synced; with standards still missing the only intent is a
  // red receipt and the status must not move.
  await page.getByTestId('delivery-advance-stage_3_software_handoff').click()
  await expect(preview).toContainText('已被门禁阻止')
  await expect(preview).toContainText('TEST_FIELDS_REQUIRED')
  await expect(preview).toContainText('verify_criteria')
  await expect(page.getByTestId('delivery-confirm')).toBeDisabled()

  await api(page, 'PATCH', `/api/issues/${issueKey}`, { verify_criteria: '上机结果稳定' })
  await page.reload()
  await expect(page.getByTestId('delivery-loop')).toBeVisible()
  await page.getByTestId('delivery-advance-stage_3_software_handoff').click()
  await expect(page.getByTestId('delivery-preview')).toContainText('可安全确认')
  await page.getByTestId('delivery-confirm').click()
  await expect(page.getByText('交接已执行，证据链已记录。').first()).toBeVisible()

  const moved = await api(page, 'GET', `/api/issues/${issueKey}`)
  expect(moved.status.name).toBe('测试中')
  await expect(page.getByTestId('delivery-stage-stage_3_software_handoff')).toContainText('已完成')
  await expect(panel.getByTestId('delivery-stage-stage_4_schedule_risk')).toHaveAttribute('aria-pressed', 'true')
  await historyToggle.click()
  await expect(panel.getByTestId('delivery-history-list')).toContainText('状态已流转')
  await historyToggle.click()

  await page.goto(`/projects/${key}/summary`)
  await expect(page.getByTestId('metrics-card')).toBeVisible()
  await expect(page.getByTestId('metrics-card')).toContainText('交付效能指标')
  await page.getByTestId('ledger-verify').click()
  await expect(page.getByTestId('ledger-shield')).toBeVisible()
  await expect(page.getByTestId('ledger-shield')).toContainText('证据链校验通过')
  await expect(page.locator('[data-testid^="ledger-entry-"]').first()).toBeVisible()

  await page.locator('a[href*="timeline?cascade=1"]').click()
  await expect(page).toHaveURL(new RegExp(`/projects/${key}/timeline\\?cascade=1`))
  await expect(page.getByText('进度链改期建议').first()).toBeVisible()

  expect(serverErrors, serverErrors.join('\n')).toEqual([])
  expect(consoleErrors, consoleErrors.join('\n')).toEqual([])
})
