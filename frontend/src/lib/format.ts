import type {
  Appliance,
  CallbackStatus,
  CallStatus,
  DecisionType,
  ReviewAction,
  ReviewStage,
  SlotCode,
  VisitStatus,
} from "@/lib/types"

export const APPLIANCE_LABELS: Record<Appliance, string> = {
  refrigerator: "Refrigerator",
  washing_machine: "Washing machine",
  air_conditioner: "Air conditioner",
  microwave: "Microwave",
}

export const STATUS_LABELS: Record<VisitStatus, string> = {
  scheduled: "Not confirmed",
  confirmed: "Confirmed",
  reschedule_requested: "Wants new time",
  needs_human: "Needs a person",
  cancelled: "Cancelled",
  completed: "Completed",
}

export const SLOT_LABELS: Record<SlotCode, string> = {
  morning: "Morning",
  late_morning: "Late morning",
  afternoon: "Afternoon",
  evening: "Evening",
}

/** The fixed visit times, as in backend/app/core/slots.py */
export const SLOT_TIMES: Record<SlotCode, string> = {
  morning: "9–11 am",
  late_morning: "11 am–1 pm",
  afternoon: "2–4 pm",
  evening: "4–6 pm",
}

export const DECISION_LABELS: Record<DecisionType, string> = {
  CONFIRM_VISIT: "Visit confirmed",
  CANCEL_VISIT: "Visit cancelled",
  RESCHEDULE_VISIT: "Visit moved",
  ASSIGN_WAITLIST_CUSTOMER: "Free slot given to the waiting list",
  HUMAN_HANDOFF: "Sent to the customer care executive",
  NO_ANSWER_RETRY: "Call again later",
  INVALID_INPUT_RETRY: "Asked again after a wrong choice",
  DO_NOT_CALL: "Added to the do-not-call list",
}

export const STAGE_LABELS: Record<ReviewStage, string> = {
  executive_review: "Needs your decision",
  pending_customer_acceptance: "Waiting for the customer",
  executive_will_call: "You will phone",
  completed: "Settled",
}

export const REVIEW_ACTION_LABELS: Record<ReviewAction, string> = {
  accept: "Request accepted",
  reject: "Request rejected",
  clarify: "Question asked",
  move: "Another time proposed",
  keep: "Appointment kept",
  cancel: "Cancellation proposed",
  human_call: "Personal call planned",
}

export const CALLBACK_LABELS: Record<CallbackStatus, string> = {
  pending: "Calling the customer",
  accepted: "Customer accepted",
  rejected: "Customer did not accept",
  answered: "Customer answered",
  no_answer: "No answer",
  opted_out: "Asked for no more calls",
  slot_taken: "Accepted, but the time was taken",
  not_needed: "Agreed directly",
}

export const CALL_STATUS_LABELS: Record<CallStatus, string> = {
  in_progress: "In progress",
  no_answer: "No answer",
  not_called: "Not called",
  waiting_for_human: "With the executive",
  calling_back: "Calling back",
  completed: "Completed",
}

export const LANGUAGE_LABELS = { en: "English", hi: "Hindi" } as const

/** The API sends dates and times in the business time zone, so no conversion is needed here. */
export function formatDay(isoDate: string): string {
  return new Date(`${isoDate.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  })
}

/** "2026-01-05T09:20:00+05:30" to "Mon, 5 Jan, 9:20 am" */
export function formatMoment(iso: string): string {
  return `${formatDay(iso)}, ${formatTime(iso)}`
}

/** "2026-01-05T09:00:00+05:30" or "09:00:00" to "9 am" */
export function formatTime(value: string): string {
  const time = value.includes("T") ? value.slice(11) : value
  const [hour, minute] = time.split(":").map(Number)
  const suffix = hour < 12 ? "am" : "pm"
  const minutes = minute === 0 ? "" : `:${String(minute).padStart(2, "0")}`
  return `${hour % 12 || 12}${minutes} ${suffix}`
}

export function formatPeriod(start: string, end: string): string {
  const from = formatTime(start)
  const to = formatTime(end)
  // The suffix is only needed twice when the period crosses noon.
  const sameHalf = from.slice(-2) === to.slice(-2)
  return `${sameHalf ? from.slice(0, -3) : from}–${to}`
}

/** "+910987654101" to "+91 09876 54101" */
export function formatPhone(phone: string): string {
  return phone.replace(/^\+91(\d{5})(\d+)$/, "+91 $1 $2")
}

export function sentenceCase(value: string): string {
  const words = value.replaceAll("_", " ")
  return words.charAt(0).toUpperCase() + words.slice(1)
}
