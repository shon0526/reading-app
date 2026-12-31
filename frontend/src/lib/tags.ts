export function parseTags(text: string): string[] {
  const tags = text
    .split(/[,、]/)
    .map((t) => t.trim())
    .filter((t) => t !== '')
  return [...new Set(tags)]
}

export function formatTags(tags: string[]): string {
  return tags.join(', ')
}
