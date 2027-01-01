#!/usr/bin/env node
import { chromium } from 'playwright-core'
import { execFileSync } from 'node:child_process'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const BASE = 'http://localhost:5173'
const EMAIL = 'verify-bot@example.test'
const PASSWORD = 'verify-bot-pass-123'
const DB = 'postgresql://postgres:postgres@127.0.0.1:54322/postgres'

const journey = process.argv[2]
const journeys = { 'login-guard': loginGuard, 'login-failure': loginFailure, 'login-success': loginSuccess, logout,
  'create-book': createBook, 'create-site': createSite }
if (!journeys[journey]) {
  console.error(`unknown journey "${journey}". one of: ${Object.keys(journeys).join(', ')}`)
  process.exit(2)
}

const out = join(ROOT, 'artifacts', journey)
mkdirSync(out, { recursive: true })
const browser = await chromium.launch({ channel: 'chrome', headless: true })
const page = await (await browser.newContext()).newPage()
const net = []
page.on('response', (r) => { if (/^\/(api|auth\/v1)\//.test(new URL(r.url()).pathname)) net.push(`${r.request().method()} ${r.status()} ${new URL(r.url()).pathname}`) })

const checks = []
const expect = (name, ok, detail = '') => { checks.push({ name, ok: !!ok, detail }); if (!ok) console.error(`FAIL ${name} ${detail}`) }

async function login(email, password) {
  await page.goto(`${BASE}/login`)
  await page.getByLabel('メールアドレス').fill(email)
  await page.getByLabel('パスワード').fill(password)
  await page.getByRole('button', { name: 'ログイン' }).click()
}

async function loginGuard() {
  await page.goto(`${BASE}/books`)
  await page.waitForURL('**/login')
  expect('unauthenticated /books redirects to /login', new URL(page.url()).pathname === '/login')
  await page.goto(`${BASE}/sites/new`)
  await page.waitForURL('**/login')
  expect('unauthenticated /sites/new redirects to /login', new URL(page.url()).pathname === '/login')
  expect('no logout button when signed out', (await page.getByRole('button', { name: 'ログアウト' }).count()) === 0)
}

async function loginFailure() {
  await login(EMAIL, 'wrong-password')
  const alert = page.getByRole('alert')
  await alert.waitFor()
  expect('generic error text shown', (await alert.textContent()) === 'メールアドレスまたはパスワードが正しくありません')
  expect('stays on /login', new URL(page.url()).pathname === '/login')
  await login('nobody-here@example.test', 'wrong-password')
  await alert.waitFor()
  expect('unknown account gets the same text (no account enumeration)',
    (await alert.textContent()) === 'メールアドレスまたはパスワードが正しくありません')
}

async function loginSuccess() {
  await login(EMAIL, PASSWORD)
  await page.waitForURL('**/books')
  await page.getByRole('heading', { name: '本一覧' }).waitFor()
  expect('lands on /books', new URL(page.url()).pathname === '/books')
  expect('logout button visible', await page.getByRole('button', { name: 'ログアウト' }).isVisible())
  const token = await page.evaluate(() => Object.keys(localStorage).find((k) => k.includes('auth-token')))
  expect('Supabase session stored in browser', !!token)
  await page.waitForResponse((r) => r.url().includes('/api/books'), { timeout: 10000 }).catch(() => {})
  await page.getByRole('link', { name: 'サイト' }).click()
  await page.getByRole('heading', { name: 'サイト一覧' }).waitFor()
  expect('navigates to /sites', new URL(page.url()).pathname === '/sites')
  await page.goto(`${BASE}/login`)
  await page.waitForURL('**/books')
  expect('signed-in user opening /login is sent to /books', new URL(page.url()).pathname === '/books')
}

async function logout() {
  await login(EMAIL, PASSWORD)
  await page.waitForURL('**/books')
  await page.getByRole('button', { name: 'ログアウト' }).click()
  await page.waitForURL('**/login')
  expect('logout lands on /login', new URL(page.url()).pathname === '/login')
  const token = await page.evaluate(() => Object.keys(localStorage).find((k) => k.includes('auth-token')))
  expect('session removed from browser', !token)
  await page.goto(`${BASE}/books`)
  await page.waitForURL('**/login')
  expect('/books is guarded again', new URL(page.url()).pathname === '/login')
}

function query(sql) {
  return JSON.parse(execFileSync('psql', [DB, '-XAt', '-v', 'ON_ERROR_STOP=1', '-c', sql], { encoding: 'utf8' }))
}

function ownRows() {
  return query(`select coalesce(json_agg(i), '[]') from public.items i
    join auth.users u on u.id = i.user_id where u.email = '${EMAIL}'`)
}

async function createBook() {
  await createItem({ type: 'book', base: '/books', label: '本', urlLabel: 'URL（任意）', url: null })
}

async function createSite() {
  await createItem({ type: 'site', base: '/sites', label: 'サイト', urlLabel: 'URL', url: 'https://example.com/articles/1?q=a&n=2' })
}

async function createItem({ type, base, label, urlLabel, url }) {
  const title = `検証用の${label} 📚`
  const memo = '1行目のメモ\n2行目 😀\n\n4行目（空行のあと）'
  const tags = ['技術', '入力途中✨']
  const apiPath = `/api${base}`
  const responseTo = (method, match) => page.waitForResponse(
    (r) => r.request().method() === method && match(new URL(r.url()).pathname), { timeout: 10000 })

  await login(EMAIL, PASSWORD)
  await page.waitForURL('**/books')
  await page.getByRole('link', { name: label, exact: true }).click()
  await page.getByRole('heading', { name: `${label}一覧` }).waitFor()
  const before = new Set(ownRows().map((r) => r.id))
  await page.getByRole('link', { name: '新規登録' }).click()
  await page.getByRole('heading', { name: `${label}の登録` }).waitFor()

  await page.getByLabel('タイトル', { exact: true }).fill(`\u3000${title}\u3000`)
  if (url) await page.getByLabel(urlLabel, { exact: true }).fill(url)
  await page.getByLabel('メモ', { exact: true }).fill(memo)
  await page.getByLabel('ステータス', { exact: true }).selectOption({ label: '読書中' })
  const tagInput = page.getByLabel('タグ', { exact: true })
  await tagInput.fill(tags[0])
  await tagInput.press('Enter')
  await page.getByRole('button', { name: `タグ「${tags[0]}」を削除` }).waitFor()
  await tagInput.fill(tags[1])
  expect('last tag is still unconfirmed in the input', (await tagInput.inputValue()) === tags[1])

  const posted = responseTo('POST', (p) => p === apiPath)
  const fetched = responseTo('GET', (p) => p.startsWith(`${apiPath}/`))
  await page.getByRole('button', { name: '登録', exact: true }).click()
  const post = await posted
  expect(`POST ${apiPath} is 201`, post.status() === 201, String(post.status()))
  const { id } = await post.json()
  await page.waitForURL(`**${base}/${id}`)
  expect('moved to the detail page of the created item', new URL(page.url()).pathname === `${base}/${id}`)
  const get = await fetched
  expect(`GET ${apiPath}/<id> is 200`, get.status() === 200, String(get.status()))

  async function checkDetail(when) {
    await page.getByRole('heading', { level: 1, name: title }).waitFor()
    const dd = (term) => page.locator(`dt:text-is("${term}") + dd`)
    const shown = {
      title: await page.getByRole('heading', { level: 1 }).textContent(),
      url: await dd('URL').innerText(),
      status: await dd('ステータス').innerText(),
      tags: await dd('タグ').locator('li').allInnerTexts(),
      memo: await dd('メモ').innerText(),
    }
    const wanted = { title, url: url ?? '—', status: '読書中', tags, memo }
    for (const key of Object.keys(wanted)) {
      expect(`${when}: detail shows ${key}`, JSON.stringify(shown[key]) === JSON.stringify(wanted[key]), JSON.stringify(shown[key]))
    }
  }
  await checkDetail('after submit')

  const refetched = responseTo('GET', (p) => p === `${apiPath}/${id}`)
  await page.reload()
  const again = await refetched
  expect('GET after reload is 200', again.status() === 200, String(again.status()))
  await checkDetail('after reload')

  const created = ownRows().filter((r) => !before.has(r.id))
  const userId = query(`select to_json(id) from auth.users where email = '${EMAIL}'`)
  const row = created[0] ?? {}
  expect('DB: exactly one new row', created.length === 1, `new rows: ${created.length}`)
  expect('exactly one POST was sent', net.filter((n) => n.startsWith('POST ') && n.endsWith(` ${apiPath}`)).length === 1)
  expect('DB: row id matches the page', row.id === id, String(row.id))
  expect('DB: user_id is the verification user', row.user_id === userId, `${row.user_id} / ${userId}`)
  expect('DB: type', row.type === type, String(row.type))
  expect('DB: title is trimmed', row.title === title, JSON.stringify(row.title))
  expect('DB: tags', JSON.stringify(row.tags) === JSON.stringify(tags), JSON.stringify(row.tags))
  expect('DB: url', row.url === url, JSON.stringify(row.url))
  expect('DB: memo keeps line breaks', row.memo === memo, JSON.stringify(row.memo))
  expect('DB: status', row.status === 'reading', String(row.status))
}

let crashed = null
try { await journeys[journey]() } catch (e) { crashed = e; expect('journey ran to completion', false, String(e.message).split('\n')[0]) }
await page.screenshot({ path: join(out, 'final.png'), fullPage: true })
writeFileSync(join(out, 'final.aria.txt'), await page.locator('body').ariaSnapshot())
writeFileSync(join(out, 'result.json'), JSON.stringify({ journey, finalUrl: page.url(), checks, network: net }, null, 2))
await browser.close()
const failed = checks.filter((c) => !c.ok)
console.log(`${journey}: ${checks.length - failed.length}/${checks.length} checks passed -> ${out}`)
console.log(net.map((n) => `  ${n}`).join('\n'))
process.exit(failed.length || crashed ? 1 : 0)
