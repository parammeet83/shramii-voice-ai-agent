import { MessagesSquare } from "lucide-react"
import type { Metadata } from "next"

import { EmptyState } from "@/components/empty-state"
import { PageHeader } from "@/components/page-header"
import { getSystemStatus } from "@/lib/api"

export const metadata: Metadata = { title: "Conversations" }

export default async function ConversationsPage() {
  const { mongo_documents: documents } = await getSystemStatus()
  return (
    <>
      <PageHeader
        title="Conversations"
        description="Call transcripts and the details taken from each one, stored in MongoDB."
      />
      <EmptyState
        icon={MessagesSquare}
        title={`${documents.call_transcripts} transcripts, ${documents.extracted_customer_details} extracted details`}
        description="Transcripts will be listed here once the calling and detail agents are built."
      />
    </>
  )
}
