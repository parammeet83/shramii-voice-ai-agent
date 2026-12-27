import { cn } from "cn"

const TONES = { good: "bg-success", warn: "bg-warning", bad: "bg-destructive", off: "bg-input" }

/** Always shown next to a text label, so color is never the only signal. */
export function StatusDot({ tone }: { tone: keyof typeof TONES }) {
  return <span aria-hidden className={cn("size-2 shrink-0 rounded-full", TONES[tone])} />
}
