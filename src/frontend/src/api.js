// The answer streams: give up when nothing arrives for longer than the backend's
// LLM timeout with its one retry (a tool step sends no event while it runs)…
const CHAT_IDLE_TIMEOUT_MS = 65_000
// …or when the whole answer takes longer than this.
const CHAT_TIMEOUT_MS = 180_000
// ElevenLabs calls time out after 30 s on the backend.
const SPEECH_TIMEOUT_MS = 35_000

// One random id per conversation, sent with chat and speech calls: Langfuse groups
// them in one session. A new conversation gets a new id.
let conversationId = crypto.randomUUID()

/** Starts a new conversation and returns its id. */
export function newConversation() {
  conversationId = crypto.randomUUID()
  return conversationId
}

/** Continues a conversation from the history (its calls join the same session). */
export function resumeConversation(id) {
  conversationId = id
}

export function currentConversation() {
  return conversationId
}

/**
 * A new id for one question and its answer. Sent with the speech-to-text of the
 * question, the chat request and the text-to-speech of the answer, it puts the
 * ElevenLabs calls in the Langfuse trace of that message.
 */
export function newTurn() {
  return crypto.randomUUID()
}

async function request(path, { turnId, ...options } = {}, timeoutMs = 5_000) {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: {
      ...options.headers,
      'X-Conversation-Id': conversationId,
      ...(turnId && { 'X-Turn-Id': turnId }),
    },
    signal: AbortSignal.any(
      [AbortSignal.timeout(timeoutMs), options.signal].filter(Boolean),
    ),
  })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response
}

// AGOV sign-in: full-page navigations, the backend redirects to AGOV and back.
export const LOGIN_URL = '/api/auth/login'
export const LOGOUT_URL = '/api/auth/logout'

/** The signed-in user { sub, name, email }, or null when nobody is signed in. */
export async function getMe() {
  try {
    return await (await request('/auth/me')).json()
  } catch (e) {
    if (e.message === 'HTTP 401') return null
    throw e
  }
}

export async function getHealth() {
  return (await request('/health')).json()
}

/**
 * Asks the agent and reads its answer as it streams (Server-Sent Events).
 * onEvent gets each event: tool_start, tool_end, delta, reset (see backend agent).
 * `model` is one of /health's llm_models (undefined: the server's default),
 * `turnId` the turn's id from newTurn(), `audience` 'citizen' or 'expert' (see Audience.jsx),
 * `voice` true for a spoken question: the reply then starts with a <voice> summary to say.
 * Resolves with the final { reply, sources, mode, tool_calls }.
 */
export async function streamChat({ messages, model, turnId, audience, voice = false }, onEvent, signal) {
  const idle = new AbortController()
  let timer
  const touch = () => {
    clearTimeout(timer)
    timer = setTimeout(
      () => idle.abort(new DOMException('no answer from the server', 'TimeoutError')),
      CHAT_IDLE_TIMEOUT_MS,
    )
  }
  touch()
  try {
    const response = await request(
      '/chat/stream',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages,
          model,
          audience,
          voice,
          conversation_id: conversationId,
          turn_id: turnId,
        }),
        signal: AbortSignal.any([idle.signal, signal].filter(Boolean)),
      },
      CHAT_TIMEOUT_MS,
    )
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
    let buffer = ''
    for (;;) {
      const { value, done } = await reader.read()
      if (done) throw new Error('the answer stream ended early')
      touch()
      buffer += value
      const blocks = buffer.split('\n\n')
      buffer = blocks.pop()
      for (const block of blocks) {
        const data = block
          .split('\n')
          .filter((line) => line.startsWith('data:'))
          .map((line) => line.slice(5).trimStart())
          .join('\n')
        if (!data) continue
        const event = JSON.parse(data)
        if (event.type === 'done') return event
        if (event.type === 'error') throw new Error('the server failed to answer')
        onEvent(event)
      }
    }
  } finally {
    clearTimeout(timer)
  }
}

/** Audio blob from MediaRecorder -> { text, language }. `turnId`: see newTurn(). */
export async function transcribe(blob, { signal, turnId } = {}) {
  const response = await request(
    '/stt',
    {
      method: 'POST',
      headers: { 'Content-Type': blob.type || 'audio/webm' },
      body: blob,
      signal,
      turnId,
    },
    SPEECH_TIMEOUT_MS,
  )
  return response.json()
}

/** Text -> MP3 blob. `turnId`: the turn of the answer being said, see newTurn(). */
export async function synthesize(text, { signal, turnId } = {}) {
  const response = await request(
    '/tts',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: text.slice(0, 8000) }),
      signal,
      turnId,
    },
    SPEECH_TIMEOUT_MS,
  )
  return response.blob()
}

// MCP Apps: Skilder's views (an App, a learned skill's card) render in sandboxed iframes.
// A page is about 0.8 MB and never changes for a URI: each is fetched once per page load.
const VIEW_RESOURCE_TIMEOUT_MS = 20_000
// The backend opens an MCP connection per call and Skilder answers within 45 s.
const VIEW_CALL_TIMEOUT_MS = 50_000
const viewPages = new Map()

/** A view's page: { html, csp, permissions, prefers_border }. */
export function getViewPage(uri) {
  if (!viewPages.has(uri)) {
    const page = request(`/apps/resource?uri=${encodeURIComponent(uri)}`, {}, VIEW_RESOURCE_TIMEOUT_MS)
      .then((response) => response.json())
    page.catch(() => viewPages.delete(uri)) // retried the next time a view needs it
    viewPages.set(uri, page)
  }
  return viewPages.get(uri)
}

/** A tool call made by a view (an App's button) -> the MCP CallToolResult. */
export async function callViewTool(name, args, sessionId) {
  const response = await request(
    '/apps/call',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, arguments: args ?? {}, session_id: sessionId }),
    },
    VIEW_CALL_TIMEOUT_MS,
  )
  return response.json()
}
