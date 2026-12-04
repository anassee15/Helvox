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

async function request(path, options = {}, timeoutMs = 5_000) {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { ...options.headers, 'X-Conversation-Id': conversationId },
    signal: AbortSignal.any(
      [AbortSignal.timeout(timeoutMs), options.signal].filter(Boolean),
    ),
  })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response
}

export async function getHealth() {
  return (await request('/health')).json()
}

/**
 * Asks the agent and reads its answer as it streams (Server-Sent Events).
 * onEvent gets each event: tool_start, tool_end, delta, reset (see backend agent).
 * `model` is one of /health's llm_models (undefined: the server's default).
 * Resolves with the final { reply, sources, mode, tool_calls }.
 */
export async function streamChat({ messages, model }, onEvent, signal) {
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
        body: JSON.stringify({ messages, model, conversation_id: conversationId }),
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

/** Audio blob from MediaRecorder -> { text, language }. */
export async function transcribe(blob, signal) {
  const response = await request(
    '/stt',
    {
      method: 'POST',
      headers: { 'Content-Type': blob.type || 'audio/webm' },
      body: blob,
      signal,
    },
    SPEECH_TIMEOUT_MS,
  )
  return response.json()
}

/** Text -> MP3 blob. */
export async function synthesize(text, signal) {
  const response = await request(
    '/tts',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: text.slice(0, 8000) }),
      signal,
    },
    SPEECH_TIMEOUT_MS,
  )
  return response.blob()
}
