import { LifeBuoy } from "lucide-react"
import type { Metadata } from "next"

import { PriorityBadge } from "@/components/badges"
import { EmptyState } from "@/components/empty-state"
import { PageHeader } from "@/components/page-header"
import { Card, CardContent } from "@/components/ui/card"
import { getEscalations } from "@/lib/api"
import { formatDay, formatPhone, sentenceCase } from "@/lib/format"

export const metadata: Metadata = { title: "Human Escalations" }

export default async function EscalationsPage() {
  const escalations = await getEscalations()
  return (
    <>
      <PageHeader
        title="Human Escalations"
        description="Unclear or urgent cases that an agent handed to a person."
      />
      {escalations.length === 0 ? (
        <EmptyState
          icon={LifeBuoy}
          title="No open cases"
          description="Cases appear here when an agent cannot decide safely, such as a burning smell or an unclear reply."
        />
      ) : (
        <ul className="space-y-3">
          {escalations.map((escalation) => (
            <li key={escalation.id}>
              <Card>
                <CardContent className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-medium">{escalation.summary}</p>
                    <p className="mt-1 text-muted-foreground">
                      {escalation.customer.full_name},{" "}
                      {formatPhone(escalation.customer.phone_number)}
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {sentenceCase(escalation.reason)}, raised {formatDay(escalation.created_at)}
                    </p>
                  </div>
                  <PriorityBadge priority={escalation.priority} />
                </CardContent>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
