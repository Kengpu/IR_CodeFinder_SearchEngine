import { Fragment, type ReactNode } from 'react'

const squash = (line: string) => line.replace(/\s+/g, ' ').trim()

/**
 * The corpus text loses code indentation during HTML cleaning, while
 * `code_example` keeps it. If the same lines appear there, use that version.
 */
export function restoreIndentation(code: string, original?: string | null): string {
  const wanted = code.trim().split('\n').map(squash)
  const lines = (original ?? '').split('\n')
  const squashed = lines.map(squash)
  for (let start = 0; start + wanted.length <= lines.length; start += 1) {
    if (wanted.every((line, offset) => line === squashed[start + offset])) {
      return lines.slice(start, start + wanted.length).join('\n')
    }
  }
  return code.trim()
}

function inline(text: string): ReactNode[] {
  return text.split(/(`[^`\n]+`)/).map((part, index) =>
    part.length > 2 && part.startsWith('`') && part.endsWith('`')
      ? <code key={index}>{part.slice(1, -1)}</code>
      : <Fragment key={index}>{part}</Fragment>)
}

/** Renders corpus text: ``` fences become code blocks, the rest paragraphs. */
export function RichText({ text, code }: { text: string; code?: string | null }) {
  return <>{text.split(/^```[^\n]*$/m).map((block, index) => {
    if (index % 2 === 1) {
      return block.trim() ? <pre key={index}><code>{restoreIndentation(block, code)}</code></pre> : null
    }
    return block.split(/\n\s*\n/).filter((paragraph) => paragraph.trim())
      .map((paragraph, position) => <p key={`${index}-${position}`}>{inline(paragraph.trim())}</p>)
  })}</>
}
