import { LifeBuoy } from "lucide-react"
import type { Metadata } from "next"

import { EmptyState } from "@/components/empty-state"
import { FeedbackProvider } from "@/components/escalations/feedback"
import { ReviewCase } from "@/components/escalations/review-case"
import { PageHeader } from "@/components/page-header"
import { getReviewCases } from "@/lib/api"

export const metadata: Metadata = { title: "Human Escalations" }

export default async function EscalationsPage() {
  const { open, settled } = await getReviewCases()
  return (
    <FeedbackProvider>
      <PageHeader
        title="Human Escalations"
        description="Requests the agent must not decide alone. You decide, the agent calls the customer, and the appointment changes only if they accept."
      />
      {open.length === 0 ? (
        <EmptyState
          icon={LifeBuoy}
          title="No open cases"
          description="Cases appear here when a customer wants another time, date or place, asks for something else, or reports a danger."
        />
      ) : (
        <ul className="space-y-4">
          {open.map((escalation) => (
            <li key={escalation.id}>
              <ReviewCase escalation={escalation} />
            </li>
          ))}
        </ul>
      )}
      {settled.length > 0 && (
        <details className="mt-8">
          <summary className="cursor-pointer font-medium">
            Settled cases ({settled.length})
          </summary>
          <ul className="mt-4 space-y-4">
            {settled.map((escalation) => (
              <li key={escalation.id}>
                <ReviewCase escalation={escalation} />
              </li>
            ))}
          </ul>
        </details>
      )}
    </FeedbackProvider>
  )
}
