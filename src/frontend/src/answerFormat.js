// Gives an answer's Markdown the structure Apertus means but does not always write:
// - a paragraph that is only bold text ("**Points ouverts :**") is a section title,
//   so it becomes an <h3 class="md-label">;
// - the closing note ("informations indicatives… Service des permis de construire")
//   becomes a muted <p class="md-disclaimer">, without the title or rule above it.
// A rehype plugin: it works on the HTML tree, after Markdown parsing.

const DISCLAIMER =
  /indicati|indikativ|verbindlich|non vincolant|not binding|non contraignant|sans engagement|informati(f|ve|v)\b/i
const DISCLAIMER_TITLE = /^(note|remarque|avertissement|hinweis|wichtig|nota|avviso|disclaimer|important)/i
const MAX_LABEL = 80
const MAX_DISCLAIMER = 600

function text(node) {
  if (node.type === 'text') return node.value
  return (node.children ?? []).map(text).join('')
}

const blank = (node) => node.type === 'text' && !node.value.trim()

/** A paragraph whose only content is one <strong>, short enough to be a title. */
function isLabel(node) {
  if (node.tagName !== 'p') return false
  const content = node.children.filter((child) => !blank(child) && child.tagName !== 'br')
  return content.length === 1 && content[0].tagName === 'strong' && text(content[0]).trim().length <= MAX_LABEL
}

/** "Nächste Schritte:" → "Nächste Schritte". */
function dropTrailingColon(node) {
  const last = node.children.at(-1)
  if (!last) return
  if (last.type === 'text') last.value = last.value.replace(/\s*:\s*$/, '')
  else dropTrailingColon(last)
}

function addClass(node, name) {
  const current = node.properties.className ?? []
  node.properties.className = [...(Array.isArray(current) ? current : [current]), name]
}

export default function rehypeAnswer() {
  return (tree) => {
    for (const node of tree.children) {
      if (node.type !== 'element' || !isLabel(node)) continue
      const strong = node.children.find((child) => child.tagName === 'strong')
      dropTrailingColon(strong)
      node.tagName = 'h3'
      node.children = strong.children
      addClass(node, 'md-label')
    }

    const blocks = tree.children.filter((node) => node.type === 'element')
    const last = blocks.at(-1)
    if (last?.tagName !== 'p' || !DISCLAIMER.test(text(last)) || text(last).length > MAX_DISCLAIMER) return
    addClass(last, 'md-disclaimer')
    // The note carries its own look: drop the "Note indicative" title and rule just above it.
    for (let i = blocks.length - 2; i >= 0; i--) {
      const before = blocks[i]
      const isTitle = /^h[1-6]$/.test(before.tagName) && DISCLAIMER_TITLE.test(text(before).trim())
      if (before.tagName !== 'hr' && !isTitle) break
      tree.children.splice(tree.children.indexOf(before), 1)
    }
  }
}
