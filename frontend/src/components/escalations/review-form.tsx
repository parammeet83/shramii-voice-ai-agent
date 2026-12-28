"use client"

import { useRouter } from "next/navigation"
import { useState, useTransition, type FormEvent, type ReactNode } from "react"

import { addNote, resolveEscalation } from "@/app/actions"
import { useFeedback } from "@/components/escalations/feedback"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { SLOT_LABELS, SLOT_TIMES } from "@/lib/format"
import type { Call, Escalation, OperatorDecision, ReviewAction, SlotCode } from "@/lib/types"

const SELECT =
  "h-8 w-full rounded-lg border border-input bg-transparent px-2 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"

const CHOICES: { action: ReviewAction; label: string; hint: string }[] = [
  { action: "accept", label: "Accept request", hint: "Offer the customer what they asked for" },
  { action: "reject", label: "Reject request", hint: "Keep the existing appointment" },
  { action: "clarify", label: "Request clarification", hint: "Ask the customer a question" },
  { action: "move", label: "Propose another time", hint: "Offer a time you choose" },
  { action: "human_call", label: "Phone them myself", hint: "The agent announces your call" },
  { action: "cancel", label: "Cancel the visit", hint: "Only if the customer agrees" },
]

/** Possible for a customer who asked not to be called */
const WITHOUT_A_CALL: ReviewAction[] = ["reject", "move", "cancel"]

/** The executive's decision. The agent then calls the customer, who must accept it. */
export function ReviewForm({ escalation }: { escalation: Escalation }) {
  const router = useRouter()
  const noPhone = escalation.do_not_phone
  const [action, setAction] = useState<ReviewAction>(noPhone ? "reject" : "accept")
  const [agreed, setAgreed] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, startTransition] = useTransition()
  const showFeedback = useFeedback()

  const wantsTime = escalation.reason === "different_time"
  const choosesTime = action === "move" || (action === "accept" && wantsTime)
  const wantsPlace = escalation.reason === "different_location"
  const needsCall = action === "human_call" || action === "clarify"
  const callsBack = !noPhone && (needsCall || !agreed)
  // Nothing in the system describes other requests, so the executive must put them into words.
  const mustExplain =
    action === "clarify" || (action === "accept" && !wantsTime && !wantsPlace)

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const text = (name: string) => String(form.get(name) ?? "").trim() || undefined
    const decision: OperatorDecision = {
      action,
      agreed: !callsBack,
      operator: String(form.get("operator")),
      notes: String(form.get("notes")),
      slot: text("slot") as SlotCode | undefined,
      day: text("day"),
      call_at: text("call_at"),
      address: text("address"),
      message: text("message"),
    }
    startTransition(async () => {
      const result = await resolveEscalation(escalation.id, decision)
      setError("error" in result ? result.error : null)
      // Also at the top: a case that a colleague settled first leaves the list with its form.
      showFeedback(
        "call" in result
          ? { text: outcome(escalation, result.call) }
          : { text: `Not saved for ${escalation.customer.full_name}. ${result.error}`, failed: true }
      )
      router.refresh()
    })
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      {noPhone && (
        <p className="rounded-lg bg-destructive/10 p-3 text-destructive">
          Do not phone this customer. The agent cannot call them either. Use another contact method
          only if the customer explicitly permitted it, and write below how the case was settled.
        </p>
      )}
      <fieldset>
        <legend className="mb-2 font-medium">Your decision</legend>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {CHOICES.filter((choice) => !noPhone || WITHOUT_A_CALL.includes(choice.action)).map((choice) => (
            <label
              key={choice.action}
              className="flex cursor-pointer items-start gap-2 rounded-lg border p-3 has-checked:border-primary has-checked:bg-primary/8 has-focus-visible:ring-3 has-focus-visible:ring-ring/50"
            >
              <input
                type="radio"
                name="action"
                value={choice.action}
                checked={action === choice.action}
                onChange={() => setAction(choice.action)}
                className="mt-0.5 size-4 accent-primary outline-none"
              />
              <span>
                <span className="block font-medium">{choice.label}</span>
                <span className="text-xs text-muted-foreground">{choice.hint}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className="grid gap-3 sm:grid-cols-2">
        {choosesTime && (
          <>
            <Field label="Time to offer">
              <select
                name="slot"
                className={SELECT}
                defaultValue={escalation.requested_slots?.[0]}
                key={action}
              >
                {Object.entries(SLOT_LABELS).map(([code, label]) => (
                  <option key={code} value={code}>
                    {label}, {SLOT_TIMES[code as SlotCode]}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Day, or leave empty for tomorrow">
              <Input name="day" type="date" defaultValue={escalation.requested_day ?? undefined} />
            </Field>
          </>
        )}
        {action === "human_call" && (
          <Field label="When will you phone?">
            <Input name="call_at" type="datetime-local" required />
          </Field>
        )}
        {(action === "accept" || action === "move") && (
          <Field label={wantsPlace ? "New address" : "New address, only if it changes"}>
            <Input name="address" maxLength={300} required={wantsPlace && action === "accept"} />
          </Field>
        )}
        {callsBack && (
          <Field
            wide
            label={
              action === "clarify"
                ? "Question for the customer"
                : `What the agent should tell the customer${mustExplain ? "" : " (optional)"}`
            }
          >
            <Input name="message" maxLength={500} required={mustExplain} />
          </Field>
        )}
        <Field label="Your name">
          <Input name="operator" required maxLength={120} autoComplete="name" />
        </Field>
        <Field label="Reason, for the record">
          <Input name="notes" required maxLength={1000} />
        </Field>
      </div>
      {!needsCall && !noPhone && (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4 accent-primary"
            checked={agreed}
            onChange={(event) => setAgreed(event.target.checked)}
          />
          I already spoke with the customer and they agreed, so do not call back
        </label>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <Button type="submit" disabled={busy}>
        {busy ? "Saving" : callsBack ? "Save and call the customer" : "Save and settle the case"}
      </Button>
    </form>
  )
}

function outcome({ customer }: Escalation, call: Call): string {
  return call.call_status === "calling_back"
    ? `Saved. The agent is calling ${customer.full_name}. The appointment stays until they accept.`
    : `Saved. The case of ${customer.full_name} is settled.`
}

/** Notes are for colleagues. The agent never reads them to the customer. */
export function NoteForm({ escalationId }: { escalationId: string }) {
  const router = useRouter()
  const [error, setError] = useState<string | null>(null)
  const [busy, startTransition] = useTransition()

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    startTransition(async () => {
      const problem = await addNote(
        escalationId,
        String(values.get("author")),
        String(values.get("note"))
      )
      setError(problem)
      if (!problem) form.reset()
      router.refresh()
    })
  }

  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
      <Field label="Your name">
        <Input name="author" required maxLength={120} autoComplete="name" />
      </Field>
      <div className="min-w-48 flex-1">
        <Field label="New note">
          <Input name="note" required maxLength={2000} />
        </Field>
      </div>
      <Button type="submit" variant="outline" disabled={busy}>
        Add note
      </Button>
      {error && (
        <p role="alert" className="w-full text-sm text-destructive">
          {error}
        </p>
      )}
    </form>
  )
}

function Field({ label, wide, children }: { label: string; wide?: boolean; children: ReactNode }) {
  return (
    <label className={wide ? "block space-y-1 sm:col-span-2" : "block space-y-1"}>
      <span className="text-xs text-muted-foreground">{label}</span>
      {children}
    </label>
  )
}
