import { useEffect, useRef, useState } from 'react'
import { getHealth, newConversation, sendChat, transcribe } from './api.js'
import { Mic, Speaker, micSupported, speechLang } from './audio.js'
import { Icon } from './icons.jsx'
import VoiceMode from './VoiceMode.jsx'

// Demo questions: one per step of the story, plus the multilingual moment.
const SUGGESTIONS = [
  {
    icon: 'parcel',
    label: 'Faisabilité',
    text: 'Puis-je construire une maison au chemin des Fleurettes 12, 1007 Lausanne ?',
  },
  {
    icon: 'ruler',
    label: 'Zone et règles',
    text: 'Dans quelle zone se trouve l’avenue de Béthusy 50 à Lausanne, et quelles règles s’y appliquent ?',
  },
  {
    icon: 'doc',
    label: 'Permis de construire',
    text: 'Quelles démarches pour obtenir un permis de construire à Lausanne, et par où commencer ?',
  },
  {
    icon: 'globe',
    label: 'Auf Deutsch',
    text: 'Kann ich am Chemin de Montolivet 20 in Lausanne ein Haus bauen?',
  },
]

// Limits of the /chat request (see backend/schemas.py).
const MAX_HISTORY = 20
const MAX_LENGTH = 4000

const URL_PATTERN = /(https?:\/\/[^\s()<>]*[^\s()<>.,;:!?'"])/g

function statusLabel(health) {
  if (health === undefined) return 'Connexion…'
  if (health === null) return 'Backend hors ligne'
  return health.llm_configured ? health.llm_model.split('/').pop() : 'Clé API manquante'
}

// Rough language guess for reading a typed answer aloud with the fallback voice.
function guessLanguage(text) {
  if (/\b(ich|und|nicht|Grundstück|bauen|kann|Sie)\b/.test(text)) return 'deu'
  if (/\b(posso|della|costruire|terreno|sono|quale)\b/.test(text)) return 'ita'
  return 'fra'
}

function Linkified({ text }) {
  return text.split(URL_PATTERN).map((part, i) =>
    i % 2 ? (
      <a key={i} href={part} target="_blank" rel="noreferrer">
        {part.replace(/^https?:\/\/(www\.)?/, '')}
      </a>
    ) : (
      part
    ),
  )
}

export default function App() {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [health, setHealth] = useState(undefined)
  const [voiceOpen, setVoiceOpen] = useState(false)
  const [speakingIndex, setSpeakingIndex] = useState(null)
  const [speaker] = useState(() => new Speaker())
  const bottomRef = useRef(null)

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch(() => setHealth(null))
  }, [])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, loading])

  const voiceAvailable = micSupported() && health?.speech_configured !== false

  /** Sends a question; resolves with the assistant message, or throws. */
  async function ask(text, { via = 'text', language } = {}) {
    const content = text.trim()
    const userMessage = { role: 'user', content, via }
    const next = [...messages, userMessage]
    setMessages(next)
    setError(null)
    setLoading(true)
    try {
      // Fallback notices are shown to the user but never sent back to the model.
      const history = next
        .filter((m) => m.mode !== 'fallback')
        .slice(-MAX_HISTORY)
        .map(({ role, content }) => ({ role, content: content.slice(0, MAX_LENGTH) }))
      const { reply, sources, mode, tool_calls } = await sendChat(history)
      const answer = {
        role: 'assistant',
        content: reply,
        sources,
        mode,
        toolCalls: tool_calls,
        language: language ?? guessLanguage(content),
      }
      setMessages([...next, answer])
      return answer
    } catch (e) {
      setMessages(messages) // drop the unanswered question
      throw e
    } finally {
      setLoading(false)
    }
  }

  async function sendTyped(text) {
    const content = text.trim()
    if (!content || loading) return
    setInput('')
    try {
      await ask(content)
    } catch {
      setInput(content) // put it back for a retry
      setError('Impossible de joindre le serveur. Vérifiez que le backend tourne.')
    }
  }

  async function readAloud(index) {
    if (speakingIndex === index) {
      speaker.stop()
      return
    }
    const message = messages[index]
    setSpeakingIndex(index)
    const voice = await speaker.say(message.content, speechLang(message.language))
    if (voice === 'none') setError('Lecture audio impossible dans ce navigateur.')
    setSpeakingIndex((current) => (current === index ? null : current))
  }

  function openVoice() {
    speaker.stop()
    speaker.unlock() // inside the click, so the answer can play later
    setVoiceOpen(true)
  }

  function reset() {
    speaker.stop()
    newConversation()
    setMessages([])
    setInput('')
    setError(null)
  }

  const empty = messages.length === 0

  const composer = (
    <Composer
      value={input}
      onChange={setInput}
      onSubmit={() => sendTyped(input)}
      onVoice={openVoice}
      onError={setError}
      speaker={speaker}
      busy={loading}
      voiceAvailable={voiceAvailable}
      autoFocus
    />
  )

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo-mark" aria-hidden="true">
            H
          </span>
          <span className="logo-text">Helvox</span>
          <span className="tagline">Lausanne · construire sur sa parcelle</span>
        </div>
        <div className="topbar-right">
          <span
            className={`status ${health?.llm_configured ? 'ok' : health === undefined ? '' : 'down'}`}
            title="Modèle de langage"
          >
            {statusLabel(health)}
          </span>
          {!empty && (
            <button type="button" className="ghost-btn" onClick={reset}>
              <Icon name="plus" size={16} /> Nouvelle question
            </button>
          )}
        </div>
      </header>

      {empty ? (
        <main className="welcome">
          <h1>
            Bonjour.
            <br />
            <span>Que souhaitez-vous construire&nbsp;?</span>
          </h1>
          <p className="lede">
            Écrivez ou parlez, en français, auf Deutsch ou in italiano. Helvox consulte le cadastre,
            les restrictions de droit public et le règlement communal, puis cite chaque source.
          </p>

          {composer}

          <div className="suggestions">
            {SUGGESTIONS.map((s) => (
              <button key={s.text} type="button" className="suggestion" onClick={() => sendTyped(s.text)}>
                <span className="suggestion-label">
                  <Icon name={s.icon} size={16} /> {s.label}
                </span>
                <span className="suggestion-text">{s.text}</span>
              </button>
            ))}
          </div>

          <ul className="trust">
            <li>
              <b>Apertus</b> modèle suisse ouvert
            </li>
            <li>
              <b>Données officielles</b> geo.admin, RDPPF, PGA
            </li>
            <li>
              <b>Sources citées</b> à chaque réponse
            </li>
          </ul>
        </main>
      ) : (
        <>
          <main className="thread">
            {messages.map((message, i) =>
              message.role === 'user' ? (
                <div key={i} className="msg user">
                  {message.via === 'voice' && (
                    <span className="via">
                      <Icon name="mic" size={13} /> Question vocale
                    </span>
                  )}
                  <p>{message.content}</p>
                </div>
              ) : (
                <Answer
                  key={i}
                  message={message}
                  speaking={speakingIndex === i}
                  onReadAloud={voiceAvailable ? () => readAloud(i) : null}
                />
              ),
            )}

            {loading && (
              <div className="msg assistant pending" aria-live="polite">
                <span className="avatar">H</span>
                <span className="thinking">
                  Helvox consulte les sources officielles<span className="dots" />
                </span>
              </div>
            )}
            <div ref={bottomRef} />
          </main>

          <div className="dock">
            {error && <p className="error">{error}</p>}
            {composer}
          </div>
        </>
      )}

      {empty && error && <p className="error center">{error}</p>}

      <footer>
        Informations indicatives, sans valeur juridique. Autorité compétente : Commune de Lausanne,
        service des permis de construire.
      </footer>

      {voiceOpen && (
        <VoiceMode
          ask={(text, language) => ask(text, { via: 'voice', language })}
          speaker={speaker}
          onClose={() => setVoiceOpen(false)}
        />
      )}
    </div>
  )
}

