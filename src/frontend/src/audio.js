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

/** An open microphone: level meter plus any number of successive recordings. */
export class Mic {
  static async open() {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    })
    return new Mic(stream)
  }

  constructor(stream) {
    this.stream = stream
    this.ctx = new AudioContext()
    this.analyser = this.ctx.createAnalyser()
    this.analyser.fftSize = 1024
    this.ctx.createMediaStreamSource(stream).connect(this.analyser)
    this.buffer = new Float32Array(this.analyser.fftSize)
    this.mimeType = RECORDING_TYPES.find((t) => MediaRecorder.isTypeSupported(t)) ?? ''
  }

  level() {
    return rms(this.analyser, this.buffer)
  }

  set muted(value) {
    this.stream.getAudioTracks().forEach((t) => (t.enabled = !value))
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
    this.ctx.close()
  }
}

/** Plays answers aloud, one at a time. `level()` drives the voice-mode orb. */
export class Speaker {
  constructor() {
    this.ctx = null
    this.stopCurrent = null
    this.turn = 0
    this.local = false
  }

  // Must first run during a click, or the browser keeps the audio context suspended.
  unlock() {
    if (!this.ctx) {
      this.ctx = new AudioContext()
      this.analyser = this.ctx.createAnalyser()
      this.analyser.fftSize = 1024
      this.analyser.connect(this.ctx.destination)
      this.buffer = new Float32Array(this.analyser.fftSize)
    }
    this.ctx.resume()
  }

  get speaking() {
    return this.stopCurrent !== null
  }

  level() {
    if (!this.speaking) return 0
    // The browser's own voice cannot be measured: fake a gentle movement.
    if (this.local) return 0.04 + 0.03 * Math.sin(performance.now() / 90)
    return rms(this.analyser, this.buffer)
  }

  /** Resolves once the text has been spoken, or as soon as `stop()` is called. */
  async say(text, lang) {
    this.stop()
    this.unlock()
    const turn = ++this.turn
    const controller = new AbortController()
    const { signal } = controller
    this.stopCurrent = () => controller.abort()
    try {
      let blob
      try {
        blob = await synthesize(text, signal)
      } catch {
        if (!signal.aborted) await this.#sayLocally(text, lang, signal)
        return
      }
      if (!signal.aborted) await this.#play(blob, signal)
    } finally {
      if (this.turn === turn) this.stopCurrent = null
    }
  }

  stop() {
    const stop = this.stopCurrent
    this.stopCurrent = null
    stop?.()
  }

  #play(blob, signal) {
    const url = URL.createObjectURL(blob)
    const audio = new Audio(url)
    const source = this.ctx.createMediaElementSource(audio)
    source.connect(this.analyser)
    return new Promise((resolve) => {
      const finish = () => {
        audio.pause()
        source.disconnect()
        URL.revokeObjectURL(url)
        resolve()
      }
      audio.onended = finish
      audio.onerror = finish
      signal.addEventListener('abort', finish, { once: true })
      audio.play().catch(finish)
    })
  }

  // Fallback when the speech API is down: the browser's local voice.
  #sayLocally(text, lang, signal) {
    const synth = window.speechSynthesis
    // Chrome cuts long utterances: speak sentence by sentence.
    const sentences = text.replace(/https?:\/\/\S+/g, '').match(/[^.!?]+[.!?]*/g) ?? []
    if (!synth || !sentences.length) return Promise.resolve()
    this.local = true
    return new Promise((resolve) => {
      const finish = () => {
        synth.cancel()
        this.local = false
        resolve()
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
