import { useEffect, useRef, useState } from 'react'
import { transcribe } from './api.js'
import alphorn from './assets/alphorn.png'
import { Mic } from './audio.js'
import { Icon } from './icons.jsx'

// Limit of one message in the /chat request (see backend/schemas.py).
export const MAX_LENGTH = 4000

/** "swiss-ai/Apertus-v1.5-70B" -> "Apertus 1.5 · 70B" */
export function modelLabel(id) {
  if (!id) return ''
  return id
    .split('/')
    .pop()
    .replace(/[-_]v?(\d+(?:\.\d+)*)(?=[-_]|$)/i, ' $1')
    .replace(/[-_](\d+(?:\.\d+)?[BM])$/i, ' · $1')
    .replace(/[-_]+/g, ' ')
}

/**
 * Text box with dictation (mic) and, when empty, the button that starts the live voice
 * conversation. The alphorn player of the logo stands on its frame.
 */
export function Composer({
  value,
  onChange,
  onSubmit,
  onVoice,
  onError,
  draftTurn, // () => the turn id of the message being written (see api.newTurn)
  speaker,
  busy,
  voiceAvailable,
  modelPicker,
  rows = 1,
  placeholder = 'Posez votre question…',
}) {
  const [dictation, setDictation] = useState(null) // null | 'recording' | 'transcribing'
  const textRef = useRef(null)
  const meterRef = useRef(null)
  const recordingRef = useRef(null)

  // Grow with the text, up to the CSS max-height.
  useEffect(() => {
    const el = textRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight}px`
  }, [value])

  useEffect(() => () => recordingRef.current?.cancel(), [])

  async function startDictation() {
    const ctx = speaker.unlock() // still inside the click
    let mic
    try {
      mic = await Mic.open(ctx)
    } catch {
      onError('Le micro n’est pas accessible. Autorisez-le dans le navigateur.')
      return
    }
    const recording = mic.record()
    let frame
    const tick = () => {
      frame = requestAnimationFrame(tick)
      meterRef.current?.style.setProperty('--level', Math.min(mic.level() * 9, 1).toFixed(3))
    }
    tick()
    const cleanup = () => {
      cancelAnimationFrame(frame)
      mic.close()
    }
    recordingRef.current = {
      stop: async () => {
        const blob = await recording.stop()
        cleanup()
        return blob
      },
      cancel: () => {
        recording.cancel()
        cleanup()
      },
    }
    setDictation('recording')
  }

  async function stopDictation() {
    const recording = recordingRef.current
    recordingRef.current = null
    if (!recording) return
    setDictation('transcribing')
    try {
      const { text } = await transcribe(await recording.stop(), { turnId: draftTurn() })
      if (text) onChange(value ? `${value.trimEnd()} ${text}` : text)
    } catch {
      onError('La transcription a échoué. Réessayez ou écrivez votre question.')
    } finally {
      setDictation(null)
      textRef.current?.focus()
    }
  }

  function cancelDictation() {
    recordingRef.current?.cancel()
    recordingRef.current = null
    setDictation(null)
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      onSubmit()
    }
    if (event.key === 'Escape' && dictation === 'recording') cancelDictation()
  }

  const hasText = value.trim().length > 0
  const recording = dictation === 'recording'

  return (
    <form
      className={`composer ${dictation ? 'dictating' : ''}`}
      onSubmit={(e) => {
        e.preventDefault()
        onSubmit()
      }}
    >
      <img className="composer-alphorn" src={alphorn} alt="" aria-hidden="true" />

      {recording ? (
        <div className="dictation" ref={meterRef}>
          <span className="rec-dot" />
          <span className="meter">
            {Array.from({ length: 24 }, (_, i) => (
              <i key={i} style={{ '--i': i }} />
            ))}
          </span>
          <span className="dictation-label">Je vous écoute… cliquez sur ✓ pour terminer</span>
        </div>
      ) : (
        <textarea
          ref={textRef}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={dictation === 'transcribing' ? 'Transcription…' : placeholder}
          aria-label="Votre question"
          maxLength={MAX_LENGTH}
          rows={rows}
          autoFocus
          disabled={dictation === 'transcribing'}
        />
      )}

      <div className="composer-bar">
        <div className="composer-side">
          {recording ? (
            <button type="button" className="square-btn" onClick={cancelDictation} aria-label="Annuler la dictée" title="Annuler">
              <Icon name="close" size={18} />
            </button>
          ) : (
            voiceAvailable && (
              <button
                type="button"
                className="square-btn"
                onClick={startDictation}
                disabled={dictation === 'transcribing'}
                aria-label="Dicter votre question"
                title="Dicter"
              >
                <Icon name="mic" size={18} />
              </button>
            )
          )}
        </div>

        <div className="composer-side">
          {modelPicker}
          {recording ? (
            <button type="button" className="send-btn" onClick={stopDictation} aria-label="Terminer la dictée" title="Terminer">
              <Icon name="check" size={18} strokeWidth={2.2} />
            </button>
          ) : hasText || !voiceAvailable ? (
            <button type="submit" className="send-btn" disabled={busy || !hasText} aria-label="Envoyer" title="Envoyer (Entrée)">
              <Icon name="send" size={18} strokeWidth={2} />
            </button>
          ) : (
            <button
              type="button"
              className="voice-btn"
              onClick={onVoice}
              disabled={busy || dictation === 'transcribing'}
              aria-label="Passer en mode vocal"
              title="Conversation vocale"
            >
              <Icon name="wave" size={18} strokeWidth={2} />
            </button>
          )}
        </div>
      </div>
    </form>
  )
}

/** Model choice, shown in the composer. Also tells whether the language model is reachable. */
export function ModelPicker({ health, models, value, onChange }) {
  const [open, setOpen] = useState(false)
  const rootRef = useRef(null)
  const buttonRef = useRef(null)
  const menuRef = useRef(null)

  const state = health === undefined ? 'pending' : health?.llm_configured ? 'ok' : 'down'
  const label = health === undefined ? 'Connexion…' : health === null ? 'Serveur hors ligne' : modelLabel(value)
  const statusText = {
    pending: 'Connexion au serveur…',
    ok: 'Connecté',
    down: health === null ? 'Serveur hors ligne' : 'Clé API manquante',
  }[state]

  useEffect(() => {
    if (!open) return
    // Focus the chosen model, so the arrow keys start from it.
    const items = [...(menuRef.current?.querySelectorAll('[role="option"]') ?? [])]
    ;(items.find((item) => item.getAttribute('aria-selected') === 'true') ?? items[0])?.focus()
    const onPointer = (e) => {
      if (!rootRef.current?.contains(e.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', onPointer)
    return () => document.removeEventListener('pointerdown', onPointer)
  }, [open])

  function close() {
    setOpen(false)
    buttonRef.current?.focus()
  }

  function onMenuKey(e) {
    if (e.key === 'Escape') {
      e.preventDefault()
      e.stopPropagation()
      close()
      return
    }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      const items = [...menuRef.current.querySelectorAll('[role="option"]')]
      const i = items.indexOf(document.activeElement)
      const step = e.key === 'ArrowDown' ? 1 : -1
      items[(i + step + items.length) % items.length]?.focus()
    }
    if (e.key === 'Tab') setOpen(false)
  }

  return (
    <div className="model-picker" ref={rootRef}>
      <button
        type="button"
        ref={buttonRef}
        className="model-btn"
        onClick={() => setOpen((o) => !o)}
        disabled={!health}
        aria-haspopup="listbox"
        aria-expanded={open}
        title={health ? `Choisir le modèle de langage (${value}, ${statusText})` : statusText}
      >
        <span className={`status-dot ${state}`} aria-hidden="true" />
        <span className="model-name">{label}</span>
        {health && <Icon name="chevron" size={14} />}
      </button>

      {open && (
        <div className="menu" ref={menuRef} onKeyDown={onMenuKey}>
          <p className="menu-title">Modèle de langage</p>
          <div role="listbox" aria-label="Modèle de langage">
            {models.map((id) => (
              <button
                key={id}
                type="button"
                role="option"
                aria-selected={id === value}
                className="menu-item"
                onClick={() => {
                  onChange(id)
                  close()
                }}
              >
                <span className="menu-item-text">
                  <span className="menu-item-name">
                    {modelLabel(id)}
                    {id === health.llm_model && <span className="tag">par défaut</span>}
                  </span>
                  <span className="menu-item-id">{id}</span>
                </span>
                {id === value && <Icon name="check" size={16} />}
              </button>
            ))}
          </div>
          <p className="menu-status">
            <span className={`status-dot ${state}`} aria-hidden="true" /> {statusText}
          </p>
        </div>
      )}
    </div>
  )
}
