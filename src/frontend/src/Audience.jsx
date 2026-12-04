// Who Helvox answers: a private person gets plain words and next steps, an expert
// (architect, notary, commune official…) a detailed answer with every reference.
// Sent as `audience` with each chat request (see backend/schemas.py).

export const AUDIENCES = [
  {
    id: 'citizen',
    label: 'Particulier',
    description: 'Explications simples et prochaines étapes',
  },
  {
    id: 'expert',
    label: 'Expert',
    description: 'Réponse détaillée, valeurs et articles de loi',
  },
]

export const DEFAULT_AUDIENCE = 'citizen'

export function isAudience(id) {
  return AUDIENCES.some((a) => a.id === id)
}

export function audienceLabel(id) {
  return AUDIENCES.find((a) => a.id === id)?.label ?? ''
}

/**
 * Two-way switch between the audiences. `detailed` also shows each one's description
 * (welcome screen); the compact one sits in the conversation header.
 */
export function AudienceSwitch({ value, onChange, detailed = false }) {
  return (
    <div className={`audience ${detailed ? 'detailed' : ''}`} role="radiogroup" aria-label="Type de réponse">
      {AUDIENCES.map((a) => (
        <button
          key={a.id}
          type="button"
          role="radio"
          aria-checked={a.id === value}
          className="audience-option"
          onClick={() => onChange(a.id)}
          title={a.description}
        >
          <span className="audience-label">{a.label}</span>
          {detailed && <span className="audience-desc">{a.description}</span>}
        </button>
      ))}
    </div>
  )
}
