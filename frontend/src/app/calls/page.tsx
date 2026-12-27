import type { Metadata } from "next"

import { CallDesk } from "@/components/calls/call-desk"
import { ModeNotice } from "@/components/mode-notice"
import { PageHeader } from "@/components/page-header"
import { getActiveCalls, getAgentStatus, getVisits } from "@/lib/api"

export const metadata: Metadata = { title: "AI Calling" }

export default async function CallsPage() {
  const [visits, active, status] = await Promise.all([
    getVisits(),
    getActiveCalls(),
    getAgentStatus(),
  ])
  const activeCalls = Object.fromEntries(
    active.map((call) => [
      call.visit_reference,
      { id: call.call_id, callingBack: call.status !== "in_progress" },
    ])
  )
  return (
    <>
      <PageHeader
        title="AI Calling"
        description="Practice calls about tomorrow's visits. The agent talks. You press a key, then answer aloud as the customer."
      />
      <ModeNotice status={status} />
      <CallDesk visits={visits} activeCalls={activeCalls} />
    </>
  )
}
