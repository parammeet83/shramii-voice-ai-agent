import { ChevronDown, MessagesSquare } from "lucide-react"
import type { Metadata } from "next"

import { EmptyState } from "@/components/empty-state"
import { ExtractedDetailsList } from "@/components/extracted-details"
import { MethodBadge } from "@/components/method-badge"
import { PageHeader } from "@/components/page-header"
import { Transcript } from "@/components/transcript"
import { Badge } from "@/components/ui/badge"
import { Card } from "@/components/ui/card"
import { getConversations } from "@/lib/api"
import { CALL_STATUS_LABELS, formatMoment } from "@/lib/format"

export const metadata: Metadata = { title: "Conversations" }

export default async function ConversationsPage() {
  const conversations = await getConversations()
  return (
    <>
      <PageHeader
        title="Conversations"
        description="The latest 50 calls, with the transcript and the details taken from each one."
      />
      {conversations.length === 0 ? (
        <EmptyState
          icon={MessagesSquare}
          title="No calls yet"
          description="Start one on the AI Calling page. Its transcript will appear here."
        />
      ) : (
        <ul className="space-y-3">
          {conversations.map((call) => (
            <li key={call.call_id}>
              <Card className="py-0">
                <details className="group">
                  <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-4 gap-y-1 rounded-xl p-4 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 [&::-webkit-details-marker]:hidden">
                    <span className="font-medium">{call.customer_name ?? "Unknown customer"}</span>
                    <span className="font-mono text-xs text-muted-foreground">
                      {call.visit_reference}
                    </span>
                    <Badge variant="secondary">{CALL_STATUS_LABELS[call.status]}</Badge>
                    <span className="ml-auto flex items-center gap-2 text-muted-foreground">
                      {formatMoment(call.created_at)}
                      <ChevronDown
                        aria-hidden
                        className="size-4 transition-transform group-open:rotate-180"
                      />
                    </span>
                  </summary>
                  <div className="grid gap-6 border-t p-4 lg:grid-cols-[1fr_20rem]">
                    <Transcript turns={call.turns} />
                    {call.extracted_details && (
                      <section>
                        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                          <h2 className="font-medium">Extracted details</h2>
                          <MethodBadge method={call.extraction_method} />
                        </div>
                        <ExtractedDetailsList details={call.extracted_details} />
                      </section>
                    )}
                  </div>
                </details>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
