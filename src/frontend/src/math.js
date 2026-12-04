// LaTeX delimiters, shared by the Markdown view and the spoken text.

/**
 * remark-math reads $…$ and $$…$$ only: models also write \(…\) and \[…\].
 * Code spans and blocks are left as they are.
 */
export function normalizeMath(text) {
  return text
    .split(/(```[\s\S]*?(?:```|$)|`[^`\n]*`)/g)
    .map((part, i) =>
      i % 2
        ? part
        : part
            .replace(/\\\[([\s\S]+?)\\\]/g, (_, math) => `\n$$\n${math.trim()}\n$$\n`)
            .replace(/\\\(([\s\S]+?)\\\)/g, (_, math) => `$${math.trim()}$`),
    )
    .join('')
}
