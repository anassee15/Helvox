// Browser audio for the voice features: microphone capture with a level meter,
// and playback of the answer (backend TTS, or the browser's own voice as a fallback).
import { synthesize } from './api.js'

const RECORDING_TYPES = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/webm']

// STT language (ISO 639-3) -> BCP 47 tag for the browser's fallback voice.
const SPEECH_LANGS = { fra: 'fr-CH', deu: 'de-CH', ita: 'it-CH', eng: 'en-GB', roh: 'de-CH' }

export function speechLang(code) {
  return SPEECH_LANGS[code] ?? 'fr-CH'
}

function rms(analyser, buffer) {
  analyser.getFloatTimeDomainData(buffer)
  let sum = 0
  for (const v of buffer) sum += v * v
  return Math.sqrt(sum / buffer.length)
}

export function micSupported() {
  return Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder)
}

/**
 * An open microphone: level meter plus any number of successive recordings.
 * `ctx` is the shared AudioContext unlocked during a click (Speaker.unlock): one
 * created later, outside the click, stays suspended in Safari and measures only silence.
 */
export class Mic {
  static async open(ctx) {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    })
    return new Mic(stream, ctx)
  }

  constructor(stream, ctx) {
    this.stream = stream
    this.analyser = ctx.createAnalyser()
    this.analyser.fftSize = 1024
    this.source = ctx.createMediaStreamSource(stream)
    this.source.connect(this.analyser)
    // Safari only processes nodes that lead to the output: connect through a muted gain.
    this.sink = ctx.createGain()
    this.sink.gain.value = 0
    this.analyser.connect(this.sink).connect(ctx.destination)
    this.buffer = new Float32Array(this.analyser.fftSize)
    this.mimeType = RECORDING_TYPES.find((t) => MediaRecorder.isTypeSupported(t)) ?? ''
  }

  level() {
    return rms(this.analyser, this.buffer)
  }

  /** Starts recording; `stop()` resolves with the audio blob, `cancel()` drops it. */
  record() {
    const recorder = new MediaRecorder(this.stream, this.mimeType ? { mimeType: this.mimeType } : {})
    const chunks = []
    recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data)
    const done = new Promise((resolve) => {
      recorder.onstop = () => resolve(new Blob(chunks, { type: recorder.mimeType || this.mimeType }))
    })
    recorder.start()
    return {
      stop: () => {
        if (recorder.state !== 'inactive') recorder.stop()
        return done
      },
      cancel: () => {
        recorder.onstop = null
        if (recorder.state !== 'inactive') recorder.stop()
      },
    }
  }

  close() {
    this.stream.getTracks().forEach((t) => t.stop())
    this.source.disconnect()
    this.sink.disconnect()
  }
}

// A 0.1 s silent WAV, played during the click to unlock the <audio> element.
function silentWav() {
  const samples = 4410
  const view = new DataView(new ArrayBuffer(44 + samples * 2))
  const text = (offset, value) => [...value].forEach((c, i) => view.setUint8(offset + i, c.charCodeAt(0)))
  text(0, 'RIFF')
  view.setUint32(4, 36 + samples * 2, true)
  text(8, 'WAVEfmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, 44100, true)
  view.setUint32(28, 44100 * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  text(36, 'data')
  view.setUint32(40, samples * 2, true)
  return URL.createObjectURL(new Blob([view], { type: 'audio/wav' }))
}

/**
 * Plays answers aloud, one at a time, through one plain <audio> element: the
 * browser's own media output, which follows output-device changes (a Bluetooth
 * headset switching mode, for example). The AudioContext only measures the mic.
 */
export class Speaker {
  constructor() {
    this.ctx = null
    this.audio = null
    this.stopCurrent = null
    this.turn = 0
  }

  /**
   * Call during a click: browsers only let audio start from a user gesture. Playing
   * silence on the element now lets the same element play the answer later.
   * Returns the AudioContext used by the microphone.
   */
  unlock() {
    if (!this.audio) {
      this.audio = new Audio()
      this.audio.src = silentWav()
      this.audio.play().catch((e) => console.warn('[Helvox] audio unlock failed:', e))
    }
    if (!this.ctx) this.ctx = new AudioContext()
    this.ctx.resume()
    return this.ctx
  }

  get speaking() {
    return this.stopCurrent !== null
  }

  // Drives the voice-mode orb while speaking: a gentle movement, not a measure.
  level() {
    return this.speaking ? 0.05 + 0.035 * Math.sin(performance.now() / 110) : 0
  }

  /**
   * Resolves once the text has been spoken, or as soon as `stop()` is called, with the
   * voice used: 'elevenlabs', 'browser' (fallback), 'none' (no audio) or 'stopped'.
   */
  async say(text, lang) {
    this.stop()
    this.unlock()
    const turn = ++this.turn
    const controller = new AbortController()
    const { signal } = controller
    this.stopCurrent = () => controller.abort()
    try {
      try {
        const blob = await synthesize(text, signal)
        if (!signal.aborted) await this.#play(blob, signal)
        return signal.aborted ? 'stopped' : 'elevenlabs'
      } catch (e) {
        if (signal.aborted) return 'stopped'
        console.warn('[Helvox] TTS playback failed, using the browser voice:', e)
        const spoken = await this.#sayLocally(text, lang, signal)
        return signal.aborted ? 'stopped' : spoken ? 'browser' : 'none'
      }
    } finally {
      if (this.turn === turn) this.stopCurrent = null
    }
  }

  stop() {
    const stop = this.stopCurrent
    this.stopCurrent = null
    stop?.()
  }

  // Resolves when the audio ends or is stopped; rejects if the browser refuses to play.
  async #play(blob, signal) {
    const audio = this.audio
    const url = URL.createObjectURL(blob)
    audio.src = url
    audio.muted = false
    audio.volume = 1
    try {
      await new Promise((resolve, reject) => {
        const done = () => {
          audio.onended = audio.onerror = null
          audio.pause()
          resolve()
        }
        audio.onended = done
        audio.onerror = () => reject(audio.error ?? new Error('audio element error'))
        signal.addEventListener('abort', done, { once: true })
        audio.play().then(
          () => console.info(`[Helvox] playing ${audio.duration.toFixed(1)} s of speech`),
          reject, // NotAllowedError (autoplay) or NotSupportedError
        )
      })
    } finally {
      URL.revokeObjectURL(url)
    }
  }

  // Fallback when the speech API is down: the browser's local voice. Resolves true if spoken.
  #sayLocally(text, lang, signal) {
    const synth = window.speechSynthesis
    // Chrome cuts long utterances: speak sentence by sentence.
    const sentences = text.replace(/https?:\/\/\S+/g, '').match(/[^.!?]+[.!?]*/g) ?? []
    if (!synth || !sentences.length) return Promise.resolve(false)
    return new Promise((resolve) => {
      const finish = (event) => {
        synth.cancel()
        resolve(event?.type !== 'error')
      }
      signal.addEventListener('abort', finish, { once: true })
      sentences.forEach((sentence, i) => {
        const utterance = new SpeechSynthesisUtterance(sentence.trim())
        utterance.lang = lang
        if (i === sentences.length - 1) utterance.onend = finish
        utterance.onerror = finish
        synth.speak(utterance)
      })
    })
  }
}

// Dev server only: React keeps the old Speaker instance across hot reloads, so a
// change to this file would not apply until a manual reload. Reload the page instead.
if (import.meta.hot) import.meta.hot.accept(() => window.location.reload())
