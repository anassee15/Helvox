// What voice mode says, and when: a short acknowledgement, the agent's steps while it
// works (20-40 s of silence otherwise), then the answer sentence by sentence as it is
// written. Fixed phrases exist in the languages the speech-to-text reports (ISO 639-3).
import { speechText } from './speechText.js'
import { describeCall } from './steps.js'

// Neutral, whatever the question: one at random, never twice in a row.
const ACKS = {
  fra: [
    'Très bien, je regarde ça.',
    'Un instant, je vérifie.',
    'D’accord, je m’en occupe.',
    'Bien reçu, je cherche la réponse.',
    'Laissez-moi regarder.',
    'Entendu, je vérifie tout de suite.',
  ],
  deu: [
    'Gut, ich schaue nach.',
    'Einen Moment, ich prüfe das.',
    'In Ordnung, ich kümmere mich darum.',
    'Verstanden, ich suche die Antwort.',
    'Lassen Sie mich nachsehen.',
    'Alles klar, ich prüfe das sofort.',
  ],
  ita: [
    'Bene, ci guardo subito.',
    'Un attimo, verifico.',
    'D’accordo, me ne occupo.',
    'Ricevuto, cerco la risposta.',
    'Mi lasci controllare.',
    'Va bene, verifico subito.',
  ],
  eng: [
    'Alright, let me look into that.',
    'One moment, I’m checking.',
    'Sure, I’m on it.',
    'Got it, let me find the answer.',
    'Let me have a look.',
    'Okay, checking right away.',
  ],
}
let lastAck = ''

const SEE_SCREEN = {
  fra: 'Le détail et les sources sont affichés à l’écran.',
  deu: 'Die Details und Quellen sehen Sie auf dem Bildschirm.',
  ita: 'I dettagli e le fonti sono sullo schermo.',
  eng: 'The details and sources are on the screen.',
}

// Keyed by the step's label from steps.js. A step without a phrase is not announced.
const STEPS = {
  address: {
    fra: 'Je cherche l’adresse.',
    deu: 'Ich suche die Adresse.',
    ita: 'Cerco l’indirizzo.',
    eng: 'Looking up the address.',
  },
  parcel: {
    fra: 'J’identifie la parcelle au cadastre.',
    deu: 'Ich bestimme die Parzelle im Grundbuch.',
    ita: 'Identifico la particella nel catasto.',
    eng: 'Finding the plot in the land register.',
  },
  zone: {
    fra: 'Je regarde la zone à bâtir.',
    deu: 'Ich prüfe die Bauzone.',
    ita: 'Verifico la zona edificabile.',
    eng: 'Checking the building zone.',
  },
  restrictions: {
    fra: 'Je lis les restrictions de droit public.',
    deu: 'Ich lese die öffentlich-rechtlichen Eigentumsbeschränkungen.',
    ita: 'Leggo le restrizioni di diritto pubblico.',
    eng: 'Reading the public-law restrictions.',
  },
  regulation: {
    fra: 'Je consulte le règlement communal.',
    deu: 'Ich lese das Gemeindereglement.',
    ita: 'Consulto il regolamento comunale.',
    eng: 'Reading the municipal regulations.',
  },
}

const STEP_OF_LABEL = {
  'Looking up the address': 'address',
  'Identifying the plot': 'parcel',
  'Finding the plot in the land register': 'parcel',
  'Looking up the building zone': 'zone',
  'Reading the public-law restrictions (RDPPF)': 'restrictions',
  'Searching the municipal regulations (RPGA)': 'regulation',
  'Reading the municipal regulations (RPGA)': 'regulation',
}

const phrase = (phrases, language) => phrases[language] ?? phrases.fra

export function acknowledgement(language) {
  const choices = phrase(ACKS, language).filter((ack) => ack !== lastAck)
  lastAck = choices[Math.floor(Math.random() * choices.length)]
  return lastAck
}

/** The phrase announcing a tool call, or null. */
export function stepPhrase(call, language) {
  const step = STEP_OF_LABEL[describeCall(call.name, call.arguments).label]
  return step ? phrase(STEPS[step], language) : null
}

// In voice mode the agent starts its answer with a summary for the ear, between <voice> and
// </voice> (backend/agent/prompt_voice.md): the conclusion, every important remark, the
// next step and the disclaimer. It is said, and hidden on screen.
const VOICE_OPEN = /<\s*voice\s*>/i
const VOICE_CLOSE = /<\s*\/\s*voice\s*>/i
const VOICE_MAX_CHARS = 1200 // about 100 words asked; a runaway summary is cut here

/**
 * Splits an answer, complete or still streaming, into its spoken summary (null if it has
 * none), whether that summary is complete, and the text to show. A summary left open ends
 * at its first blank line.
 */
