import { PhoneOff, TriangleAlert } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { STATUS_LABELS, sentenceCase } from "@/lib/format"
import type { Escalation, Priority, VisitStatus } from "@/lib/types"

const STATUS_STYLES: Record<VisitStatus, string> = {
  scheduled: "bg-secondary text-secondary-foreground",
  confirmed: "bg-success/10 text-success",
  reschedule_requested: "bg-warning/10 text-warning",
  needs_human: "bg-destructive/10 text-destructive",
  cancelled: "bg-muted text-muted-foreground line-through",
  completed: "bg-primary/10 text-primary",
}

export function StatusBadge({ status }: { status: VisitStatus }) {
  return <Badge className={STATUS_STYLES[status]}>{STATUS_LABELS[status]}</Badge>
}

const PRIORITY_STYLES: Record<Priority, string> = {
  normal: "bg-secondary text-secondary-foreground",
  high: "bg-warning/10 text-warning",
  urgent: "bg-destructive/10 text-destructive",
}

export function PriorityBadge({ priority }: { priority: Priority }) {
  return <Badge className={PRIORITY_STYLES[priority]}>{sentenceCase(priority)}</Badge>
}

/** Solid, unlike every other badge, so that it is not overlooked. */
export function DoNotCallBadge() {
  return (
    <Badge className="bg-destructive font-semibold text-white">
      <PhoneOff aria-hidden />
      DO NOT CALL
    </Badge>
  )
}

export function DangerBadge({ danger }: { danger: NonNullable<Escalation["danger"]> }) {
  return (
    <Badge className="bg-destructive font-semibold text-white">
      <TriangleAlert aria-hidden />
      {danger === "gas" ? "GAS DANGER" : "ELECTRICAL DANGER"}
    </Badge>
  )
}
