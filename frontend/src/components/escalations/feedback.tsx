"use client"

import { createContext, use, useState, type ReactNode } from "react"

const Feedback = createContext<(message: string | null) => void>(() => {})

/** Shows what an executive action did. It stays when the case moves to the settled ones. */
export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState<string | null>(null)
  return (
    <Feedback value={setMessage}>
      <div role="status" className="sticky top-16 z-10">
        {message && (
          <p className="mb-4 rounded-lg border border-success/30 bg-card p-3 text-sm font-medium text-success shadow-sm">
            {message}
          </p>
        )}
      </div>
      {children}
    </Feedback>
  )
}

export const useFeedback = () => use(Feedback)
