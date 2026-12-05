// Renders an answer's Markdown (GFM: lists, tables, links) and LaTeX (KaTeX).
// Raw HTML in the text is not rendered, and react-markdown drops unsafe link URLs.
import 'katex/dist/katex.min.css'
import { memo } from 'react'
import ReactMarkdown from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeAnswer from './answerFormat.js'
import { normalizeMath } from './math.js'

function Link({ href, children }) {
  // A bare URL shows without its scheme: "rdppf.vd.ch/…".
  const only = Array.isArray(children) && children.length === 1 ? children[0] : children
  const label = only === href ? href.replace(/^https?:\/\/(www\.)?/, '') : children
  return (
    <a href={href} target="_blank" rel="noreferrer">
      {label}
    </a>
  )
}

// Wide tables and formulas scroll inside the answer instead of widening the page.
function Table({ children }) {
  return (
    <div className="md-scroll">
      <table>{children}</table>
    </div>
  )
}

// Numbered steps draw their own counters (index.css): a list that starts at 3 starts there.
function OrderedList({ node, start, ...props }) {
  const style = start > 1 ? { counterReset: `md-ol ${start - 1}` } : undefined
  return <ol start={start} style={style} {...props} />
}

const COMPONENTS = { a: Link, table: Table, ol: OrderedList }
const REMARK = [remarkGfm, remarkMath]
const REHYPE = [rehypeAnswer, [rehypeKatex, { throwOnError: false, strict: false }]]

/** Memoized: earlier answers are not parsed again while a new one streams. */
export default memo(function Markdown({ text, className }) {
  return (
    <div className={className}>
      <ReactMarkdown remarkPlugins={REMARK} rehypePlugins={REHYPE} components={COMPONENTS}>
        {normalizeMath(text)}
      </ReactMarkdown>
    </div>
  )
})
