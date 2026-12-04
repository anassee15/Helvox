import { useEffect, useRef, useState } from 'react'
import Answer from './Answer.jsx'
import { transcribe } from './api.js'
import { Mic, speechLang } from './audio.js'
import { Logo, Mark } from './brand.jsx'
import { Icon } from './icons.jsx'
import { speechText } from './speechText.js'

// Voice activity detection, tuned for a noisy room: the threshold follows the noise floor.
const MIN_THRESHOLD = 0.012
const NOISE_FACTOR = 2.8
const SPEECH_MIN_MS = 250 // louder than the threshold this long = the user is speaking
const END_SILENCE_MS = 1300 // then this much silence ends the question
const MAX_TURN_MS = 30_000

// A written answer can take minutes to read aloud (lists of articles, distances).
// Voice mode speaks its opening sentences and the closing disclaimer, the screen shows the rest.
const SPOKEN_MAX_CHARS = 450
const SEE_SCREEN = {
  fra: 'Le détail et les sources sont affichés à l’écran.',
  deu: 'Die Details und Quellen sehen Sie auf dem Bildschirm.',
  ita: 'I dettagli e le fonti sono sullo schermo.',
  eng: 'The details and sources are on the screen.',
}

export function spokenVersion(text, language) {
  if (text.length <= SPOKEN_MAX_CHARS * 1.5) return text
  const paragraphs = text.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean)
  const closing = paragraphs.length > 1 && paragraphs.at(-1).length <= 320 ? paragraphs.pop() : ''
  const prose = paragraphs
    .join('\n')
    .split('\n')
    .filter((line) => !/^\s*([-•*]|\d+[.)])\s/.test(line)) // list items stay on screen
    .join(' ')
  // A sentence ends with . ! ? : before a capital letter ("Art. 96" is not an end).
  const sentences = prose.match(/.+?[.!?:](?=\s+[A-ZÀ-ÖØ-Þ«]|\s*$)/gs) ?? [prose]
  let opening = ''
  for (const sentence of sentences) {
    if (opening && opening.length + sentence.length > SPOKEN_MAX_CHARS) break
    opening += sentence
  }
  return [opening.trim().replace(/\s*:$/, '.'), SEE_SCREEN[language] ?? SEE_SCREEN.fra, closing]
    .filter(Boolean)
    .join(' ')
}

const PHASES = {
  starting: 'Activation du micro…',
  listening: 'Je vous écoute',
  transcribing: 'Transcription…',
  thinking: 'Recherche dans les sources officielles',
  speaking: 'Helvox répond',
  paused: 'Micro coupé',
  error: 'Un problème est survenu',
}

const HINTS = {
  listening: 'Parlez, puis marquez une pause pour envoyer.',
  transcribing: 'Votre question va s’afficher ci-dessus.',
  thinking: 'Les étapes s’affichent au-dessus. Comptez 20 à 40 secondes.',
  speaking: 'Touchez le cercle pour l’interrompre et reprendre la parole.',
  paused: 'Réactivez le micro, ou touchez le cercle, pour reprendre.',
  error: 'Touchez le cercle pour réessayer.',
}

const WRITING_HINT = 'La réponse s’affiche ci-dessus et sera lue dès qu’elle est complète.'

// What a tap on the round button does in each phase (none: the button does nothing).
const TAP_ACTIONS = {
  listening: 'Envoyer maintenant',
  speaking: 'Interrompre',
  paused: 'Reprendre',
  error: 'Réessayer',
}

/**
 * Live voice conversation, full screen: listen -> transcribe -> ask the agent -> speak
 * -> listen. `ask(text, language)` adds the turn to the chat and resolves with the
 * assistant message. `turn` is the latest spoken { question, answer }, shown as it
 * streams. `writing` is true once the answer text has started to stream.
 */
