import { Mark } from './brand.jsx'
import { LOGOUT_URL } from './api.js'
import { Icon } from './icons.jsx'

/**
 * Conversation history. Open: the full panel; closed: a narrow rail with the toggle
 * and the new-conversation button. On narrow screens the open panel covers the page.
 */
/**
 * AGOV account: the user's name and a sign-out link, or the demo mode and a way
 * back to the sign-in screen. `auth` is { configured, user, demo }.
 */
function Account({ auth, onSignIn }) {
  if (auth?.user) {
    const label = auth.user.name || auth.user.email || 'Signed in'
    return (
      <div className="side-account signed-in">
        <Icon name="user" size={16} />
        <span className="side-account-name" title={auth.user.email ?? label}>
          {label}
        </span>
        <a className="side-btn" href={LOGOUT_URL} aria-label="Sign out" title="Sign out">
          <Icon name="logout" size={16} />
        </a>
      </div>
    )
  }
  if (!auth?.demo) return null
  return (
    <button type="button" className="side-account" onClick={onSignIn} title="Back to the sign-in screen">
      <Icon name="user" size={16} />
      <span className="side-account-name">Demo mode · Sign in with AGOV</span>
    </button>
  )
}

export default function Sidebar({ open, onToggle, conversations, activeId, onSelect, onNew, onDelete, auth, onSignIn }) {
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
          New conversation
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

        <Account auth={auth} onSignIn={onSignIn} />

        <p className="side-privacy">
          <Icon name="lock" size={14} />
          History is kept in your browser.
        </p>
      </aside>
    </>
  )
}
