import type { ItemFormValues } from '../types'
import { toItemInput, validateItem } from './validation'

const valid: ItemFormValues = {
  title: 'リーダブルコード',
  url: 'https://example.com/',
  memo: 'メモ',
  status: 'done',
  tags: 'a, b',
}

describe('validateItem', () => {
  test('正常な入力ではエラーなし', () => {
    expect(validateItem('book', valid)).toEqual({})
    expect(validateItem('site', valid)).toEqual({})
  })

  describe('title', () => {
    test('空・空白のみは必須エラー', () => {
      expect(validateItem('book', { ...valid, title: '' }).title).toBeDefined()
      expect(validateItem('book', { ...valid, title: '   ' }).title).toBeDefined()
    })
    test('200文字は可、201文字は不可', () => {
      expect(validateItem('book', { ...valid, title: 'a'.repeat(200) }).title).toBeUndefined()
      expect(validateItem('book', { ...valid, title: 'a'.repeat(201) }).title).toBeDefined()
    })
  })

  describe('url', () => {
    test('本では空でも可', () => {
      expect(validateItem('book', { ...valid, url: '' }).url).toBeUndefined()
    })
    test('サイトでは必須', () => {
      expect(validateItem('site', { ...valid, url: '' }).url).toBeDefined()
    })
    test('http / https 以外は不可', () => {
      for (const url of ['javascript:alert(1)', 'ftp://example.com', 'example.com']) {
        expect(validateItem('book', { ...valid, url }).url).toBeDefined()
      }
      expect(validateItem('book', { ...valid, url: 'http://example.com' }).url).toBeUndefined()
    })
    test('2048文字は可、2049文字は不可', () => {
      const base = 'https://example.com/'
      expect(
        validateItem('site', { ...valid, url: base + 'a'.repeat(2048 - base.length) }).url,
      ).toBeUndefined()
      expect(
        validateItem('site', { ...valid, url: base + 'a'.repeat(2049 - base.length) }).url,
      ).toBeDefined()
    })
  })

  describe('memo', () => {
    test('任意なので空白だけでもエラーにしない', () => {
      expect(validateItem('book', { ...valid, memo: ' ' }).memo).toBeUndefined()
    })
    test('10,000文字は可、10,001文字は不可', () => {
      expect(validateItem('book', { ...valid, memo: 'a'.repeat(10000) }).memo).toBeUndefined()
      expect(validateItem('book', { ...valid, memo: 'a'.repeat(10001) }).memo).toBeDefined()
    })
  })

  describe('tags', () => {
    test('1タグ30文字は可、31文字は不可', () => {
      expect(validateItem('book', { ...valid, tags: 'a'.repeat(30) }).tags).toBeUndefined()
      expect(validateItem('book', { ...valid, tags: 'a'.repeat(31) }).tags).toBeDefined()
    })
    test('10個は可、11個は不可', () => {
      const n = (k: number) => Array.from({ length: k }, (_, i) => `t${i}`).join(',')
      expect(validateItem('book', { ...valid, tags: n(10) }).tags).toBeUndefined()
      expect(validateItem('book', { ...valid, tags: n(11) }).tags).toBeDefined()
    })
    test('重複は除去してから数える', () => {
      const tags = Array.from({ length: 11 }, () => 'same').join(',')
      expect(validateItem('book', { ...valid, tags }).tags).toBeUndefined()
    })
  })
  describe('使用できない文字', () => {
    const message = '使用できない文字が含まれています'
    const url = 'https://example.com/'
    const fields = (text: string) => ({
      title: `a${text}`,
      url: url + text,
      memo: `a${text}`,
      tags: `ok, a${text}`,
    })

    test.each([
      ['NUL', '\u0000'],
      ['上位サロゲートだけ', '\uD800'],
      ['下位サロゲートだけ', '\uDFFF'],
    ])('%s は title・url・memo・tags で不可', (_, bad) => {
      for (const type of ['book', 'site'] as const) {
        expect(validateItem(type, { ...valid, ...fields(bad) })).toEqual({
          title: message,
          url: message,
          memo: message,
          tags: message,
        })
      }
    })
    test('絵文字は可', () => {
      expect(validateItem('site', { ...valid, ...fields('😀👨‍👩‍👧') })).toEqual({})
    })
    test('長さや形式より先に判定する', () => {
      const errors = validateItem('book', {
        ...valid,
        title: '\u0000'.repeat(201),
        url: 'ftp://\u0000',
        memo: '\u0000'.repeat(10001),
        tags: `${'a'.repeat(31)}, \u0000`,
      })
      expect(errors).toEqual({ title: message, url: message, memo: message, tags: message })
    })
    test('タグの個数超過が先', () => {
      const tags = `\u0000,${Array.from({ length: 10 }, (_, i) => `t${i}`).join(',')}`
      expect(validateItem('book', { ...valid, tags }).tags).toBe('タグは10個までです')
    })
  })
})

describe('toItemInput', () => {
  test('API 用の形式に変換する', () => {
    expect(toItemInput({ ...valid, title: ' タイトル ', tags: 'a、b,a' })).toEqual({
      title: 'タイトル',
      url: 'https://example.com/',
      memo: 'メモ',
      status: 'done',
      tags: ['a', 'b'],
    })
  })
  test('空の URL・メモ・ステータスは null にする', () => {
    const input = toItemInput({ ...valid, url: ' ', memo: ' \n ', status: '' })
    expect(input.url).toBeNull()
    expect(input.memo).toBeNull()
    expect(input.status).toBeNull()
  })
})
