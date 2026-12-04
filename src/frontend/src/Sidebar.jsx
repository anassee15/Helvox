import { Mark } from './brand.jsx'
import { Icon } from './icons.jsx'

/**
 * Conversation history. Open: the full panel; closed: a narrow rail with the toggle
 * and the new-conversation button. On narrow screens the open panel covers the page.
 */
export default function Sidebar({ open, onToggle, conversations, activeId, onSelect, onNew, onDelete }) {
  if (!open) {
    return (
      <aside className="sidebar rail" aria-label="Historique des conversations">
        <button
          type="button"
          className="side-btn"
          onClick={onToggle}
          aria-label="Afficher l’historique"
          title="Afficher l’historique"
          aria-expanded="false"
        >
          <Icon name="panel" size={18} />
        </button>
        <button
          type="button"
          className="new-dot"
          onClick={onNew}
          aria-label="Nouvelle conversation"
          title="Nouvelle conversation"
        >
          <Icon name="plus" size={14} strokeWidth={2.4} />
        </button>
      </aside>
    )
  }

  return (
    <>
      <button type="button" className="sidebar-backdrop" onClick={onToggle} aria-label="Fermer l’historique" tabIndex={-1} />
      <aside className="sidebar open" aria-label="Historique des conversations">
        <div className="sidebar-top">
          <button type="button" className="logo-btn" onClick={onNew} aria-label="Nouvelle conversation" title="Nouvelle conversation">
            <Mark size={28} />
          </button>
          <button
            type="button"
            className="side-btn"
            onClick={onToggle}
            aria-label="Masquer l’historique"
            title="Masquer l’historique"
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

        <p className="side-heading">Récents</p>
        <nav className="side-list" aria-label="Conversations récentes">
          {conversations.length === 0 ? (
            <p className="side-empty">Vos conversations apparaîtront ici.</p>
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
                  aria-label={`Supprimer la conversation « ${c.title} »`}
                  title="Supprimer cette conversation"
                >
                  <Icon name="trash" size={15} />
                </button>
              </div>
            ))
          )}
        </nav>

        <p className="side-privacy">
          <Icon name="lock" size={14} />
          Historique gardé dans ce navigateur, jamais sur un serveur.
        </p>
      </aside>
    </>
  )
}
