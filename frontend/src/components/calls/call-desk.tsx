"use client"

import { Mic, PhoneCall, PhoneMissed, PhoneOff, Send, Square, Volume2 } from "lucide-react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useEffect, useRef, useState, useTransition, type FormEvent } from "react"

import { continueCall, sendReply, startCall } from "@/app/actions"
import { DoNotCallBadge, StatusBadge } from "@/components/badges"
import { ExtractedDetailsList } from "@/components/extracted-details"
import { MethodBadge } from "@/components/method-badge"
import { Transcript } from "@/components/transcript"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import {
  APPLIANCE_LABELS,
  CALL_STATUS_LABELS,
  DECISION_LABELS,
  formatPeriod,
  formatPhone,
  LANGUAGE_LABELS,
} from "@/lib/format"
import type { ActionResult, Call, CustomerReply, Visit } from "@/lib/types"
import { useVoice, type Voice } from "@/hooks/use-voice"
import type { Language } from "@/lib/voice"

const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"]

export function CallDesk({
  visits,
  activeCalls,
}: {
  visits: Visit[]
  /** Unfinished calls by visit reference: to continue after a reload, or to answer a call back */
  activeCalls: Record<string, { id: string; callingBack: boolean }>
}) {
  const router = useRouter()
  const [call, setCall] = useState<Call | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, startTransition] = useTransition()
  const panel = useRef<HTMLDivElement>(null)
  const voice = useVoice()
  const [voiceOn, setVoiceOn] = useState(true)
  // null follows the language of the conversation
  const [speechLanguage, setSpeechLanguage] = useState<Language | null>(null)

  function listen(current: Call, language = speechLanguage) {
    voice.listen(language ?? current.conversation_language, (text) =>
      reply(current, { type: "text", value: text }, language)
    )
  }

  /** Say what the agent added since `from`, then listen. The menu is answered on the keypad. */
  function talk(current: Call, from: number, language: Language | null) {
    const texts = current.conversation_history
      .slice(from)
      .filter((turn) => turn.speaker === "agent")
      .map((turn) => turn.text)
    voice.speak(texts, current.conversation_language, () => {
      if (isQuestion(current.expects)) listen(current, language)
    })
  }

  function reply(current: Call, answer: CustomerReply, language = speechLanguage) {
    run(
      () => sendReply(current.call_id, answer),
      (next) => talk(next, current.conversation_history.length, language)
    )
  }

  function run(work: () => Promise<ActionResult>, onCall: (call: Call) => void) {
    voice.stop()
    startTransition(async () => {
      const result = await work()
      if ("call" in result) {
        setCall(result.call)
        setError(null)
        if (voiceOn && voice.supported) onCall(result.call)
      } else {
        setError(result.error)
      }
      router.refresh()
    })
  }

  function open(visit: Visit) {
    const active = activeCalls[visit.reference]
    setSpeechLanguage(null)
    run(
      () => (active ? continueCall(active.id) : startCall(visit.id)),
      // A continued call repeats only the last thing the agent said.
      (next) => talk(next, active ? next.conversation_history.length - 1 : 0, null)
    )
    panel.current?.scrollIntoView({ block: "nearest" })
  }

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[1fr_26rem]">
      <Card className="py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Customer</TableHead>
              <TableHead className="hidden sm:table-cell">Appliance</TableHead>
              <TableHead className="hidden sm:table-cell">Time</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="pr-4">
                <span className="sr-only">Call</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {visits.map((visit) => (
              <TableRow
                key={visit.id}
                data-state={call?.visit_id === visit.id ? "selected" : undefined}
              >
                <TableCell className="py-3 pl-4 whitespace-normal">
                  <p className="font-medium">{visit.customer.full_name}</p>
                  <p className="text-xs text-muted-foreground tabular-nums">
                    {formatPhone(visit.customer.phone_number)},{" "}
                    {LANGUAGE_LABELS[visit.customer.preferred_language]}
                  </p>
                  <p className="text-xs text-muted-foreground sm:hidden">
                    {APPLIANCE_LABELS[visit.appliance_type]},{" "}
                    {formatPeriod(visit.starts_at, visit.ends_at)}
                  </p>
                </TableCell>
                <TableCell className="hidden sm:table-cell">
                  <p>{APPLIANCE_LABELS[visit.appliance_type]}</p>
                  <p className="font-mono text-xs text-muted-foreground">{visit.reference}</p>
                </TableCell>
                <TableCell className="hidden sm:table-cell">
                  {formatPeriod(visit.starts_at, visit.ends_at)}
                </TableCell>
                <TableCell>
                  <StatusBadge status={visit.status} />
                </TableCell>
                <TableCell className="pr-4 text-right">
                  {visit.customer.do_not_phone ? (
                    <DoNotCallBadge />
                  ) : (visit.status === "scheduled" || activeCalls[visit.reference]) && (
                    <Button
                      size="sm"
                      variant={activeCalls[visit.reference]?.callingBack ? "default" : "outline"}
                      disabled={busy}
                      onClick={() => open(visit)}
                      aria-label={`Call ${visit.customer.full_name}`}
                    >
                      <PhoneCall aria-hidden className="hidden sm:block" />
                      {callLabel(activeCalls[visit.reference])}
                    </Button>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
      <div ref={panel} className="scroll-mt-20 xl:sticky xl:top-20">
        <CallPanel
          key={call?.call_id}
          call={call}
          visit={visits.find((visit) => visit.id === call?.visit_id)}
          error={error}
          busy={busy}
          voice={voice}
          voiceOn={voiceOn}
          speechLanguage={speechLanguage ?? call?.conversation_language ?? "en"}
          onVoiceChange={(on) => {
            voice.stop()
            setVoiceOn(on)
          }}
          onLanguageChange={(language) => {
            setSpeechLanguage(language)
            if (call && voice.status === "listening") listen(call, language)
          }}
          onListen={() => call && listen(call)}
          onReply={(answer) => call && reply(call, answer)}
        />
      </div>
    </div>
  )
}

/** Questions are answered aloud. Menus are answered on the keypad. */
function isQuestion(expects: Call["expects"]): boolean {
  return expects === "reply" || expects === "callback_reply"
}

function callLabel(active?: { callingBack: boolean }): string {
  if (!active) return "Call"
  return active.callingBack ? "Answer call back" : "Continue"
}

function CallPanel({
  call,
  visit,
  error,
  busy,
  onReply,
  ...voiceProps
}: {
  call: Call | null
  visit?: Visit
  error: string | null
  busy: boolean
  onReply: (reply: CustomerReply) => void
} & VoiceProps) {
  const end = useRef<HTMLDivElement>(null)
  const turns = call?.conversation_history.length
  useEffect(() => {
    const box = end.current?.parentElement
    if (box) box.scrollTop = box.scrollHeight
  }, [turns])

  return (
    <Card>
      <CardHeader>
        <CardTitle>{call ? `Call with ${call.customer_name}` : "Call simulator"}</CardTitle>
        {call && (
          <CardAction>
            <Badge variant="secondary">{CALL_STATUS_LABELS[call.call_status]}</Badge>
          </CardAction>
        )}
        {call && visit && (
          <CardDescription>
            {visit.customer.address_line}
            {visit.customer.landmark && `, ${visit.customer.landmark}`}
          </CardDescription>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        {error && (
          <p role="alert" className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">
            {error}
          </p>
        )}
        {!call && !error && (
          <p className="text-sm text-muted-foreground">
            Choose a customer to call, press a key on the keypad, then answer the questions aloud. No real phone rings.
            Your browser will ask to use the microphone.
          </p>
        )}
        {call && (
          <>
            <div className="max-h-96 overflow-y-auto pr-1" aria-live="polite" tabIndex={0}>
              <Transcript turns={call.conversation_history} />
              <div ref={end} />
            </div>
            {call.expects ? (
              <>
                <VoiceControls
                  canSpeak={isQuestion(call.expects)}
                  busy={busy}
                  {...voiceProps}
                />
                <ReplyControls expects={call.expects} busy={busy} onReply={onReply} />
              </>
            ) : (
              <CallResult call={call} visitOptedOut={visit?.customer.do_not_phone ?? false} />
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}

type VoiceProps = {
  voice: Voice
  voiceOn: boolean
  speechLanguage: Language
  onVoiceChange: (on: boolean) => void
  onLanguageChange: (language: Language) => void
  onListen: () => void
}

function VoiceControls({
  canSpeak,
  busy,
  voice,
  voiceOn,
  speechLanguage,
  onVoiceChange,
  onLanguageChange,
  onListen,
}: VoiceProps & { canSpeak: boolean; busy: boolean }) {
  if (!voice.supported) {
    return (
      <p className="border-t pt-4 text-sm text-muted-foreground">
        This browser cannot listen to speech. Use Microsoft Edge or Google Chrome to talk, or type
        below.
      </p>
    )
  }
  const listening = voice.status === "listening"
  const speaking = voice.status === "speaking"
  return (
    <div className="space-y-3 border-t pt-4">
      {voiceOn && canSpeak && (
        <>
          <Button
            size="lg"
            className="w-full"
            variant={listening ? "destructive" : "default"}
            disabled={busy}
            onClick={listening ? voice.finish : onListen}
          >
            {listening ? <Square aria-hidden /> : <Mic aria-hidden />}
            {listening ? "Listening. Press when done" : speaking ? "Answer now" : "Speak"}
          </Button>
          <p className="min-h-5 text-sm text-muted-foreground" aria-live="polite">
            {busy ? (
              "One moment"
            ) : speaking ? (
              <span className="flex items-center gap-2">
                <Volume2 className="size-4" aria-hidden /> The agent is speaking
              </span>
            ) : listening ? (
              voice.heard || "Say your answer"
            ) : (
              voice.problem
            )}
          </p>
        </>
      )}
      {voiceOn && voice.silent && (
        <p className="text-sm text-muted-foreground">
          This browser has no voice for this language, so read the agent&apos;s words above. Microsoft
          Edge has Hindi and Indian English voices.
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={voiceOn}
            onChange={(event) => onVoiceChange(event.target.checked)}
          />
          Voice
        </label>
        {voiceOn && (
          <label className="flex items-center gap-2">
            I speak
            <select
              className="h-8 rounded-lg border border-input bg-transparent px-2"
              value={speechLanguage}
              onChange={(event) => onLanguageChange(event.target.value as Language)}
            >
              <option value="en">English</option>
              <option value="hi">Hindi</option>
            </select>
          </label>
        )}
      </div>
    </div>
  )
}

function ReplyControls({
  expects,
  busy,
  onReply,
}: {
  expects: NonNullable<Call["expects"]>
  busy: boolean
  onReply: (reply: CustomerReply) => void
}) {
  const [text, setText] = useState("")

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!text.trim()) return
    onReply({ type: "text", value: text })
    setText("")
  }

  return (
    <div className="space-y-3 border-t pt-4">
      {!isQuestion(expects) && (
        <div className="grid grid-cols-3 gap-1.5" role="group" aria-label="Keypad">
          {KEYS.map((key) => (
            <Button
              key={key}
              variant="outline"
              disabled={busy}
              onClick={() => onReply({ type: "key", value: key })}
            >
              {key}
            </Button>
          ))}
        </div>
      )}
      <form onSubmit={submit} className="flex gap-2">
        <Input
          value={text}
          onChange={(event) => setText(event.target.value)}
          maxLength={1000}
          placeholder="Or type the reply"
          aria-label="Customer's reply"
        />
        <Button type="submit" disabled={busy || !text.trim()}>
          <Send aria-hidden />
          Send
        </Button>
      </form>
      <div className="flex gap-2">
        {!isQuestion(expects) && (
          <Button
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={() => onReply({ type: "no_answer" })}
          >
            <PhoneMissed aria-hidden />
            No answer
          </Button>
        )}
        <Button
          variant="ghost"
          size="sm"
          disabled={busy}
          onClick={() => onReply({ type: "hang_up" })}
        >
          <PhoneOff aria-hidden />
          Hang up
        </Button>
      </div>
    </div>
  )
}

function CallResult({ call, visitOptedOut }: { call: Call; visitOptedOut: boolean }) {
  return (
    <div className="space-y-4 border-t pt-4 text-sm">
      {call.call_status === "waiting_for_human" && (
        <p className="rounded-lg bg-primary/8 p-3">
          The customer care executive decides now, on the{" "}
          <Link href="/escalations" className="font-medium underline underline-offset-4">
            Human Escalations
          </Link>{" "}
          page. After that, the agent calls this customer back.
        </p>
      )}
      {call.human_handoff_required && call.handoff_reason && (
        <p>
          <span className="font-medium">Human review needed: </span>
          {call.handoff_reason}
        </p>
      )}
      {visitOptedOut && call.call_status !== "not_called" && (
        <p className="rounded-lg bg-destructive/10 p-3 font-medium text-destructive">
          This customer is on the do-not-call list. Do not call them again.
        </p>
      )}
      {call.call_status === "not_called" && (
        <p>This number is on the do-not-call list, so no call was made.</p>
      )}
      {call.decisions.length > 0 && (
        <section>
          <h3 className="mb-2 font-medium">What the decision agent did</h3>
          <ol className="space-y-2">
            {call.decisions.map((decision, index) => (
              <li key={index} className="rounded-lg bg-muted p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium">{DECISION_LABELS[decision.decision]}</span>
                  <MethodBadge method={decision.method} />
                </div>
                <p className="mt-1 text-muted-foreground">{decision.reason}</p>
              </li>
            ))}
          </ol>
        </section>
      )}
      {call.extracted_details && (
        <section>
          <h3 className="mb-2 font-medium">What the customer said</h3>
          <ExtractedDetailsList details={call.extracted_details} />
        </section>
      )}
      {call.errors.length > 0 && (
        <section>
          <h3 className="mb-2 font-medium">Problems during the call</h3>
          <ul className="space-y-1 break-words text-muted-foreground">
            {call.errors.map((error, index) => (
              <li key={index}>{error.message}</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