export default function VoiceMode({ ask, speaker, writing, onClose, turn, modelName }) {
  const [phase, setPhase] = useState('starting')
  const [error, setError] = useState('')
  const [elapsed, setElapsed] = useState(0)
  const [notice, setNotice] = useState('')
  const orbRef = useRef(null)
  const mainRef = useRef(null)
  const askRef = useRef(ask)
  askRef.current = ask
  // Mutable session state read by the animation loop and the async turn.
  const session = useRef(null)

  useEffect(() => {
    const s = {
      closed: false,
      phase: 'starting',
      mic: null,
      recording: null,
      listenToken: 0,
      language: 'fra',
    }
    session.current = s

    const go = (next) => {
      s.phase = next
      if (!s.closed) setPhase(next)
    }
    s.go = go

    // The microphone is open only while listening. On macOS an open mic with echo
    // cancellation turns on the system's voice processing, which ducks the page's own
    // audio, and Bluetooth headsets switch to their call mode: Helvox would be inaudible.
    s.releaseMic = () => {
      s.recording?.cancel()
      s.recording = null
      s.mic?.close()
      s.mic = null
    }

    s.listen = async () => {
      if (s.closed) return
      const token = ++s.listenToken // a newer listen() or a mute cancels this one
      s.recording?.cancel()
      s.recording = null
      Object.assign(s, { speechStart: 0, lastVoice: 0, heard: false, floor: 0.008 })
      go(s.micOpenedOnce ? 'listening' : 'starting')
      if (!s.mic) {
        let mic
        try {
          mic = await Mic.open(speaker.unlock())
        } catch {
          if (token !== s.listenToken || s.closed) return
          setError('Le micro n’est pas accessible. Autorisez-le dans le navigateur, ou écrivez votre question.')
          return go('error')
        }
        if (s.closed || token !== s.listenToken || s.mic) return mic.close()
        s.mic = mic
        s.micOpenedOnce = true
      }
      if (token !== s.listenToken) return
      s.recording = s.mic.record()
      s.turnStart = performance.now()
      go('listening')
    }

    s.finishTurn = async () => {
      const recording = s.recording
      s.recording = null
      if (!recording || s.phase !== 'listening') return
      if (!s.heard) {
        recording.cancel()
        return s.listen()
      }
      go('transcribing')
      try {
        const blob = await recording.stop()
        s.releaseMic()
        const { text, language } = await transcribe(blob)
        if (s.closed || s.phase !== 'transcribing') return // muted meanwhile
        if (!text?.trim()) return s.listen()
        s.language = language ?? s.language
        go('thinking')
        const answer = await askRef.current(text.trim(), s.language)
        if (s.closed || s.phase !== 'thinking') return // muted meanwhile: show the answer, don't speak
        go('speaking')
        setNotice('')
        const voice = await speaker.say(speechText(spokenVersion(answer.content, s.language)), speechLang(s.language))
        if (voice === 'browser') setNotice('Voix ElevenLabs indisponible : réponse lue par la voix du navigateur.')
        if (voice === 'none') setNotice('Lecture audio impossible dans ce navigateur : la réponse est affichée ci-dessus.')
        if (!s.closed && s.phase === 'speaking') s.listen()
      } catch (e) {
        if (s.closed) return
        setError(
          s.phase === 'transcribing'
            ? 'La transcription a échoué. Réessayez, ou écrivez votre question.'
            : 'Helvox n’a pas pu répondre. Réessayez dans un instant.',
        )
        console.error(e)
        go('error')
      }
    }

    // One loop for the orb animation and the voice activity detection.
    let frame
    let smooth = 0
    const tick = () => {
      frame = requestAnimationFrame(tick)
      const now = performance.now()
      let level = 0
      if (s.phase === 'listening' && s.recording) {
        level = s.mic.level()
        const threshold = Math.max(MIN_THRESHOLD, s.floor * NOISE_FACTOR)
        if (level > threshold) {
          s.speechStart ||= now
          s.lastVoice = now
          if (now - s.speechStart > SPEECH_MIN_MS) s.heard = true
        } else {
          s.speechStart = 0
          s.floor = level < s.floor ? level : s.floor * 0.98 + level * 0.02
        }
        const silence = s.heard && now - s.lastVoice > END_SILENCE_MS
        if (silence || (s.heard && now - s.turnStart > MAX_TURN_MS)) s.finishTurn()
      } else if (s.phase === 'speaking') {
        level = speaker.level()
      }
      smooth = smooth * 0.75 + level * 0.25
      orbRef.current?.style.setProperty('--level', Math.min(smooth * 9, 1).toFixed(3))
    }
    frame = requestAnimationFrame(tick)

    s.listen()

    return () => {
      s.closed = true
      cancelAnimationFrame(frame)
      s.releaseMic()
      speaker.stop()
    }
  }, [speaker])

  // The page underneath must not scroll behind the voice screen.
  useEffect(() => {
    const { overflow } = document.body.style
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = overflow
    }
  }, [])

  // Follow the answer as it streams, unless the user scrolled up to read.
  useEffect(() => {
    const el = mainRef.current
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 200) el.scrollTop = el.scrollHeight
  }, [turn])

  // The agent takes 20-40 s: show that it is still working.
  useEffect(() => {
    if (phase !== 'thinking') return
    setElapsed(0)
    const started = Date.now()
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [phase])

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') onClose()
      if (e.key === ' ' && e.target === document.body) {
        e.preventDefault()
        tapOrb()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  function tapOrb() {
    const s = session.current
    if (!s) return
    if (s.phase === 'listening') {
      if (s.heard) s.finishTurn()
    } else if (s.phase === 'speaking') {
      speaker.stop()
      s.listen()
    } else if (s.phase === 'paused' || s.phase === 'error') {
      setError('')
      s.listen()
    }
  }

  function toggleMute() {
    const s = session.current
    if (!s) return
    if (s.phase === 'paused') {
      s.listen()
    } else {
      s.listenToken++ // cancels a listen() still opening the mic
      speaker.stop()
      s.releaseMic()
      s.go('paused')
    }
  }

  const answering = phase === 'thinking' && writing
  const label = answering ? 'Helvox rédige sa réponse' : PHASES[phase]
  const message = error || notice || (answering ? WRITING_HINT : HINTS[phase])
  const tapAction = TAP_ACTIONS[phase]

  const muted = phase === 'paused'

  return (
    <div className={`voice-screen ${phase}`} role="dialog" aria-modal="true" aria-label="Conversation vocale">
      <header className="voice-header">
        <Logo className="voice-logo" />
        <div className="voice-meta">
          <span className="voice-live">
            <span className="voice-live-dot" aria-hidden="true" />
            Mode vocal
          </span>
          {modelName && <span>{modelName}</span>}
        </div>
      </header>

      <main className="voice-main" ref={mainRef}>
        <div className="voice-turn">
          {turn ? (
            <>
              <div className="msg user large">
                <span className="via">Vous, à voix haute</span>
                <p>{turn.question.content}</p>
              </div>
              {turn.answer && <Answer message={turn.answer} large />}
            </>
          ) : (
            <p className="voice-intro">
              Posez votre question à voix haute, dans votre langue.
              <br />
              Par exemple : « Puis-je construire au chemin des Fleurettes 12 ? »
            </p>
          )}
        </div>
      </main>

      <section className="voice-controls" aria-label="Commandes vocales">
        <div className="voice-buttons">
          <button
            type="button"
            className={`round-btn ${muted ? 'active' : ''}`}
            onClick={toggleMute}
            disabled={phase === 'starting' || phase === 'error'}
            aria-pressed={muted}
            aria-label={muted ? 'Réactiver le micro' : 'Couper le micro'}
            title={muted ? 'Réactiver le micro' : 'Couper le micro'}
          >
            <Icon name={muted ? 'micOff' : 'mic'} size={20} />
          </button>

          <button
            type="button"
            ref={orbRef}
            className="voice-orb"
            onClick={tapOrb}
            aria-label={tapAction ?? label}
            title={tapAction}
          >
            <span className="orb-ring" aria-hidden="true" />
            <span className="orb-ring r2" aria-hidden="true" />
            {phase === 'error' ? <Icon name="retry" size={36} /> : <Mark className="orb-mark" size={52} />}
          </button>

          <button
            type="button"
            className="round-btn end"
            onClick={onClose}
            aria-label="Terminer la conversation vocale"
            title="Terminer (Échap)"
          >
            <Icon name="close" size={20} strokeWidth={2} />
          </button>
        </div>

        <div className="voice-status" aria-live="polite">
          <p className="voice-phase">
            {label}
            {phase === 'thinking' && <span className="elapsed"> · {elapsed} s</span>}
          </p>
          {message && <p className={error || notice ? 'voice-error' : 'voice-hint'}>{message}</p>}
        </div>

        <p className="voice-note">
          Voix traitée par ElevenLabs pour la démo · Raisonnement sur Apertus, infrastructure publique ·
          Informations indicatives
        </p>
      </section>
    </div>
  )
}
