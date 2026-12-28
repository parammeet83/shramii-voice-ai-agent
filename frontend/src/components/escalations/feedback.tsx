"use client"

import { createContext, use, useState, type ReactNode } from "react"

import { cn } from "@/lib/utils"

interface Message {
  text: string
  failed?: boolean
}

const Feedback = createContext<(message: Message) => void>(() => {})

/** Shows what an executive action did. It stays when the case moves to the settled ones. */
export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState<Message | null>(null)
  return (
    <Feedback value={setMessage}>
      <div role="status" className="sticky top-16 z-10">
        {message && (
          <p
            className={cn(
              "mb-4 rounded-lg border bg-card p-3 text-sm font-medium shadow-sm",
              message.failed
                ? "border-destructive/30 text-destructive"
                : "border-success/30 text-success"
            )}
          >
            {message.text}
          </p>
        )}
      </div>
      {children}
    </Feedback>
  )
}

export const useFeedback = () => use(Feedback)
