// Conversation history, kept in this browser's localStorage only: questions can hold an
// address or an income, so they are never stored on a server.

const KEY = 'helvox.conversations'
const MAX_CONVERSATIONS = 30
const TITLE_LENGTH = 80

/** [{ id, title, messages, updatedAt }], most recent first. */
export function loadConversations() {
  try {
    const list = JSON.parse(localStorage.getItem(KEY))
    return Array.isArray(list) ? list : []
  } catch {
    return [] // private mode or corrupted data: start empty
  }
}

export function saveConversations(list) {
  try {
    localStorage.setItem(KEY, JSON.stringify(list.slice(0, MAX_CONVERSATIONS)))
  } catch {
    /* quota or private mode: the history lasts for the page only */
  }
}

/** The conversation's first question, as its title. */
export function titleOf(messages) {
  const first = messages.find((m) => m.role === 'user')?.content ?? 'Conversation'
  const line = first.replace(/\s+/g, ' ').trim()
  return line.length > TITLE_LENGTH ? `${line.slice(0, TITLE_LENGTH)}…` : line
}

/** Puts the conversation first in the list, replacing its older version. */
export function upsertConversation(list, conversation) {
  return [conversation, ...list.filter((c) => c.id !== conversation.id)].slice(0, MAX_CONVERSATIONS)
}
