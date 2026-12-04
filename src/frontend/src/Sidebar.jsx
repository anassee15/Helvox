import { Mark } from './brand.jsx'
import { Icon } from './icons.jsx'

/**
 * Conversation history. Open: the full panel; closed: a narrow rail with the toggle
 * and the new-conversation button. On narrow screens the open panel covers the page.
 */
export default function Sidebar({ open, onToggle, conversations, activeId, onSelect, onNew, onDelete }) {
  if (!open) {
    return (
      <aside className="sidebar rail" aria-label="Conversation history">
        <button
          type="button"
          className="side-btn"
          onClick={onToggle}
          aria-label="Show history"
          title="Show history"
          aria-expanded="false"
        >
          <Icon name="panel" size={18} />
        </button>
        <button
          type="button"
          className="new-dot"
          onClick={onNew}
          aria-label="New conversation"
          title="New conversation"
        >
          <Icon name="plus" size={14} strokeWidth={2.4} />
        </button>
      </aside>
    )
  }

  return (
    <>
      <button type="button" className="sidebar-backdrop" onClick={onToggle} aria-label="Close history" tabIndex={-1} />
      <aside className="sidebar open" aria-label="Conversation history">
        <div className="sidebar-top">
          <button type="button" className="logo-btn" onClick={onNew} aria-label="New conversation" title="New conversation">
            <Mark size={28} />
          </button>
          <button
            type="button"
            className="side-btn"
            onClick={onToggle}
            aria-label="Hide history"
            title="Hide history"
            aria-expanded="true"
          >
            <Icon name="panel" size={18} />
          </button>
        </div>

        <button type="button" className="side-new" onClick={onNew}>
          <span className="new-dot" aria-hidden="true">
            <Icon name="plus" size={14} strokeWidth={2.4} />
          </span>
          Nouvelle conversation
        </button>

        <p className="side-heading">Recent</p>
        <nav className="side-list" aria-label="Recent conversations">
          {conversations.length === 0 ? (
            <p className="side-empty">Your conversations will appear here.</p>
          ) : (
            conversations.map((c) => (
              <div key={c.id} className="side-row" aria-current={c.id === activeId ? 'page' : undefined}>
                <button type="button" className="side-item" onClick={() => onSelect(c.id)} title={c.title}>
                  {c.title}
                </button>
                <button
                  type="button"
                  className="side-delete"
                  onClick={() => onDelete(c.id)}
                  aria-label={`Delete the conversation “${c.title}”`}
                  title="Delete this conversation"
                >
                  <Icon name="trash" size={15} />
                </button>
              </div>
            ))
          )}
        </nav>

        <p className="side-privacy">
          <Icon name="lock" size={14} />
          History is kept in your browser.
        </p>
      </aside>
    </>
  )
}
