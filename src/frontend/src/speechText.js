// An answer's Markdown and LaTeX turned into text a voice can read: a speech engine
// would otherwise read "\frac{a}{b}" or "**" character by character.
import { normalizeMath } from './math.js'

const TEXT_COMMAND = /\\(?:text|textrm|mathrm|mathbf|mathit|operatorname)\s*\{([^{}]*)\}/g
const FRACTION = /\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g

// Applied in this order inside math, after \text{…} and fractions.
const LATEX = [
  [/\\(?:left|right)(?![a-zA-Z])/g, ''],
  [/\\sqrt\s*\{([^{}]*)\}/g, 'racine de $1'],
  [/\\(?:times|cdot)(?![a-zA-Z])/g, ' × '],
  [/\\approx(?![a-zA-Z])/g, ' ≈ '],
  [/\\leq?(?![a-zA-Z])/g, ' ≤ '],
  [/\\geq?(?![a-zA-Z])/g, ' ≥ '],
  [/\\neq?(?![a-zA-Z])/g, ' ≠ '],
  [/\\(?:[,;:! ]|quad|qquad)/g, ' '],
  [/\\([%$&#_])/g, '$1'],
  [/\^\s*\{?2\}?(?![0-9])/g, '²'],
  [/\^\s*\{?3\}?(?![0-9])/g, '³'],
  [/\\([a-zA-Z]+)/g, '$1'], // any other command: its name (pi, alpha)
  [/[{}]/g, ''],
]

function speakMath(math) {
  let text = math.replace(TEXT_COMMAND, '$1')
  // Innermost fractions first, until none is left: \frac{\frac{a}{b}}{c}.
  for (let before = ''; before !== text; ) {
    before = text
    text = text.replace(FRACTION, '$1 / $2')
  }
  return LATEX.reduce((result, [pattern, replacement]) => result.replace(pattern, replacement), text).trim()
}

export function speechText(markdown) {
  return (
    normalizeMath(markdown)
      // Math: $$…$$ then $…$.
      .replace(/\$\$([\s\S]+?)\$\$/g, (_, math) => ` ${speakMath(math)} `)
      .replace(/\$([^$\n]+?)\$/g, (_, math) => speakMath(math))
      // The tags of a spoken summary (see splitVoice in voiceSpeech.js).
      .replace(/<\s*\/?\s*voice\s*>/gi, '')
      // Code fences: keep the code, drop the fences.
      .replace(/^\s*```.*$/gm, '')
      .replace(/`([^`\n]*)`/g, '$1')
      // Images and links: their text.
      .replace(/!\[([^\]]*)\]\([^)]*\)/g, '$1')
      .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
      // Headings, quotes, bullets, table rules.
      .replace(/^\s{0,3}#{1,6}\s+/gm, '')
      .replace(/^\s{0,3}>\s?/gm, '')
      .replace(/^\s*[-*+]\s+/gm, '')
      .replace(/^[ \t]*\|?[ \t]*:?-{3,}:?[ \t]*(\|[ \t]*:?-{3,}:?[ \t]*)*\|?[ \t]*\n?/gm, '')
      .replace(/^[ \t]*\|(.*)\|[ \t]*$/gm, (_, row) => `${row.split('|').map((cell) => cell.trim()).join(', ')}.`)
      // Emphasis.
      .replace(/(\*\*|__)(.+?)\1/g, '$2')
      .replace(/(^|[\s(])[*_]([^*_\n]+)[*_](?=[\s).,;:!?]|$)/g, '$1$2')
      .replace(/~~(.+?)~~/g, '$1')
      .replace(/[ \t]{2,}/g, ' ')
      .replace(/\n{3,}/g, '\n\n')
      .trim()
  )
}
