import { useEffect, useRef, useState } from 'react'
import Answer from './Answer.jsx'
import { AudienceSwitch, DEFAULT_AUDIENCE, isAudience } from './Audience.jsx'
import {
  currentConversation,
  getHealth,
  getMe,
  LOGIN_URL,
  newConversation,
  newTurn,
  resumeConversation,
  streamChat,
} from './api.js'
import { Speaker, micSupported, speechLang } from './audio.js'
import { Logo } from './brand.jsx'
import { Composer, MAX_LENGTH, ModelPicker, modelLabel } from './Composer.jsx'
import { loadConversations, saveConversations, titleOf, upsertConversation } from './history.js'
import { Icon } from './icons.jsx'
import Sidebar from './Sidebar.jsx'
import SignIn from './SignIn.jsx'
import { speechText } from './speechText.js'
import { splitVoice } from './voiceSpeech.js'
import VoiceMode from './VoiceMode.jsx'

// Example questions on the welcome screen: the demo scenarios (scripts/eval_demo.py), one
// per language; Helvox answers in the language of the question. A click asks it.
const DEMO_QUESTIONS = [
  [
    'fr',
    'J’habite chemin de la Fauvette 30c à Lausanne. Je voudrais agrandir ma maison (environ 250 000 CHF) et mettre des panneaux solaires (environ 30 000 CHF).',
  ],
  [
    'de',
    'Guten Tag, ich wohne an der Avenue de Béthusy 40 in Lausanne. Kann ich den Dachstock ausbauen und Dachfenster einbauen?',
  ],
  [
    'it',
    'Quale altezza massima e quale indice di utilizzazione del suolo valgono per l’avenue de Montchoisi 15 a Losanna?',
  ],
]

// Limit of the /chat request (see backend/schemas.py).
const MAX_HISTORY = 20

// Below this width the open history covers the page, so it starts closed.
const WIDE_SCREEN = '(min-width: 900px)'

const MODEL_KEY = 'helvox.model'
const AUDIENCE_KEY = 'helvox.audience'
// Demo mode chosen on the sign-in screen: kept for the browser tab (sessionStorage).
const DEMO_KEY = 'helvox.demo'

const tabStored = {
  get: (key) => {
    try {
      return sessionStorage.getItem(key)
    } catch {
      return null
    }
  },
  set: (key, value) => {
    try {
      if (value === null) sessionStorage.removeItem(key)
      else sessionStorage.setItem(key, value)
    } catch {
      /* not persisted */
    }
  },
}

// localStorage throws in some private modes: the choice then lasts for the page only.
const stored = {
  get: (key) => {
    try {
      return localStorage.getItem(key)
    } catch {
      return null
    }
  },
  set: (key, value) => {
    try {
      localStorage.setItem(key, value)
    } catch {
      /* not persisted */
    }
  },
}

// Rough language guess for reading a typed answer aloud with the fallback voice.
function guessLanguage(text) {
  if (/\b(ich|und|nicht|Grundstück|bauen|kann|Sie|welche)\b/i.test(text)) return 'deu'
  if (/\b(posso|della|costruire|terreno|sono|quale|quali|cosa)\b/i.test(text)) return 'ita'
  if (/\b(the|can|what|which|how|my|is|does)\b/i.test(text)) return 'eng'
  return 'fra'
}

/** Applies one streamed agent event to the answer being written. */
function applyEvent(answer, event) {
  switch (event.type) {
    case 'delta': {
      // `raw` is the text as written, with the spoken summary of voice mode; `content` is shown.
      const raw = (answer.raw ?? '') + event.text
      return { ...answer, raw, content: splitVoice(raw).shown }
    }
    case 'reset': // the text was reasoning before a tool call, not the answer
      return { ...answer, raw: '', content: '' }
    case 'tool_start':
      return {
        ...answer,
        toolCalls: [...answer.toolCalls, { name: event.name, arguments: event.arguments, running: true }],
      }
    case 'tool_end': {
      const toolCalls = [...answer.toolCalls]
      const i = toolCalls.findLastIndex((call) => call.running && call.name === event.name)
      if (i >= 0) toolCalls[i] = { ...toolCalls[i], running: false, ok: event.ok, view: event.view }
      return { ...answer, toolCalls }
    }
    default:
      return answer
  }
}

