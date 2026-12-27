import { Badge } from "@/components/ui/badge"
import { STATUS_LABELS, sentenceCase } from "@/lib/format"
import type { Priority, VisitStatus } from "@/lib/types"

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
