// 在临时服务上使用独立浏览器上下文，记录页面、尺寸和业务操作，不记录请求头与表单密码。
const fs = require('node:fs'),
  path = require('node:path')
const { chromium } = require('playwright')
const output = path.resolve(process.env.QA_OUT || path.join(__dirname, 'results'))
const url = 'http://127.0.0.1:' + Number(process.argv[2])
fs.mkdirSync(path.join(output, 'screens'), { recursive: true })
const report = { pages: {}, checks: {}, requests: [], errors: [] }
const save = () =>
  fs.writeFileSync(path.join(output, 'browser.json'), JSON.stringify(report, null, 2))
function record(id, data) {
  report.checks[id] = data
  console.log(id, JSON.stringify(data).slice(0, 220))
  save()
}
function el(page, name) {
  return page.locator('[data-test="' + name + '"]')
}
const by = (page, name) => page.getByRole('button', { name, exact: true })
async function settle(p, ms = 330) {
  await p.waitForTimeout(ms)
}
async function capture(p, n, where = 'top', pause = 350) {
  if (where === 'top') await p.evaluate(() => scrollTo(0, 0))
  if (where === 'bottom') await p.evaluate(() => scrollTo(0, document.body.scrollHeight))
  await settle(p, pause)
  const data = await p.evaluate(() => {
    const nodes = [
      ...document.querySelectorAll(
        'header.app-header,header.app-header p,h1,h2,h3,aside,aside strong,aside a,.role-layout,.login-card,form label,.grant-create label,.scale-card .meta,.scale-card h3,section p.sub,button[type=submit],input,textarea,.card-row,.stale-badge,.lead,.student-list button,.status-line',
      ),
    ]
    return {
      route: location.pathname,
      text: document.body.innerText,
      fields: nodes
        .filter((e) => e.getClientRects().length)
        .map((e) => {
          const st = getComputedStyle(e),
            rect = e.getBoundingClientRect()
          return {
            element: e.tagName,
            txt: e.innerText?.trim().slice(0, 80),
            placeholder: e.placeholder,
            height: +rect.height.toFixed(1),
            width: +rect.width.toFixed(1),
            font: st.fontSize,
            color: st.color,
            bg: st.backgroundColor,
            radius: st.borderRadius,
            position: st.position,
            align: st.textAlign,
            decoration: st.textDecorationLine,
            border: st.borderTop,
            max: e.max,
            min: e.min,
            type: e.type,
            maxLength: e.maxLength,
            required: e.required,
            accept: e.accept,
            title: e.title,
          }
        }),
    }
  })
  report.pages[n] = data
  save()
  await p.screenshot({ path: path.join(output, 'screens', n + '.png'), animations: 'disabled' })
  console.log(n, data.route, data.text.slice(0, 90).replaceAll('\n', ' '))
}
async function response(p, method, part, act) {
  const [res] = await Promise.all([
    p.waitForResponse((r) => r.request().method() === method && r.url().includes('/api/' + part)),
    act(),
  ])
  await res.finished()
  return res
}
async function start() {
  const browser = await chromium.launch({
    headless: true,
    ...(process.env.QA_CHANNEL === 'chromium'
      ? {}
      : { channel: process.env.QA_CHANNEL || 'msedge' }),
  })
  report.browser = browser.version()
  async function login(id, expected) {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 960 },
      locale: 'zh-CN',
      timezoneId: 'Asia/Shanghai',
    })
    page.setDefaultTimeout(12000)
    page.on('response', (r) => {
      const u = new URL(r.url())
      if (u.pathname.startsWith('/api/'))
        report.requests.push([r.request().method(), u.pathname, r.status()])
    })
    page.on('pageerror', (e) => report.errors.push(e.message.slice(0, 140)))
    await page.goto(url + '/login')
    const account = el(page, 'identifier'),
      pwd = el(page, 'password')
    await account.waitFor()
    if (id === '20260001') {
      await capture(page, 'U01')
      await account.fill('A'.repeat(33))
      await account.blur()
      const valid = await account.evaluate(
        (e) => e.checkValidity() && !document.querySelector('[role=alert]'),
      )
      await pwd.fill('example')
      const types = [await pwd.getAttribute('type')]
      await page.locator('.toggle-btn').click()
      types.push(await pwd.getAttribute('type'))
      await page.locator('.toggle-btn').click()
      types.push(await pwd.getAttribute('type'))
      record('loginInputs', {
        valid33: valid,
        display: types,
        valid7: await pwd.evaluate((e) => e.checkValidity()),
      })
    }
    await account.fill(id)
    await pwd.fill('Demo!2026')
    await by(page, '登录').click()
    await page.waitForURL(url + expected)
    record('route_' + id, new URL(page.url()).pathname)
    return page
  }
  try {
    const p = await login('20260001', '/')
    const nav = async (dest) => {
      await p.locator('aside a[href="' + dest + '"]').click()
      await p.waitForURL(url + dest)
      await settle(p)
      record('nav' + dest, new URL(p.url()).pathname)
    }
    await el(p, 'metric-goals').waitFor()
    await capture(p, 'U02', 'top', 900)
    await nav('/profile')
    await nav('/')
    await el(p, 'metric-goals').waitFor()
    await nav('/profile')
    const gpa = p.locator('form input[type=number]').first(),
      grade = p.getByPlaceholder('如 大四'),
      hours = el(p, 'hours')
    await hours.waitFor()
    const bounds = {}
    await p.locator('form input[type=number]').nth(1).fill('5')
    for (const val of ['', '0', '3.15', '5', '5.01', '-0.01', '3.111']) {
      await gpa.fill(val)
      bounds[val || 'blank'] = await gpa.evaluate((x) => x.checkValidity())
    }
    record('gpa', bounds)
    await gpa.fill('3.75')
    const college = p.getByPlaceholder('如 CS'),
      major = el(p, 'major-code')
    for (const [key, field, value, restore] of [
      ['college51', college, 'A'.repeat(51), 'CS'],
      ['major51', major, 'B'.repeat(51), 'SE'],
      ['year1999', grade, '1999', '2023'],
      ['hours41', hours, '41', '8'],
      ['saved', hours, '8', '8'],
    ]) {
      await field.fill(value)
      if (await field.evaluate((e) => e.checkValidity())) {
        const r = await response(p, 'PUT', 'students/me/profile', () => by(p, '保存档案').click())
        const data = (await r.json()).data || {}
        record(key, {
          http: r.status(),
          grade: data.grade_level,
          hours: data.available_hours,
          collegeLength: data.college_code?.length,
          majorLength: data.major_code?.length,
          version: data.content_version,
          pct: data.profile_completeness,
        })
      } else record(key, 'blocked')
      if (key !== 'saved')
        await capture(
          p,
          { hours41: 'U03b', year1999: 'U03c', college51: 'U03d', major51: 'U03e' }[key],
          'top',
        )
      await field.fill(restore)
    }
    await capture(p, 'U03')
    await capture(p, 'U03f', 'bottom')
    await nav('/privacy')
    await el(p, 'load-grants').click()
    const expiry = p.locator('.grant-create input[type^=date]'),
      teacher = p.getByPlaceholder('如 T20260001')
    await teacher.focus()
    await teacher.blur()
    await settle(p)
    const grantDate = await expiry.evaluate(() => {
      const date = new Date()
      date.setDate(date.getDate() + 7)
      return date.toLocaleDateString('sv-SE')
    })
    const dateType = await expiry.getAttribute('type')
    record('grantDefaults', {
      dateType,
      expectedExpiry: grantDate + 'T23:59',
      date: await expiry.inputValue(),
      name: await p.getByText('演示导师').count(),
      hasMin: await expiry.getAttribute('min'),
      hasMax: await expiry.getAttribute('max'),
    })
    await capture(p, 'U04', 'top')
    await expiry.fill(dateType === 'date' ? grantDate : grantDate + 'T23:59')
    await el(p, 'create-grant').click()
    await by(p, '撤销授权').first().waitFor()
    await capture(p, 'U04b', 'bottom')
    await nav('/assessments')
    await p.locator('.scale-card').first().waitFor()
    await capture(p, 'U05')
    for (const i of [0, 1]) {
      const open = async () => {
        await p.locator('.start-link').nth(i).click()
        await p.locator('.q-card').first().waitFor()
      }
      const mark = async (j) =>
        response(p, 'PUT', 'assessments/', () =>
          p
            .locator('.q-card')
            .nth(j)
            .locator('.opt-btn')
            .nth(j % 5)
            .click(),
        )
      await open()
      await mark(0)
      await nav('/assessments')
      await open()
      const count = await p.locator('.q-card').count(),
        resumed = await p.locator('.selected').count()
      for (let j = resumed ? 1 : 0; j < count; j++) await mark(j)
      await by(p, '提交测评并生成报告').click()
      await by(p, '确认提交').click()
      const jump = p.locator('.done-box a')
      await jump.waitFor()
      record('assessment' + i, {
        count,
        resumed,
        afterSubmit: new URL(p.url()).pathname,
        reportLink: await jump.getAttribute('href'),
      })
      await jump.click()
      await p.getByText('维度结果分布').waitFor()
      await capture(p, i ? 'U05c' : 'U05b', 'top', 1100)
      if (i === 0) {
        await nav('/assessments')
        const retest = await response(p, 'POST', 'assessments', () =>
          p.locator('.start-link').first().click(),
        )
        await settle(p)
        await capture(p, 'U05d')
        record('retest', {
          status: retest.status(),
          questions: await p.locator('.q-card').count(),
          warning: /冷却|90天|90 天/.test(await p.locator('body').innerText()),
        })
      }
      await nav('/assessments')
    }
    await nav('/competencies')
    await capture(p, 'U06')
    const zero = await response(p, 'POST', 'competency/profiles/recompute', () =>
      el(p, 'update-profile').click(),
    )
    record('noEvidence', {
      status: zero.status(),
      coverage: (await zero.json()).data?.coverage_rate,
    })
    await p.evaluate(() => {
      window.hasUploadProgress = false
      new MutationObserver(() => {
        if (
          document.querySelector('progress,[role=progressbar]') ||
          /解析中.{0,10}%/.test(document.body.innerText)
        )
          window.hasUploadProgress = true
      }).observe(document.body, { subtree: true, childList: true, characterData: true })
    })
    await p
      .locator('input[type=file]')
      .setInputFiles({
        name: 'career.md',
        mimeType: 'text/markdown',
        buffer: Buffer.from(
          '# 项目经历\n使用 Python 和 SQL 进行数据分析，开发 FastAPI 服务。\n校内团队项目，参与软件测试与技术文档编写。\n',
        ),
      })
    await el(p, 'confirm-evidence').first().waitFor()
    await capture(p, 'U06b')
    record('uploadProgress', await p.evaluate(() => window.hasUploadProgress))
    if (await by(p, '全部确认入库').count()) await by(p, '全部确认入库').click()
    else await el(p, 'confirm-evidence').first().click()
    await el(p, 'confirm-evidence').first().waitFor({ state: 'detached' })
    const comp = await response(p, 'POST', 'competency/profiles/recompute', () =>
      el(p, 'update-profile').click(),
    )
    const cp = (await comp.json()).data
    record('comp', {
      coverage: cp?.coverage_rate,
      evidence: cp?.evidence_count,
      version: cp?.version_no,
    })
    await capture(p, 'U06c', 'bottom', 1100)
    await nav('/tasks')
    await capture(p, 'U09')
    await nav('/planning')
    await el(p, 'generate').click()
    await capture(p, 'U08')
    await nav('/targets')
    await p.locator('.card-row').first().waitFor()
    await capture(p, 'U07')
    const search = p.locator('.search-bar input')
    for (const word of ['软件', '无匹配目标123456', '']) {
      await search.fill(word)
      const rs = await response(p, 'GET', 'targets', () =>
        word === '软件' ? search.press('Enter') : by(p, '搜索').click(),
      )
      await settle(p)
      record('search' + word, {
        status: rs.status(),
        cards: await p.locator('.card-row').count(),
        names: await p.locator('.card-row strong').allInnerTexts(),
        emptyText: /暂无|未找到|无匹配|没有找到/.test(await p.locator('main').innerText()),
      })
      if (word.startsWith('无')) await capture(p, 'U07b')
      if (word === '软件') await capture(p, 'U07e')
    }
    const checks = p.locator('.card-row input')
    await checks.nth(0).check()
    const one = await el(p, 'compare').isDisabled()
    await checks.nth(1).check()
    const two = await el(p, 'compare').isEnabled()
    await checks.nth(2).check()
    record('maxTargets', {
      oneDisabled: one,
      twoEnabled: two,
      fourthDisabled: await checks.nth(3).isDisabled(),
      hint: await p.locator('.stale-badge').first().getAttribute('title'),
    })
    await el(p, 'compare').click()
    await el(p, 'goal-target').waitFor()
    await capture(p, 'U07c', 'bottom')
    await capture(p, 'U07d', 'top')
    await el(p, 'goal-deadline').fill(
      new Date(Date.now() + 120 * 86400000).toISOString().slice(0, 10),
    )
    await el(p, 'goal-hours').fill('8')
    await el(p, 'goal-submit').click()
    await p.getByText('主目标已保存').waitFor()
    await nav('/planning')
    const run = await response(p, 'POST', 'agent-runs', () => el(p, 'generate').click())
    const r = (await run.json()).data
    record('run', {
      http: run.status(),
      mode: r?.generation_mode,
      status: r?.run_status,
      tasks: r?.plan?.plan_content?.draft_tasks?.length,
    })
    await el(p, 'prepare-activate').waitFor()
    await capture(p, 'U08b')
    await el(p, 'prepare-activate').click()
    await response(p, 'POST', 'plans/', () => el(p, 'confirm-activate').click())
    await nav('/tasks')
    await el(p, 'open-checkin').first().waitFor()
    await capture(p, 'U09b')
    await el(p, 'open-checkin').first().click()
    await el(p, 'content').fill('完成第一轮项目实践与测试记录')
    await el(p, 'hours').fill('1.5')
    await el(p, 'submit-checkin').click()
    await p.getByText('打卡成功').waitFor()
    await nav('/reports')
    await p.evaluate(() => {
      const b = document.querySelector('[data-test=generate-report]')
      window.busy = false
      new MutationObserver(() => {
        if (b.disabled) window.busy = b.innerText
      }).observe(b, { attributes: true, childList: true, subtree: true, characterData: true })
    })
    const week = await response(p, 'POST', 'weekly-reports', () => el(p, 'generate-report').click())
    const w = (await week.json()).data
    record('weekly', {
      busy: await p.evaluate(() => window.busy),
      status: week.status(),
      count: w?.task_count,
      hours: w?.actual_hours,
      rate: w?.completion_rate,
    })
    await el(p, 'completion-ring').first().waitFor()
    await capture(p, 'U10', 'top', 950)
    await nav('/outcomes')
    for (const [kind, org, role] of [
      ['JOB', '演示科技', '测试工程师'],
      ['PROGRAM', '演示大学', '计算机硕士'],
    ]) {
      await p.locator('main form select').first().selectOption(kind)
      await p.getByPlaceholder('单位或院校').fill(org)
      await p.getByPlaceholder('岗位或项目').fill(role)
      await response(p, 'POST', 'outcomes', () => el(p, 'create-outcome').click())
      await settle(p)
    }
    await response(p, 'PATCH', 'outcomes/', () => el(p, 'advance-outcome').first().click())
    await capture(p, 'U13')
    for (const [i, start, end, name] of [
      [0, '14:00', '15:00', '第一场面试'],
      [1, '14:30', '15:30', '第二场面试'],
    ]) {
      await by(p, '+ 添加面试/笔试日程').nth(i).click()
      await p.getByPlaceholder('如 一面技术面 / 夏令营机试').fill(name)
      const date = new Date(Date.now() + 10 * 86400000).toISOString().slice(0, 10)
      await p
        .locator('input[type=datetime-local]')
        .nth(0)
        .fill(date + 'T' + start)
      await p
        .locator('input[type=datetime-local]')
        .nth(1)
        .fill(date + 'T' + end)
      await response(p, 'POST', 'outcomes/', () => by(p, '保存日程').click())
      await settle(p)
    }
    await by(p, '面试日历与冲突检测').click()
    await p.locator('.cal-row').first().waitFor()
    record('conflicts', await p.locator('.cal-row.conflict').count())
    await capture(p, 'U13b')
    const m = await login('T20260001', '/mentor')
    await el(m, 'student-1001').click()
    await el(m, 'appointment-topic').waitFor()
    await capture(m, 'U11')
    await nav('/privacy')
    await el(p, 'load-grants').click()
    await by(p, '撤销授权').first().click()
    await by(p, '重新授权').first().waitFor()
    await m.reload()
    await settle(m, 650)
    record('afterRevoke', {
      route: new URL(m.url()).pathname,
      entries: await el(m, 'student-1001').count(),
      empty: await m.getByText('暂无学生授权。').count(),
    })
    await capture(m, 'U11b')
    await by(p, '退出登录').click()
    await p.waitForURL(url + '/login')
    record('logout', new URL(p.url()).pathname)
    await capture(p, 'U01b')
    const sys = await login('admin', '/admin')
    await el(sys, 'tab-scales').waitFor()
    await capture(sys, 'U12', 'top', 720)
    await capture(sys, 'U12e', 'bottom')
    await el(sys, 'tab-audit').click()
    await capture(sys, 'U12b')
    record('audit', {
      rows: await sys.locator('.list-row').count(),
      filters: await sys.locator('section select,section input').count(),
    })
    const job = await login('E20260001', '/admin')
    await el(job, 'employment-tabs').waitFor()
    await capture(job, 'U12c', 'top', 1050)
    await by(job, '岗位与院校库维护').click()
    await capture(job, 'U12d', 'top', 650)
    record('complete', true)
  } finally {
    save()
    await browser.close()
  }
}
start().catch((err) => {
  console.error(err)
  process.exitCode = 1
})
