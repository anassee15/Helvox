// Slightly longer than the backend's LLM timeout, including its one retry.
const CHAT_TIMEOUT_MS = 65_000
// ElevenLabs calls time out after 30 s on the backend.
const SPEECH_TIMEOUT_MS = 35_000

// One random id per conversation, sent with chat and speech calls: Langfuse groups
// them in one session. A new conversation gets a new id.
let conversationId = crypto.randomUUID()

export function newConversation() {
  conversationId = crypto.randomUUID()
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

export async function sendChat(messages) {
  const response = await request(
    '/chat',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages, conversation_id: conversationId }),
    },
    CHAT_TIMEOUT_MS,
  )
  return response.json()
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
