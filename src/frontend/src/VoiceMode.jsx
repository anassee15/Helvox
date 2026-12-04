import { useEffect, useRef, useState } from 'react'
import { transcribe } from './api.js'
import { Mic, speechLang } from './audio.js'
import { Icon } from './icons.jsx'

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
  thinking: 'Helvox consulte les sources officielles',
  speaking: 'Helvox répond',
  paused: 'Micro coupé',
  error: 'Un problème est survenu',
}

const HINTS = {
  listening: 'Parlez, puis marquez une pause. Touchez le cercle pour envoyer tout de suite.',
  thinking: 'Cadastre, restrictions et règlement communal : comptez 20 à 40 secondes.',
  speaking: 'Touchez le cercle pour interrompre.',
  paused: 'Touchez le cercle pour reprendre.',
}

/**
 * Full-screen voice conversation: listen -> transcribe -> ask the agent -> speak -> listen.
 * `ask(text, language)` adds the turn to the chat and resolves with the assistant message.
 */
export default function VoiceMode({ ask, speaker, onClose }) {
  const [phase, setPhase] = useState('starting')
  const [heard, setHeard] = useState('')
  const [reply, setReply] = useState('')
  const [error, setError] = useState('')
  const [elapsed, setElapsed] = useState(0)
  const [notice, setNotice] = useState('')
  const orbRef = useRef(null)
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
        setHeard(text.trim())
        setReply('')
        go('thinking')
        const answer = await askRef.current(text.trim(), s.language)
        if (s.closed) return
        setReply(answer.content)
        if (s.phase !== 'thinking') return // muted meanwhile: show the answer, don't speak
        go('speaking')
        setNotice('')
        const voice = await speaker.say(spokenVersion(answer.content, s.language), speechLang(s.language))
        if (voice === 'browser') setNotice('Voix ElevenLabs indisponible : réponse lue par la voix du navigateur.')
        if (voice === 'none') setNotice('Lecture audio impossible dans ce navigateur. La réponse est affichée ci-dessous.')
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

  const hint = HINTS[phase]

  return (
    <div className="voice" role="dialog" aria-modal="true" aria-label="Conversation vocale">
      <div className="voice-top">
        <span className="voice-badge">
          <span className="dot" /> Mode vocal
        </span>
        <button type="button" className="icon-btn" onClick={onClose} aria-label="Fermer le mode vocal">
          <Icon name="close" />
        </button>
      </div>

      <div className="voice-stage">
        <button
          type="button"
          ref={orbRef}
          className={`orb ${phase}`}
          onClick={tapOrb}
          aria-label={hint ?? PHASES[phase]}
        >
          <span className="orb-ring" />
          <span className="orb-ring r2" />
          <span className="orb-core" />
        </button>

        <p className="voice-phase" aria-live="polite">
          {PHASES[phase]}
          {phase === 'thinking' && <span className="elapsed"> · {elapsed} s</span>}
        </p>
        {error ? <p className="voice-error">{error}</p> : hint && <p className="voice-hint">{hint}</p>}
        {notice && <p className="voice-error">{notice}</p>}

        <div className="voice-captions">
          {heard && <p className="caption-user">« {heard} »</p>}
          {reply && <p className="caption-reply">{reply}</p>}
        </div>
      </div>

      <div className="voice-controls">
        <button
          type="button"
          className={`round-btn ${phase === 'paused' ? 'active' : ''}`}
          onClick={toggleMute}
          disabled={phase === 'starting' || phase === 'error'}
          aria-label={phase === 'paused' ? 'Réactiver le micro' : 'Couper le micro'}
          title={phase === 'paused' ? 'Réactiver le micro' : 'Couper le micro'}
        >
          <Icon name={phase === 'paused' ? 'micOff' : 'mic'} />
        </button>
        <button type="button" className="round-btn end" onClick={onClose} aria-label="Terminer" title="Terminer">
          <Icon name="close" />
        </button>
      </div>

      <p className="voice-note">
        Voix traitée par ElevenLabs pour la démo. Le raisonnement reste sur l’infrastructure publique
        (Apertus).
      </p>
    </div>
  )
}
