import { isSafeUrl } from '../lib/format'

export function ExternalLink({ url }: { url: string | null }) {
  if (!url) return <>—</>
  if (!isSafeUrl(url)) return <>{url}</>
  return (
    <a href={url} target="_blank" rel="noopener noreferrer">
      {url}
    </a>
  )
}
