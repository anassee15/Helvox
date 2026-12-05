import { useState } from 'react'
import AppViewSlot from './AppViewSlot.jsx'
import { audienceTag } from './Audience.jsx'
import { Mark } from './brand.jsx'
import { Icon } from './icons.jsx'
import Markdown from './Markdown.jsx'
import { describeCall, idleLabel } from './steps.js'

/**
 * One assistant answer: the agent's steps, the text, the Skilder Apps it opened
 * (MCP Apps views), its sources and actions. `onAppMessage(text)`: an App posts a
 * message in the chat as the user (optional).
 */
export default function Answer({ message, speaking, onReadAloud, onAppMessage, large = false }) {
  const [copied, setCopied] = useState(false)
  const [openCards, setOpenCards] = useState(() => new Set())
  const tools = message.toolCalls ?? []
  const apps = tools.map((call, i) => [call, i]).filter(([call]) => call.view?.inline)
  const streaming = Boolean(message.streaming)
  const working = streaming && !message.content

  async function copy() {
    await navigator.clipboard.writeText(message.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  const classes = ['msg', 'assistant', message.mode === 'fallback' && 'fallback', streaming && 'streaming', large && 'large']

  return (
    <div className={classes.filter(Boolean).join(' ')} aria-busy={streaming}>
      <Mark className="avatar" size={28} />
      <div className="answer">
        {tools.length > 0 && (
          // Open while Helvox works, folded once the answer starts.
          <details className="trace" open={working || undefined}>
            <summary>
              {working ? (
                'Helvox is checking the official sources…'
              ) : (
                <>
                  <Icon name="check" size={14} strokeWidth={2.2} />
                  {`${tools.length} research step${tools.length > 1 ? 's' : ''}`}
                </>
              )}
              <Icon name="chevron" size={14} />
            </summary>
            <ol>
              {tools.map((call, i) => {
                const { label, detail } = describeCall(call.name, call.arguments)
                const state = call.running ? 'running' : call.ok ? 'done' : 'failed'
                const card = call.view && !call.view.inline
                const cardOpen = card && openCards.has(i)
                return (
                  <li key={i} className={state} title={`${call.name} ${call.arguments}`}>
                    <span className="step-mark" aria-hidden="true">
                      {state === 'done' && <Icon name="check" size={14} strokeWidth={2.2} />}
                      {state === 'failed' && <Icon name="close" size={13} />}
                    </span>
                    <span className="step-label">
                      {label}
                      {detail && <span className="step-detail"> · {detail}</span>}
                      {state === 'running' && <span className="dots" />}
                      {state === 'failed' && <span className="step-detail"> (unavailable)</span>}
                    </span>
                    {card && (
                      <button
                        type="button"
                        className={`step-card-toggle ${cardOpen ? 'active' : ''}`}
                        aria-expanded={cardOpen}
                        onClick={() =>
                          setOpenCards((open) => {
                            const next = new Set(open)
                            next.has(i) ? next.delete(i) : next.add(i)
                            return next
                          })
                        }
                      >
                        {cardOpen ? 'Hide card' : 'Skilder card'}
                      </button>
                    )}
                    {cardOpen && (
                      <div className="step-card">
                        <AppViewSlot view={call.view} title={label} />
                      </div>
                    )}
                  </li>
                )
              })}
            </ol>
          </details>
        )}

        {message.content ? (
          <Markdown text={message.content} className={`answer-text markdown ${streaming ? 'streaming' : ''}`} />
        ) : (
          streaming &&
          !tools.some((call) => call.running) && (
            <p className="answer-thinking" aria-live="polite">
              {idleLabel(tools)}
              <span className="dots" />
            </p>
          )
        )}

        {apps.map(([call, i]) => (
          <AppViewSlot key={`${i}-${call.view.resource_uri}`} view={call.view} onMessage={onAppMessage} title="Skilder App" />
        ))}

        {message.sources?.length > 0 && (
          <div className="sources">
            <span className="sources-title">Sources</span>
            {message.sources.map((source) => (
              <a key={source.url} href={source.url} target="_blank" rel="noreferrer" className="source">
                {source.label}
              </a>
            ))}
          </div>
        )}

        {!streaming && (
          <div className="actions">
            {onReadAloud && (
              <button
                type="button"
                className={`icon-btn small ${speaking ? 'active' : ''}`}
                onClick={onReadAloud}
                aria-label={speaking ? 'Stop reading' : 'Read aloud'}
                title={speaking ? 'Stop reading' : 'Read aloud'}
              >
                <Icon name={speaking ? 'stop' : 'speaker'} size={16} />
              </button>
            )}
            <button type="button" className="icon-btn small" onClick={copy} aria-label="Copy" title="Copy">
              <Icon name={copied ? 'check' : 'copy'} size={16} />
            </button>
            {message.audience && message.mode !== 'fallback' && (
              <span className="answer-audience">{audienceTag(message.audience)}</span>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