function Answer({ message, speaking, onReadAloud }) {
  const [copied, setCopied] = useState(false)
  const tools = message.toolCalls ?? []

  async function copy() {
    await navigator.clipboard.writeText(message.content)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div className={`msg assistant ${message.mode === 'fallback' ? 'fallback' : ''}`}>
      <span className="avatar">H</span>
      <div className="answer">
        {tools.length > 0 && (
          <details className="trace">
            <summary>
              <Icon name="tool" size={14} /> {tools.length} appel{tools.length > 1 ? 's' : ''} d’outils
            </summary>
            <ol>
              {tools.map((call, i) => (
                <li key={i} className={call.ok ? '' : 'failed'}>
                  <code>{call.name}</code>
                  <span className="args">{call.arguments}</span>
                </li>
              ))}
            </ol>
          </details>
        )}

        <p className="answer-text">
          <Linkified text={message.content} />
        </p>

        {message.sources?.length > 0 && (
          <div className="sources">
            {message.sources.map((source) => (
              <a key={source.url} href={source.url} target="_blank" rel="noreferrer" className="source">
                <Icon name="link" size={13} /> {source.label}
              </a>
            ))}
          </div>
        )}

        <div className="actions">
          {onReadAloud && (
            <button
              type="button"
              className={`icon-btn small ${speaking ? 'active' : ''}`}
              onClick={onReadAloud}
              aria-label={speaking ? 'Arrêter la lecture' : 'Lire à voix haute'}
              title={speaking ? 'Arrêter la lecture' : 'Lire à voix haute'}
            >
              <Icon name={speaking ? 'stop' : 'speaker'} size={16} />
            </button>
          )}
          <button
            type="button"
            className="icon-btn small"
            onClick={copy}
            aria-label="Copier"
            title="Copier"
          >
            <Icon name={copied ? 'check' : 'copy'} size={16} />
          </button>
        </div>
      </div>
    </div>
  )
}

