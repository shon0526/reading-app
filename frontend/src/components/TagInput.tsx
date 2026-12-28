import type { KeyboardEvent } from 'react'
import { formatTags, parseTags } from '../lib/tags'
import styles from './TagInput.module.css'

interface Props {
  id: string
  /** 確定済みのタグ（「, 」連結） */
  value: string
  /** 入力中でまだチップになっていない文字列 */
  draft: string
  onChange: (value: string, draft: string) => void
}

/** タグをチップで表示する入力欄。Enter・「,」「、」で確定する */
export function TagInput({ id, value, draft, onChange }: Props) {
  const tags = parseTags(value)

  function commit(text: string) {
    onChange(formatTags(parseTags(`${value},${text}`)), '')
  }

  /** 区切り文字より前を確定し、後ろは入力中として残す */
  function split(text: string) {
    const parts = text.split(/[,、]/)
    const rest = parts.pop() ?? ''
    if (parts.length === 0) onChange(value, rest)
    else onChange(formatTags(parseTags(`${value},${parts.join(',')}`)), rest)
  }

  function handleKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    // 日本語変換の確定の Enter は無視する（Safari は keyCode 229 で判定）
    if (e.key !== 'Enter' || e.nativeEvent.isComposing || e.keyCode === 229) return
    if (draft.trim() === '') return
    e.preventDefault()
    commit(draft)
  }

  return (
    <div className={styles.box}>
      {tags.length > 0 && (
        <ul className={styles.list}>
          {tags.map((t) => (
            <li key={t} className={styles.chip}>
              {t}
              <button
                type="button"
                className={styles.remove}
                aria-label={`タグ「${t}」を削除`}
                onClick={() => onChange(formatTags(tags.filter((x) => x !== t)), draft)}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      )}
      <input
        id={id}
        className={styles.input}
        value={draft}
        onChange={(e) => {
          // 変換中に区切ると IME の入力が壊れるので、確定してから区切る
          if ((e.nativeEvent as InputEvent).isComposing) onChange(value, e.target.value)
          else split(e.target.value)
        }}
        onCompositionEnd={(e) => split(e.currentTarget.value)}
        onKeyDown={handleKeyDown}
      />
    </div>
  )
}
