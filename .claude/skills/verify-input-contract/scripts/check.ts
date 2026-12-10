// Property: for every form input that frontend/src/lib/validation.ts accepts, the row built by
// toItemInput() is accepted by public.items (CHECK constraints, RLS, driver encoding).
// Usage (from this skill dir): npx tsx scripts/check.ts [--runs N] [--seed S]
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import fc from 'fast-check'
import { toItemInput, validateItem } from '../../../../frontend/src/lib/validation'
import type { ItemFormValues, ItemType } from '../../../../frontend/src/types'

const HERE = dirname(fileURLToPath(import.meta.url))
const REPO = join(HERE, '../../../..')
const arg = (name: string, dflt: number) => {
  const i = process.argv.indexOf(`--${name}`)
  return i > -1 ? Number(process.argv[i + 1]) : dflt
}
const RUNS = arg('runs', 400)
const SEED = arg('seed', 20261209)
// --skip-nul / --skip-surrogates scope the generator so one known finding does not hide the next.
// They narrow what is verified; every use must be reported as an assumption, never as a pass of the full property.
const SKIP_NUL = process.argv.includes('--skip-nul')
const SKIP_SURROGATES = process.argv.includes('--skip-surrogates')
const inScope = (v: ItemFormValues) => {
  const all = `${v.title}${v.url}${v.memo}${v.tags}`
  return !(SKIP_NUL && all.includes('\u0000')) && !(SKIP_SURROGATES && /[\ud800-\udfff]/.test(all.replace(/[\ud800-\udbff][\udc00-\udfff]/g, '')))
}

// --- DB side: one persistent psycopg session, rolled back on exit ---------------------------
const bridge = spawn('uv', ['run', 'python', join(HERE, 'db_bridge.py')], { cwd: join(REPO, 'backend') })
const lines = createInterface({ input: bridge.stdout })[Symbol.asyncIterator]()
bridge.stderr.on('data', (d) => process.stderr.write(d))
let infra: string | null = null // fast-check wraps thrown errors, so infra failures are flagged out of band
type Verdict = { ok: true } | { ok: false; kind: string; message: string }
async function dbAccepts(payload: object): Promise<Verdict> {
  bridge.stdin.write(JSON.stringify(payload) + '\n')
  const { value, done } = await lines.next()
  if (done) {
    infra = 'db_bridge exited before answering (local Supabase down, not migrated, or backend/.env missing; see SKILL.md)'
    throw new Error(infra)
  }
  return JSON.parse(value)
}

// --- generators: hostile text, plus lengths straddling every limit ---------------------------
// Strings whose length straddles a limit. Two flavours: BMP chars (1 UTF-16 unit = 1 code point) and
// emoji (2 UTF-16 units, 1 code point) so JS `.length` and Postgres `char_length` are compared where they differ.
const nearLimit = (max: number) =>
  fc.oneof(
    fc.integer({ min: Math.max(0, max - 2), max: max + 2 }).chain((n) => fc.constantFrom('a', 'あ').map((u) => u.repeat(n))),
    fc.integer({ min: Math.floor(max / 2) - 1, max: Math.floor(max / 2) + 1 }).map((n) => '😀'.repeat(n)),
  )
// Cut to at most `units` UTF-16 units without splitting a surrogate pair (the form measures `.length`).
const clip = (s: string, units: number) => {
  let out = ''
  for (const ch of s) { if (out.length + ch.length > units) break; out += ch }
  return out
}
const nonBlank = (a: fc.Arbitrary<string>) => a.filter((s) => s.trim() !== '')
const text = (max: number) =>
  fc.oneof(
    { weight: 4, arbitrary: fc.string({ unit: 'binary', maxLength: 40 }) }, // any UTF-16 unit incl. NUL, lone surrogates
    { weight: 2, arbitrary: fc.string({ unit: 'grapheme', maxLength: 40 }) },
    { weight: 2, arbitrary: fc.constantFrom(' ', '\u0000', 'a\u0000b', '﻿', ' ', '\ud800', '\n', '😀', "'; drop table items;--") },
    { weight: 2, arbitrary: nearLimit(max) },
  )