export default function App() {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [health, setHealth] = useState(undefined)
  const [user, setUser] = useState(null) // signed in with AGOV
  const [userChecked, setUserChecked] = useState(false)
  const [demo, setDemo] = useState(() => tabStored.get(DEMO_KEY) === '1')
  const [chosenModel, setChosenModel] = useState(() => stored.get(MODEL_KEY))
  const [audience, setAudience] = useState(() => {
    const saved = stored.get(AUDIENCE_KEY)
    return isAudience(saved) ? saved : DEFAULT_AUDIENCE
  })
  const [voiceOpen, setVoiceOpen] = useState(false)
  const [voiceFrom, setVoiceFrom] = useState(0) // first message of the voice session
  const [speakingIndex, setSpeakingIndex] = useState(null)
  const [speaker] = useState(() => new Speaker())
  const [conversations, setConversations] = useState(loadConversations)
  const [conversationId, setConversationId] = useState(currentConversation)
  const [sidebarOpen, setSidebarOpen] = useState(() => window.matchMedia(WIDE_SCREEN).matches)
  const streamRef = useRef(null) // aborts the answer being streamed
  const draftTurn = useRef(newTurn()) // turn id of the message being written (dictation included)

  useEffect(() => {
    getHealth()
      .then(setHealth)
      .catch(() => setHealth(null))
  }, [])

  useEffect(() => {
    if (!health?.auth_configured) return
    getMe()
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setUserChecked(true))
  }, [health?.auth_configured])

  // Back from AGOV with a refused or failed sign-in.
  useEffect(() => {
    const url = new URL(window.location.href)
    if (!url.searchParams.has('auth_error')) return
    setError('Sign-in with AGOV failed. Please try again.')
    url.searchParams.delete('auth_error')
    window.history.replaceState(null, '', url)
  }, [])

  const signInNeeded = Boolean(health?.auth_required && !user)
  // Until /health (and /auth/me when AGOV is configured) answer, nothing is shown.
  const authReady = health !== undefined && (!health?.auth_configured || userChecked)

  function chooseDemo(on) {
    tabStored.set(DEMO_KEY, on ? '1' : null)
    setDemo(on)
    setError(null)
  }

  // Follow the answer as it streams, unless the user scrolled up to read. The page's
  // very bottom, not the last message: the sticky dock would cover the last lines.
  useEffect(() => {
    if (messages.length === 0) return
    const page = document.documentElement
    const nearBottom = window.innerHeight + window.scrollY > page.scrollHeight - 240
    if (nearBottom || !loading) window.scrollTo({ top: page.scrollHeight })
  }, [messages, loading])

  // Save the conversation in the history once an answer is complete.
  useEffect(() => {
    if (loading || messages.length === 0) return
    const saved = conversations.find((c) => c.id === conversationId)
    if (saved?.messages.length === messages.length) return
    const next = upsertConversation(conversations, {
      id: conversationId,
      title: titleOf(messages),
      messages,
      audience,
      updatedAt: Date.now(),
    })
    setConversations(next)
    saveConversations(next)
  }, [messages, loading, conversationId, conversations, audience])

  const voiceAvailable = micSupported() && health?.speech_configured !== false

  // The models the server accepts (an older backend only reports its default one).
  const models = health ? (health.llm_models ?? [health.llm_model]) : []
  const model = models.includes(chosenModel) ? chosenModel : health?.llm_model

  function chooseModel(id) {
    setChosenModel(id)
    stored.set(MODEL_KEY, id)
  }

  /** Applies from the next question on, also in the conversation on screen. */
  function chooseAudience(id) {
    setAudience(id)
    stored.set(AUDIENCE_KEY, id)
  }

  /**
   * Sends a question; resolves with the assistant message, or throws. `turnId` (from
   * newTurn) is the one its dictation or voice transcription already used, if any.
   */
  async function ask(text, { via = 'text', language, turnId = newTurn() } = {}) {
    const content = text.trim()
    const userMessage = { role: 'user', content, via, turnId }
    const next = [...messages, userMessage]
    const index = next.length
    const draft = {
      role: 'assistant',
      content: '',
      toolCalls: [],
      streaming: true,
      language: language ?? guessLanguage(content),
      turnId, // "read aloud" adds its TTS calls to this turn's trace
      audience,
    }
    const updateAnswer = (change) =>
      setMessages((current) => current.map((m, i) => (i === index ? change(m) : m)))
    setMessages([...next, draft])
    setError(null)
    setLoading(true)
    const controller = new AbortController()
    streamRef.current = controller
    try {
      // Fallback notices are shown to the user but never sent back to the model.
      const history = next
        .filter((m) => m.mode !== 'fallback')
        .slice(-MAX_HISTORY)
        // The tool calls behind an answer go back too: the agent replays them to the model.
        .map(({ role, content, toolSteps }) => ({
          role,
          content: content.slice(0, MAX_LENGTH),
          ...(toolSteps?.length && { tool_steps: toolSteps }),
        }))
      const { reply, sources, mode, tool_calls, tool_steps } = await streamChat(
        { messages: history, model, turnId, audience, voice: via === 'voice' },
        (event) => updateAnswer((answer) => applyEvent(answer, event)),
        controller.signal,
      )
      // The final reply replaces the streamed text (they differ if the answer check failed).
      // Its spoken summary is kept apart: said aloud, not shown, not sent back to the model.
      const { spoken, shown } = splitVoice(reply)
      const answer = {
        role: 'assistant',
        content: shown || spoken || reply,
        spoken,
        sources,
        mode,
        toolCalls: tool_calls,
        toolSteps: tool_steps,
        language: draft.language,
        turnId,
        audience,
      }
      updateAnswer(() => answer)
      return { ...answer, raw: reply } // voice mode reads the summary from it; not stored
    } catch (e) {
      // Another conversation aborted this one: its messages are already gone.
      if (!controller.signal.aborted) setMessages(messages) // drop the unanswered question
      throw e
    } finally {
      if (streamRef.current === controller) {
        streamRef.current = null
        setLoading(false)
      }
    }
  }

  async function sendTyped(text) {
    const content = text.trim()
    if (!content || loading) return
    if (signInNeeded) {
      setError('Sign in with AGOV to ask a question.')
      return
    }
    setInput('')
    // The turn of the text being written: a dictation into it already used this id.
    const turnId = draftTurn.current
    draftTurn.current = newTurn()
    try {
      await ask(content, { turnId })
    } catch (e) {
      if (e.name === 'AbortError') return // the user left this conversation
      draftTurn.current = turnId
      setInput(content) // put it back for a retry
      setError('Cannot reach the server. Check that the backend is running.')
    }
  }

  async function readAloud(index) {
    if (speakingIndex === index) {
      speaker.stop()
      return
    }
    const message = messages[index]
    setSpeakingIndex(index)
    const text = message.spoken ?? message.content
    const voice = await speaker.say(speechText(text), speechLang(message.language), message.turnId)
    if (voice === 'none') setError('This browser cannot play audio.')
    setSpeakingIndex((current) => (current === index ? null : current))
  }

  function openVoice() {
    speaker.stop()
    speaker.unlock() // inside the click, so the answer can play later
    setError(null)
    setVoiceFrom(messages.length)
    setVoiceOpen(true)
  }

  /** Leaves the current conversation: stops its audio and the answer being written. */
  function leave() {
    speaker.stop()
    streamRef.current?.abort()
    setInput('')
    setError(null)
    if (!window.matchMedia(WIDE_SCREEN).matches) setSidebarOpen(false)
  }

  function startNew() {
    leave()
    setConversationId(newConversation())
    setMessages([])
    window.scrollTo({ top: 0 })
  }

  /** Removes one conversation from the history. The one on screen closes too, or it would be saved again. */
  function deleteConversation(id) {
    const next = conversations.filter((c) => c.id !== id)
    setConversations(next)
    saveConversations(next)
    if (id === conversationId) startNew()
  }

  function openConversation(id) {
    const conversation = conversations.find((c) => c.id === id)
    if (!conversation || id === conversationId) return
    leave()
    resumeConversation(id)
    setConversationId(id)
    setMessages(conversation.messages)
    if (isAudience(conversation.audience)) chooseAudience(conversation.audience)
  }

  // The latest question asked in this voice session, and its answer.
  let voiceTurn = null
  for (let i = messages.length - 1; i >= voiceFrom; i--) {
    if (messages[i].role === 'user') {
      voiceTurn = { question: messages[i], answer: messages[i + 1] }
      break
    }
  }

  const empty = messages.length === 0

  const composer = (
    <Composer
      value={input}
      onChange={setInput}
      onSubmit={() => sendTyped(input)}
      onVoice={openVoice}
      onError={setError}
      draftTurn={() => draftTurn.current}
      speaker={speaker}
      busy={loading}
      voiceAvailable={voiceAvailable}
      rows={empty ? 2 : 1}
      placeholder={
        !empty
          ? 'Reply to Helvox…'
          : audience === 'expert'
            ? 'Plot, zone, regulation article, procedure, affordability…'
            : 'Ask about a procedure, a plot, a permit… in your own language'
      }
      modelPicker={<ModelPicker health={health} models={models} value={model} onChange={chooseModel} />}
    />
  )

  const signInBox = signInNeeded && (
    <p className="error" role="status">
      Helvox is open to signed-in users. <a href={LOGIN_URL}>Sign in with AGOV</a>
    </p>
  )

  const errorBox = error && (
    <p className="error" role="alert">
      {error}
    </p>
  )

  if (!authReady) return <div className="app" />
  if (!user && !demo) return <SignIn health={health} error={error} onDemo={() => chooseDemo(true)} />

  return (
    <div className={`app ${empty ? 'is-empty' : ''}`}>
      <Sidebar
        open={sidebarOpen}
        onToggle={() => setSidebarOpen((o) => !o)}
        conversations={conversations}
        activeId={empty ? null : conversationId}
        onSelect={openConversation}
        onNew={startNew}
        onDelete={deleteConversation}
        auth={{ configured: Boolean(health?.auth_configured), user, demo }}
        onSignIn={() => chooseDemo(false)}
      />

      <div className="page">
        {empty ? (
          <>
            <main className="home">
              <div className="home-inner">
                <div className="home-brand">
                  <h1 className="home-logo">
                    <Logo />
                  </h1>
                  <p className="home-lede">How can I help you?</p>
                </div>
                <AudienceSwitch value={audience} onChange={chooseAudience} detailed />
                <Topics onAsk={sendTyped} />
                {signInBox}
                {errorBox}
                {composer}
              </div>
            </main>
            <footer className="home-footer">
              Answers grounded in official public data, with sources cited. Indicative information, not
              legally binding.
            </footer>
          </>
        ) : (
          <>
            <header className="chat-header">
              <button
                type="button"
                className="logo-btn"
                onClick={startNew}
                aria-label="New conversation"
                title="New conversation"
              >
                <Logo className="chat-logo" />
              </button>
              <div className="chat-header-side">
                <AudienceSwitch value={audience} onChange={chooseAudience} />
              </div>
            </header>
            <main className="chat">
              <div className="thread">
                {messages.map((message, i) =>
                  message.role === 'user' ? (
                    <div key={i} className="msg user">
                      {message.via === 'voice' && (
                        <span className="via">
                          <Icon name="mic" size={13} /> Spoken question
                        </span>
                      )}
                      <p>{message.content}</p>
                    </div>
                  ) : (
                    <Answer
                      key={i}
                      message={message}
                      speaking={speakingIndex === i}
                      onReadAloud={voiceAvailable && !voiceOpen ? () => readAloud(i) : null}
                      onAppMessage={sendTyped}
                    />
                  ),
                )}
              </div>
            </main>
            <div className="dock">
              {signInBox}
              {errorBox}
              {composer}
              <p className="dock-note">Helvox can make mistakes: check with the commune before any decision.</p>
            </div>
          </>
        )}
      </div>

      {voiceOpen && (
        <VoiceMode
          ask={(text, language, turnId) => ask(text, { via: 'voice', language, turnId })}
          speaker={speaker}
          writing={Boolean(loading && messages.at(-1)?.raw)}
          onClose={() => setVoiceOpen(false)}
          turn={voiceTurn}
          modelName={modelLabel(model)}
        />
      )}
    </div>
  )
}

/** The demo example questions. */
function Topics({ onAsk }) {
  return (
    <div className="topics">
      <ul className="topic-questions" aria-label="Examples">
        {DEMO_QUESTIONS.map(([lang, q]) => (
          <li key={q}>
            <button type="button" className="topic-question" onClick={() => onAsk(q)} lang={lang}>
              <Icon name="arrowUpRight" size={16} />
              <span className="topic-question-text">{q}</span>
              <span className="q-lang" aria-hidden="true">
                {lang.toUpperCase()}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