export function splitVoice(text) {
  const open = text.match(VOICE_OPEN)
  if (!open) {
    // The first characters of a summary being written are not shown.
    const head = text.trimStart().toLowerCase()
    return { spoken: null, closed: false, shown: head && '<voice>'.startsWith(head) ? '' : text }
  }
  const start = open.index + open[0].length
  const after = text.slice(start)
  const close = after.match(VOICE_CLOSE)
  let end = after.length
  let resume = text.length
  let closed = Boolean(close)
  if (close) {
    end = close.index
    resume = start + close.index + close[0].length
  } else {
    const body = Math.max(after.search(/\S/), 0)
    const gap = after.slice(body).search(/\n\s*\n/)
    if (gap >= 0) {
      end = body + gap
      resume = start + end
      closed = true
    }
  }
  return {
    spoken: after.slice(0, end).trim(),
    closed,
    shown: (text.slice(0, open.index) + text.slice(resume)).trim(),
  }
}

// Without a summary: a written answer can take minutes to read aloud (lists of articles,
// distances), so voice mode says its opening sentences and the closing disclaimer, the
// screen shows the rest.
const SPOKEN_MAX_CHARS = 450
const CLOSING_MAX_CHARS = 320
// Lists, tables and headings stay on screen.
const NOT_SPOKEN = /^\s*([-•*+|#]|\d+[.)]\s)/
// A sentence ends with . ! ? before a capital letter ("Art. 96" is not an end).
const SENTENCE_END = /^.*[.!?](?=\s+[A-ZÀ-ÖØ-Þ«])/s
const SENTENCES = /.+?(?:[.!?:](?=\s+[A-ZÀ-ÖØ-Þ«])|$)/gs

/**
 * Follows an answer as it streams and returns the sentences to say: `next(text)`
 * with the text so far, `end(text)` with the final answer.
 */
export class SpokenAnswer {
  constructor(language) {
    this.language = language
    this.read = '' // the text already gone through
    this.said = 0 // characters spoken
    this.full = false // the spoken budget is used up…
    this.fullAt = 0 // …at this position in the answer
    this.skipped = false // something was left for the screen
    this.voice = null // the spoken summary, once the answer has one…
    this.voiceRead = 0 // …and how much of it is already said
  }

  next(text) {
    const { spoken, closed, shown } = splitVoice(text)
    if (spoken !== null && !this.said) return this.#summary(spoken, closed)
    if (spoken === null && !shown) return [] // a summary may be starting
    if (!text.startsWith(this.read)) this.read = '' // the stream started over
    const rest = text.slice(this.read.length)
    // Complete lines, then the complete sentences of the line being written.
    let end = rest.lastIndexOf('\n') + 1
    const line = rest.slice(end)
    if (!NOT_SPOKEN.test(line)) end += line.match(SENTENCE_END)?.[0].length ?? 0
    return this.#take(rest.slice(0, end))
  }

  end(text) {
    const { spoken } = splitVoice(text)
    // The summary carries the important remarks and the disclaimer: say it, even after
    // opening sentences if it came late, rather than the closing paragraph.
    if (spoken) return [...this.#summary(spoken, true), phrase(SEE_SCREEN, this.language)]
    if (!text.startsWith(this.read)) this.read = ''
    const rest = text.slice(this.read.length)
    const parts = this.#take(rest)
    if (!this.full && !this.skipped) return parts
    // The closing paragraph is the disclaimer: say it if the budget ran out before it.
    const paragraphs = text.trim().split(/\n\s*\n/)
    const closing = paragraphs.length > 1 ? paragraphs.at(-1) : ''
    const unsaid =
      this.full && closing.length <= CLOSING_MAX_CHARS && this.fullAt <= text.lastIndexOf(closing)
        ? speechText(closing)
        : ''
    return [...parts, phrase(SEE_SCREEN, this.language), unsaid].filter(Boolean)
  }

  // The summary's complete sentences not yet said (all of it once `done`).
  #summary(spoken, done) {
    if (this.voice === null || !spoken.startsWith(this.voice.slice(0, this.voiceRead))) this.voiceRead = 0
    this.voice = spoken
    const rest = spoken.slice(this.voiceRead, VOICE_MAX_CHARS)
    const ready = done ? rest : (rest.match(SENTENCE_END)?.[0] ?? '')
    this.voiceRead += ready.length
    const text = speechText(ready).replace(/\s+/g, ' ')
    return (text.match(SENTENCES) ?? []).map((sentence) => sentence.trim()).filter(Boolean)
  }

  #take(chunk) {
    let at = this.read.length // where each line starts in the answer
    this.read += chunk
    const parts = []
    for (const line of chunk.split('\n')) {
      at += line.length + 1
      if (!line.trim() || this.full) continue
      if (NOT_SPOKEN.test(line)) {
        this.skipped = true
        continue
      }
      for (const sentence of speechText(line).match(SENTENCES) ?? []) {
        if (this.said && this.said + sentence.length > SPOKEN_MAX_CHARS) {
          this.full = true
          this.fullAt = at - line.length - 1
          break
        }
        this.said += sentence.length
        parts.push(sentence.trim())
      }
    }
    return parts.filter(Boolean)
  }
}
