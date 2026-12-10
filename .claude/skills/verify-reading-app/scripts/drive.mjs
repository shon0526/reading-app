#!/usr/bin/env node
// Usage: node scripts/drive.mjs <journey>
// Journeys: login-guard | login-failure | login-success | logout
// Drives the real frontend (http://localhost:5173) in system Chrome through real Supabase Auth.
// Evidence (screenshot + aria snapshot + JSON of observations) -> artifacts/<journey>/
import { chromium } from 'playwright-core'
import { mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..')
const BASE = 'http://localhost:5173'
const EMAIL = 'verify-bot@example.test'
const PASSWORD = 'verify-bot-pass-123'

const journey = process.argv[2]
const journeys = { 'login-guard': loginGuard, 'login-failure': loginFailure, 'login-success': loginSuccess, logout }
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
  // The list page calls GET /api/books with Authorization; record what the backend answered.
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