const urlText = fc.oneof(
  { weight: 8, arbitrary: text(2040).map((s) => 'https://' + s) },
  { weight: 2, arbitrary: text(2040).map((s) => 'http://' + s) },
  { weight: 1, arbitrary: text(2048).map((s) => 'HTTP://' + s) },
  { weight: 1, arbitrary: text(2048) },
  { weight: 1, arbitrary: fc.constantFrom('', ' ', 'http://', 'https://x') },
)
// Tag items without separators and at most 30 chars so most lists pass the form; overflow cases stay in the mix.
const tagItem = text(30).map((s) => clip(s.replace(/[,、]/g, ''), 30))
const tagsText = fc.oneof(
  { weight: 6, arbitrary: fc.array(tagItem, { maxLength: 10 }).map((a) => a.join(',')) },
  { weight: 2, arbitrary: fc.array(tagItem, { maxLength: 10 }).map((a) => a.join('、')) },
  { weight: 1, arbitrary: fc.array(fc.string({ unit: fc.constantFrom('a', 'b', 'c'), minLength: 1, maxLength: 31 }), { minLength: 9, maxLength: 12 }).map((a) => a.join(',')) },
  { weight: 1, arbitrary: fc.array(text(30), { maxLength: 12 }).map((a) => a.join(',')) },
)
const formValues: fc.Arbitrary<ItemFormValues> = fc.record({
  title: fc.oneof({ weight: 5, arbitrary: nonBlank(text(200)) }, { weight: 1, arbitrary: text(200) }),
  url: urlText,
  memo: fc.oneof({ weight: 5, arbitrary: nonBlank(text(10000)) }, { weight: 2, arbitrary: nearLimit(10000) }, { weight: 1, arbitrary: text(10000) }),
  status: fc.oneof({ weight: 8, arbitrary: fc.constantFrom('', 'want_to_read', 'reading', 'done') }, { weight: 1, arbitrary: fc.constant('bogus') }),
  tags: tagsText,
}) as fc.Arbitrary<ItemFormValues>
const itemType = fc.constantFrom<ItemType>('book', 'site')

// --- the property -----------------------------------------------------------------------------
let accepted = 0
let skipped = 0
const byKind = new Map<string, number>()
let lastReject = ''
try {
  await fc.assert(
    fc.asyncProperty(itemType, formValues, async (type, values) => {
      if (!inScope(values) || Object.keys(validateItem(type, values)).length > 0) { skipped++; return }
      accepted++
      const verdict = await dbAccepts({ type, ...toItemInput(values) })
      if (!verdict.ok) byKind.set(verdict.kind, (byKind.get(verdict.kind) ?? 0) + 1)
      if (!verdict.ok) { lastReject = `${verdict.kind}: ${verdict.message}`; throw new Error(lastReject) }
    }),
    { numRuns: RUNS, seed: SEED, verbose: 0 },
  )
  console.log(`PASS${SKIP_NUL || SKIP_SURROGATES ? ' (SCOPED: ' + [SKIP_NUL && 'NUL excluded', SKIP_SURROGATES && 'lone surrogates excluded'].filter(Boolean).join(', ') + ')' : ''}: ${accepted} form-accepted inputs inserted fine (${skipped} rejected by the form and not tried), seed ${SEED}`)
  process.exitCode = 0
} catch (e) {
  if (infra) {
    console.log(`ERROR (not a finding): ${infra}`)
    process.exitCode = 2
  } else {
    console.log(`FAIL (seed ${SEED}): the form accepted an input the database rejected.\n${(e as Error).message}\nDB said (last shrunk case): ${lastReject}`)
    process.exitCode = 1
  }
} finally {
  bridge.stdin.end()
}
