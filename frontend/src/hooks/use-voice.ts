import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react"

import {
  canTalk,
  createRecognition,
  SPEECH_LOCALES,
  type Language,
  type Recognition,
} from "@/lib/voice"

// Long enough to breathe between sentences, short enough to feel like a conversation
const SILENCE_MS = 2000
const FIRST_WORD_MS = 9000

const PROBLEMS: Record<string, string> = {
  "not-allowed": "The microphone is blocked. Allow it in the browser's address bar, or type.",
  "service-not-allowed": "This browser does not allow speech recognition. Try Microsoft Edge.",
  "audio-capture": "No microphone was found. Connect one, or type.",
  network: "Speech recognition needs an internet connection. You can type instead.",
}
const NOTHING_HEARD = "I did not hear anything. Press Speak to try again, or type."

export type Voice = {
  supported: boolean
  status: "idle" | "speaking" | "listening"
  /** What has been heard so far */
  heard: string
  problem: string | null
  /** True when the browser has no voice for the language, so the agent's words are only shown */
  silent: boolean
  speak: (texts: string[], language: Language, onDone: () => void) => void
  listen: (language: Language, onText: (text: string) => void) => void
  /** Stop listening and use what was heard */
  finish: () => void
  /** Stop everything and ignore what was heard */
  stop: () => void
}

/** Speaks and listens with the browser's own speech services. */
export function useVoice(): Voice {
  const supported = useSyncExternalStore(
    () => () => {},
    canTalk,
    () => false
  )
  const [status, setStatus] = useState<Voice["status"]>("idle")
  const [heard, setHeard] = useState("")
  const [problem, setProblem] = useState<string | null>(null)
  const [silent, setSilent] = useState(false)
  const recognition = useRef<Recognition | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  // Raised by every new action, so late events from an earlier one are ignored
  const turn = useRef(0)

  const actions = useMemo(() => {
    function halt(): number {
      clearTimeout(timer.current)
      recognition.current?.abort()
      recognition.current = null
      if ("speechSynthesis" in window) window.speechSynthesis.cancel()
      return ++turn.current
    }

    function stop() {
      halt()
      setStatus("idle")
      setHeard("")
      setProblem(null)
    }

    function speak(texts: string[], language: Language, onDone: () => void) {
      const mine = halt()
      setProblem(null)
      setHeard("")
      const locale = SPEECH_LOCALES[language]
      const voices = window.speechSynthesis.getVoices()
      const chosen =
        voices.find((voice) => voice.lang.replace("_", "-") === locale) ??
        voices.find((voice) => voice.lang.startsWith(language))
      // The list is empty until the browser has loaded it. Its default voice is used then.
      const missing = voices.length > 0 && !chosen
      setSilent(missing)
      if (missing) {
        setStatus("idle")
        onDone()
        return
      }
      setStatus("speaking")

      function next(index: number) {
        if (turn.current !== mine) return
        clearTimeout(timer.current)
        if (index === texts.length) {
          setStatus("idle")
          onDone()
          return
        }
        const utterance = new SpeechSynthesisUtterance(texts[index])
        utterance.lang = locale
        utterance.voice = chosen ?? null
        const proceed = () => next(index + 1)
        utterance.onend = proceed
        utterance.onerror = proceed
        // Some browsers never report the end. Do not leave the call hanging.
        timer.current = setTimeout(
          () => {
            window.speechSynthesis.cancel()
            proceed()
          },
          5000 + texts[index].length * 150
        )
        window.speechSynthesis.speak(utterance)
      }
      next(0)
    }

    function listen(language: Language, onText: (text: string) => void) {
      const mine = halt()
      const recognizer = createRecognition()
      if (!recognizer) return
      recognition.current = recognizer
      setProblem(null)
      setHeard("")
      setStatus("listening")
      let text = ""
      let failure: string | null = null

      const stopAfter = (delay: number) => {
        clearTimeout(timer.current)
        timer.current = setTimeout(() => recognizer.stop(), delay)
      }
      recognizer.lang = SPEECH_LOCALES[language]
      recognizer.continuous = true
      recognizer.interimResults = true
      recognizer.onresult = (event) => {
        if (turn.current !== mine) return
        text = Array.from(event.results, (result) => result[0].transcript.trim()).join(" ")
        setHeard(text)
        stopAfter(SILENCE_MS)
      }
      recognizer.onerror = (event) => {
        failure = PROBLEMS[event.error] ?? NOTHING_HEARD
      }
      recognizer.onend = () => {
        if (turn.current !== mine) return
        clearTimeout(timer.current)
        recognition.current = null
        setStatus("idle")
        if (text.trim()) onText(text.trim().slice(0, 1000))
        else setProblem(failure ?? NOTHING_HEARD)
      }
      stopAfter(FIRST_WORD_MS)
      recognizer.start()
    }

    return { speak, listen, stop, halt, finish: () => recognition.current?.stop() }
  }, [])

  // Leaving the page must not leave the microphone on.
  useEffect(() => () => void actions.halt(), [actions])

  return { supported, status, heard, problem, silent, ...actions }
}
