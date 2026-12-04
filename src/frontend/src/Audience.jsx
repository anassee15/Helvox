// Who Helvox answers: a private person gets plain words and next steps, an expert
// (architect, notary, commune official…) a detailed answer with every reference.
// Sent as `audience` with each chat request (see backend/schemas.py).

export const AUDIENCES = [
  {
    id: 'citizen',
    label: 'Individual',
    description: 'Plain explanations and next steps',
    tag: 'Answer for individuals',
  },
  {
    id: 'expert',
    label: 'Expert',
    description: 'Detailed answer, values and legal articles',
    tag: 'Answer for experts',
  },
]

export const DEFAULT_AUDIENCE = 'citizen'

export function isAudience(id) {
  return AUDIENCES.some((a) => a.id === id)
}

/** "Answer for experts": shown under an answer. */
export function audienceTag(id) {
  return AUDIENCES.find((a) => a.id === id)?.tag ?? ''
}

/**
 * Two-way switch between the audiences. `detailed` also shows each one's description
 * (welcome screen); the compact one sits in the conversation header.
 */
export function AudienceSwitch({ value, onChange, detailed = false }) {
  return (
    <div className={`audience ${detailed ? 'detailed' : ''}`} role="radiogroup" aria-label="Type of answer">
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
