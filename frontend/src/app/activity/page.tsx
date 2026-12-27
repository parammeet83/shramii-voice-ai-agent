import { Activity } from "lucide-react"
import type { Metadata } from "next"

import { EmptyState } from "@/components/empty-state"
import { PageHeader } from "@/components/page-header"
import { getSystemStatus } from "@/lib/api"

export const metadata: Metadata = { title: "Agent Activity" }

export default async function ActivityPage() {
  const { mongo_documents: documents } = await getSystemStatus()
  return (
    <>
      <PageHeader
        title="Agent Activity"
        description="Every agent decision with its one-line reason, stored in MongoDB."
      />
      <EmptyState
        icon={Activity}
        title={`${documents.agent_decision_logs} decisions, ${documents.rag_interaction_logs} customer questions`}
        description="Decisions will be listed here once the agents are built."
      />
    </>
  )
}
