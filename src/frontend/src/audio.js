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
    // No echo cancellation: the mic is never open while Helvox speaks, and on macOS it
    // turns on the system's voice processing, which ducks the page's audio (the chime).
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: false, noiseSuppression: true, autoGainControl: true },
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

// A mono 16-bit WAV from samples in [-1, 1].
function wavUrl(samples, rate = 44100) {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2))
  const text = (offset, value) => [...value].forEach((c, i) => view.setUint8(offset + i, c.charCodeAt(0)))
  text(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  text(8, 'WAVEfmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, rate, true)
  view.setUint32(28, rate * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  text(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  samples.forEach((v, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 0x7fff, true))
  return URL.createObjectURL(new Blob([view], { type: 'audio/wav' }))
}

// A 0.1 s silent WAV, played during the click to unlock the <audio> element.
function silentWav() {
  return wavUrl(new Float32Array(4410))
}

// The "microphone ready" chime: two soft rising notes, about 0.25 s.
function chimeWav(rate = 44100) {
  const notes = [
    [660, 0],
    [990, 0.09],
  ]
  const samples = new Float32Array(Math.round(rate * 0.26))
  for (const [freq, delay] of notes) {
    const from = Math.round(rate * delay)
    for (let i = from; i < samples.length; i++) {
      const t = (i - from) / rate
      const envelope = Math.min(t / 0.008, 1) * Math.exp(-t * 22)
      samples[i] += 0.45 * envelope * Math.sin(2 * Math.PI * freq * t)
    }
  }
  return wavUrl(samples, rate)
}

// A long text in pieces of a few sentences, the first one alone: it plays sooner, and
// each next piece is synthesized while the previous one plays.
const GROUP_CHARS = 300

export function sentenceGroups(text) {
  const groups = []
  for (const match of text.match(/[^.!?\n]+(?:[.!?]+|\n|$)/g) ?? []) {
    const sentence = match.trim()
    const last = groups.length - 1
    if (!sentence) continue
    if (last >= 1 && groups[last].length + sentence.length < GROUP_CHARS) groups[last] += ` ${sentence}`
    else groups.push(sentence)
  }
  return groups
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
    this.playing = false
    this.cache = new Map() // fixed phrase -> Promise of its MP3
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

  /**
   * Plays the "microphone ready" chime; resolves when it ends. Same <audio> element as
   * the answers, so it follows the output device.
   */
  chime() {
    const audio = this.audio
    if (!audio || this.playing) return Promise.resolve()
    this.chimeUrl ??= chimeWav()
    audio.src = this.chimeUrl
    audio.muted = false
    audio.volume = 1
    return new Promise((resolve) => {
      const done = () => {
        clearTimeout(timer)
        audio.onended = audio.onerror = null
        resolve()
      }
      const timer = setTimeout(done, 800) // never hold the mic back if playback stalls
      audio.onended = done
      audio.onerror = done
      audio.play().catch((e) => {
        console.warn('[Helvox] chime failed:', e)
        done()
      })
    })
  }

  // Drives the voice-mode orb while audio plays: a gentle movement, not a measure.
  level() {
    return this.playing ? 0.05 + 0.035 * Math.sin(performance.now() / 110) : 0
  }

  /** Speaks a whole text. Resolves like `begin().end()`. */
  say(text, lang, turnId) {
    const speech = this.begin(lang, turnId)
    sentenceGroups(text).forEach((part) => speech.add(part))
    return speech.end()
  }

  /**
   * Starts a spoken turn whose text arrives piece by piece (an answer being written).
   * `add(text, { cache })` queues a piece: it is synthesized while the previous one
   * plays, so speech starts with the first sentence. `cache` keeps the audio of a
   * fixed phrase for next time. `pending` counts the pieces not yet played.
   * `end()` resolves once everything is said, or as soon as `stop()` is called, with
   * the voice used: 'elevenlabs', 'browser' (fallback), 'none' (no audio) or 'stopped'.
   * `turnId` (from newTurn) puts the TTS calls in the Langfuse trace of that message.
   */
  begin(lang, turnId) {
    this.stop()
    this.unlock()
    const turn = ++this.turn
    const controller = new AbortController()
    const { signal } = controller
    this.stopCurrent = () => controller.abort()

    const queue = []
    let current = 0 // the piece playing or about to play
    let ended = false
    let wake = () => {}
    const fetchAt = (i) => {
      const piece = queue[i]
      if (piece && !piece.audio) piece.audio = this.#audio(piece, signal, turnId)
    }

    const run = async () => {
      const used = new Set()
      for (; ; current++) {
        while (current >= queue.length && !ended && !signal.aborted) await new Promise((r) => (wake = r))
        if (signal.aborted) return 'stopped'
        if (current >= queue.length) break
        fetchAt(current)
        const blob = await queue[current].audio
        fetchAt(current + 1) // only one ahead: ElevenLabs limits concurrent requests
        if (signal.aborted) return 'stopped'
        try {
          if (!blob) throw new Error('no audio')
          await this.#play(blob, signal)
          used.add('elevenlabs')
        } catch (e) {
          if (signal.aborted) return 'stopped'
          if (blob) console.warn('[Helvox] playback failed, using the browser voice:', e)
          if (await this.#sayLocally(queue[current].text, lang, signal)) used.add('browser')
        }
      }
      return used.has('browser') ? 'browser' : used.has('elevenlabs') ? 'elevenlabs' : 'none'
    }
    const done = run().finally(() => {
      if (this.turn === turn) this.stopCurrent = null
    })

    return {
      add: (text, { cache = false } = {}) => {
        if (ended || signal.aborted || !text.trim()) return
        queue.push({ text: text.trim(), cache })
        if (queue.length - 1 <= current + 1) fetchAt(queue.length - 1)
        wake()
      },
      get pending() {
        return queue.length - current
      },
      end: () => {
        ended = true
        wake()
        return done
      },
    }
  }

  // The piece's MP3, or null if the speech API failed (the browser voice says it then).
  #audio({ text, cache }, signal, turnId) {
    if (cache && this.cache.has(text)) return this.cache.get(text)
    const audio = synthesize(text, { signal, turnId }).catch((e) => {
      if (!signal.aborted) console.warn('[Helvox] TTS failed:', e)
      this.cache.delete(text)
      return null
    })
    if (cache) this.cache.set(text, audio)
    return audio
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
    this.playing = true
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
      this.playing = false
      URL.revokeObjectURL(url)
    }
  }

  // Fallback when the speech API is down: the browser's local voice. Resolves true if spoken.
  #sayLocally(text, lang, signal) {
    const synth = window.speechSynthesis
    // Chrome cuts long utterances: speak sentence by sentence.
    const sentences = text.replace(/https?:\/\/\S+/g, '').match(/[^.!?]+[.!?]*/g) ?? []
    if (!synth || !sentences.length) return Promise.resolve(false)
    this.playing = true
    return new Promise((resolve) => {
      const finish = (event) => {
        synth.cancel()
        this.playing = false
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
