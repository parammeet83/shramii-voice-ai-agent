import { cn } from "cn"

import type { Turn } from "@/lib/types"

const SPEAKERS = { agent: "Shramii AI", customer: "Customer", system: "" }

export function Transcript({ turns }: { turns: Turn[] }) {
  if (turns.length === 0) {
    return <p className="text-sm text-muted-foreground">Nothing was said.</p>
  }
  return (
    <ol className="space-y-3 text-sm">
      {turns.map((turn, index) =>
        turn.speaker === "system" ? (
          <li key={index} className="text-center text-xs text-muted-foreground">
            {turn.text}
          </li>
        ) : (
          <li
            key={index}
            className={cn("max-w-[85%]", turn.speaker === "customer" && "ml-auto text-right")}
          >
            <p className="mb-1 text-xs text-muted-foreground">{SPEAKERS[turn.speaker]}</p>
            <p
              className={cn(
                "inline-block rounded-lg px-3 py-2 text-left break-words whitespace-pre-line",
                turn.speaker === "customer" ? "bg-primary text-primary-foreground" : "bg-muted"
              )}
            >
              {turn.text}
            </p>
          </li>
        )
      )}
    </ol>
  )
}
