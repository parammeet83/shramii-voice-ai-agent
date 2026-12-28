import Link from "next/link"
import type { ReactNode } from "react"

import { DangerBadge, DoNotCallBadge, PriorityBadge } from "@/components/badges"
import { NoteForm, ReviewForm } from "@/components/escalations/review-form"
import { Transcript } from "@/components/transcript"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent } from "@/components/ui/card"
import {
  APPLIANCE_LABELS,
  CALLBACK_LABELS,
  formatDay,
  formatMoment,
  formatPeriod,
  formatPhone,
  REVIEW_ACTION_LABELS,
  sentenceCase,
  SLOT_TIMES,
  STAGE_LABELS,
} from "@/lib/format"
import type { Escalation, ExecutiveDecision, ReviewStage } from "@/lib/types"

const STAGE_STYLES: Record<ReviewStage, string> = {
  executive_review: "bg-warning/10 text-warning",
  pending_customer_acceptance: "bg-primary/10 text-primary",
  executive_will_call: "bg-primary/10 text-primary",
  completed: "bg-success/10 text-success",
}

export function ReviewCase({ escalation }: { escalation: Escalation }) {
  const { customer, visit, stage, notes, decisions, conversation_history: turns } = escalation
  return (
    <Card>
      <CardContent className="space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-base font-medium">{customer.full_name}</h2>
            <p className="mt-1 text-muted-foreground">
              {sentenceCase(escalation.reason)}, raised {formatMoment(escalation.created_at)}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {escalation.do_not_phone && <DoNotCallBadge />}
            {escalation.danger && <DangerBadge danger={escalation.danger} />}
            <Badge className={STAGE_STYLES[stage]}>{STAGE_LABELS[stage]}</Badge>
            <PriorityBadge priority={escalation.priority} />
          </div>
        </div>

        <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Item label="Customer">
            {formatPhone(customer.phone_number)}
            <Detail>
              {[customer.address_line, customer.landmark].filter(Boolean).join(", ")}
            </Detail>
          </Item>
          <Item label={stage === "completed" ? "Appointment now" : "Existing appointment"}>
            {visit ? (
              <>
                {formatDay(visit.starts_at)}, {formatPeriod(visit.starts_at, visit.ends_at)}
                <Detail>
                  {visit.reference}, {APPLIANCE_LABELS[visit.appliance_type]}
                  {visit.status === "cancelled" && ", cancelled"}
                </Detail>
              </>
            ) : (
              "None"
            )}
          </Item>
          <Item label="Requested alternative">{requested(escalation)}</Item>
        </dl>

        {escalation.customer_request && (
          <div>
            <h3 className="mb-1 text-xs text-muted-foreground">What the customer said</h3>
            <blockquote className="border-l-2 border-primary pl-3 whitespace-pre-line">
              {escalation.customer_request}
            </blockquote>
          </div>
        )}
        <div className="rounded-lg bg-primary/8 p-3">
          <p>
            <span className="font-medium">Why it needs you: </span>
            {escalation.summary}
          </p>
          {escalation.recommended_action && stage !== "completed" && (
            <p className="mt-1">
              <span className="font-medium">Recommended: </span>
              {escalation.recommended_action}
            </p>
          )}
        </div>

        {decisions.length > 0 && (
          <section>
            <h3 className="mb-2 font-medium">Decisions and calls back</h3>
            <ol className="space-y-2">
              {decisions.map((decision) => (
                <DecisionItem key={decision.id} decision={decision} />
              ))}
            </ol>
          </section>
        )}
        {escalation.human_call_at && stage === "executive_will_call" && (
          <p>
            <span className="font-medium">You will phone: </span>
            {formatMoment(escalation.human_call_at)}
          </p>
        )}
        {escalation.customer_update && (
          <p>
            <span className="font-medium">Latest: </span>
            {escalation.customer_update}
          </p>
        )}

        {turns && (
          <details>
            <summary className="cursor-pointer font-medium">Whole conversation</summary>
            <div className="mt-3 max-w-2xl">
              <Transcript turns={turns} />
            </div>
          </details>
        )}

        <section className="space-y-3 border-t pt-4">
          <h3 className="font-medium">Executive notes</h3>
          {notes.length > 0 && (
            <ul className="space-y-2">
              {notes.map((note) => (
                <li key={note.id}>
                  {note.note}
                  <Detail>
                    {note.author}, {formatMoment(note.created_at)}
                  </Detail>
                </li>
              ))}
            </ul>
          )}
          <NoteForm escalationId={escalation.id} />
        </section>

        {stage === "pending_customer_acceptance" && (
          <p className="rounded-lg bg-warning/10 p-3">
            The agent is calling the customer. The existing appointment stays until they accept. In
            this simulation, answer as the customer on the{" "}
            <Link href="/calls" className="font-medium underline underline-offset-4">
              AI Calling
            </Link>{" "}
            page.
          </p>
        )}
        {(stage === "executive_review" || stage === "executive_will_call") && (
          <section className="border-t pt-4">
            <ReviewForm escalation={escalation} />
          </section>
        )}
      </CardContent>
    </Card>
  )
}

function requested(escalation: Escalation): ReactNode {
  const { requested_day: day, requested_slots: slots, requested_location: place } = escalation
  if (place) return place
  if (!day) return <span className="text-muted-foreground">No other time or place</span>
  return (
    <>
      {formatDay(day)}
      <Detail>{slots?.map((slot) => SLOT_TIMES[slot]).join(" or ") || "No time given"}</Detail>
    </>
  )
}

function DecisionItem({ decision }: { decision: ExecutiveDecision }) {
  const { proposed_starts_at: start, proposed_ends_at: end } = decision
  return (
    <li className="rounded-lg bg-muted p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-medium">
          {REVIEW_ACTION_LABELS[decision.action]} by {decision.decided_by}
        </span>
        <Badge variant="outline">
          {CALLBACK_LABELS[decision.callback_status]}
          {decision.callback_attempts > 1 && `, ${decision.callback_attempts} attempts`}
        </Badge>
      </div>
      {start && end && (
        <p className="mt-1">
          Proposed: {formatDay(start)}, {formatPeriod(start, end)}
          {decision.proposed_address && `, at ${decision.proposed_address}`}
        </p>
      )}
      {decision.message && <p className="mt-1">Told the customer: {decision.message}</p>}
      {decision.customer_answer && <p className="mt-1">Answer: {decision.customer_answer}</p>}
      <Detail>
        {decision.notes}, {formatMoment(decision.created_at)}
      </Detail>
    </li>
  )
}

function Item({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 break-words">{children}</dd>
    </div>
  )
}

function Detail({ children }: { children: ReactNode }) {
  return <span className="block text-muted-foreground">{children}</span>
}
