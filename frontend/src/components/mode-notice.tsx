import { StatusDot } from "@/components/status-dot"
import type { AgentStatus } from "@/lib/types"

/** Says whether replies are read by a language model or by the built-in fallback. */
export function ModeNotice({ status }: { status: AgentStatus }) {
  const live = status.mode === "language_model"
  const left = Math.max(status.requests_allowed - status.requests_used, 0)
  return (
    <p className="mb-4 flex items-start gap-2 text-sm text-muted-foreground">
      <span className="flex h-5 items-center">
        <StatusDot tone={live && !status.note ? "good" : "warn"} />
      </span>
      {live
        ? `Replies are read by ${status.model} (${status.provider}, free plan). ${left} of ${status.requests_allowed} AI requests left in 24 hours.${status.note ? ` ${status.note}. New replies go to the executive.` : ""}`
        : `Fallback mode: replies are read by fixed keyword rules, not by an AI model. ${status.note}.`}
    </p>
  )
}
