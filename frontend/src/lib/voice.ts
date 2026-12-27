export type Language = "en" | "hi"

/** Indian English also understands Indian names and places better than US or UK English. */
export const SPEECH_LOCALES: Record<Language, string> = { en: "en-IN", hi: "hi-IN" }

/** The part of the browser's speech recognition that is used here. TypeScript does not include it. */
export type Recognition = {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: RecognitionEvent) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

export type RecognitionEvent = { results: ArrayLike<ArrayLike<{ transcript: string }>> }

type SpeechWindow = {
  SpeechRecognition?: new () => Recognition
  webkitSpeechRecognition?: new () => Recognition
}

export function createRecognition(): Recognition | null {
  const { SpeechRecognition, webkitSpeechRecognition } = window as unknown as SpeechWindow
  const Constructor = SpeechRecognition ?? webkitSpeechRecognition
  return Constructor ? new Constructor() : null
}

export function canTalk(): boolean {
  const available = window as unknown as SpeechWindow
  return (
    "speechSynthesis" in window &&
    Boolean(available.SpeechRecognition ?? available.webkitSpeechRecognition)
  )
}