/** Text box with dictation (mic) and, when empty, the button that opens voice mode. */
function Composer({ value, onChange, onSubmit, onVoice, onError, speaker, busy, voiceAvailable, autoFocus }) {
  const [dictation, setDictation] = useState(null) // null | 'recording' | 'transcribing'
  const textRef = useRef(null)
  const meterRef = useRef(null)
  const recordingRef = useRef(null)

  // Grow with the text, up to the CSS max-height.
  useEffect(() => {
    const el = textRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight}px`
  }, [value])

  useEffect(() => () => recordingRef.current?.cancel(), [])

  async function startDictation() {
    const ctx = speaker.unlock() // still inside the click
    let mic
    try {
      mic = await Mic.open(ctx)
    } catch {
      onError('Le micro n’est pas accessible. Autorisez-le dans le navigateur.')
      return
    }
    const recording = mic.record()
    let frame
    const tick = () => {
      frame = requestAnimationFrame(tick)
      meterRef.current?.style.setProperty('--level', Math.min(mic.level() * 9, 1).toFixed(3))
    }
    tick()
    const cleanup = () => {
      cancelAnimationFrame(frame)
      mic.close()
    }
    recordingRef.current = {
      stop: async () => {
        const blob = await recording.stop()
        cleanup()
        return blob
      },
      cancel: () => {
        recording.cancel()
        cleanup()
      },
    }
    setDictation('recording')
  }

  async function stopDictation() {
    const recording = recordingRef.current
    recordingRef.current = null
    if (!recording) return
    setDictation('transcribing')
    try {
      const { text } = await transcribe(await recording.stop())
      if (text) onChange(value ? `${value.trimEnd()} ${text}` : text)
    } catch {
      onError('La transcription a échoué. Réessayez ou écrivez votre question.')
    } finally {
      setDictation(null)
      textRef.current?.focus()
    }
  }

  function cancelDictation() {
    recordingRef.current?.cancel()
    recordingRef.current = null
    setDictation(null)
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      onSubmit()
    }
    if (event.key === 'Escape' && dictation === 'recording') cancelDictation()
  }

  const hasText = value.trim().length > 0

  return (
    <form
      className={`composer ${dictation ? 'dictating' : ''}`}
      onSubmit={(e) => {
        e.preventDefault()
        onSubmit()
      }}
    >
      {dictation === 'recording' ? (
        <div className="dictation" ref={meterRef}>
          <span className="rec-dot" />
          <span className="meter">
            {Array.from({ length: 24 }, (_, i) => (
              <i key={i} style={{ '--i': i }} />
            ))}
          </span>
          <span className="dictation-label">Je vous écoute… cliquez sur ✓ pour terminer</span>
        </div>
      ) : (
        <textarea
          ref={textRef}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={dictation === 'transcribing' ? 'Transcription…' : 'Votre question, avec l’adresse de la parcelle…'}
          aria-label="Votre question"
          maxLength={MAX_LENGTH}
          rows={1}
          autoFocus={autoFocus}
          disabled={dictation === 'transcribing'}
        />
      )}

      <div className="composer-bar">
        <span className="composer-hint">FR · DE · IT · Entrée pour envoyer</span>
        <div className="composer-buttons">
          {dictation === 'recording' ? (
            <>
              <button type="button" className="icon-btn" onClick={cancelDictation} aria-label="Annuler la dictée" title="Annuler">
                <Icon name="close" size={18} />
              </button>
              <button type="button" className="send-btn" onClick={stopDictation} aria-label="Terminer la dictée" title="Terminer">
                <Icon name="check" size={18} />
              </button>
            </>
          ) : (
            <>
              {voiceAvailable && (
                <button
                  type="button"
                  className="icon-btn"
                  onClick={startDictation}
                  disabled={dictation === 'transcribing'}
                  aria-label="Dicter"
                  title="Dicter votre question"
                >
                  <Icon name="mic" size={18} />
                </button>
              )}
              {hasText || !voiceAvailable ? (
                <button type="submit" className="send-btn" disabled={busy || !hasText} aria-label="Envoyer" title="Envoyer">
                  <Icon name="send" size={18} />
                </button>
              ) : (
                <button
                  type="button"
                  className="send-btn voice-btn"
                  onClick={onVoice}
                  disabled={busy || dictation === 'transcribing'}
                  aria-label="Mode vocal"
                  title="Conversation vocale"
                >
                  <Icon name="wave" size={18} />
                </button>
              )}
            </>
          )}
        </div>
      </div>
    </form>
  )
}
