const COMMON = new Set(['and', 'are', 'but', 'can', 'does', 'for', 'how', 'not', 'the', 'this', 'what', 'when', 'why', 'with', 'you'])

/** Marks query words in plain text. Builds elements, never HTML strings. */
export function Highlight({ text, query }: { text: string; query: string }) {
  const terms = [...new Set(query.toLowerCase().match(/[\p{L}\p{N}_$#+.-]+/gu) ?? [])]
    .map((term) => term.replace(/^[.-]+|[.-]+$/g, ''))
    .filter((term) => term.length > 2 && !COMMON.has(term))
    .sort((a, b) => b.length - a.length)
  if (terms.length === 0) return <>{text}</>
  const pattern = terms.map((term) => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')
  // One capture group, so odd positions are always the matches.
  const parts = text.split(new RegExp(`(?<![\\p{L}\\p{N}_])(${pattern})(?![\\p{L}\\p{N}_])`, 'giu'))
  return <>{parts.map((part, index) => index % 2 === 1 ? <mark key={index}>{part}</mark> : part)}</>
}
