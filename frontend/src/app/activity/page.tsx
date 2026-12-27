import { Activity } from "lucide-react"
import type { Metadata } from "next"

import { EmptyState } from "@/components/empty-state"
import { MethodBadge } from "@/components/method-badge"
import { ModeNotice } from "@/components/mode-notice"
import { PageHeader } from "@/components/page-header"
import { Badge } from "@/components/ui/badge"
import { Card } from "@/components/ui/card"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { getAgentDecisions, getAgentStatus } from "@/lib/api"
import { formatMoment, sentenceCase } from "@/lib/format"

export const metadata: Metadata = { title: "Agent Activity" }

export default async function ActivityPage() {
  const [status, decisions] = await Promise.all([getAgentStatus(), getAgentDecisions()])
  return (
    <>
      <PageHeader
        title="Agent Activity"
        description="The latest 100 choices made by the three agents, each with its reason."
      />
      <ModeNotice status={status} />
      {decisions.length === 0 ? (
        <EmptyState
          icon={Activity}
          title="No activity yet"
          description="Start a call on the AI Calling page. Every choice the agents make will appear here."
        />
      ) : (
        <Card className="py-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Time</TableHead>
                <TableHead>Agent</TableHead>
                <TableHead>Customer</TableHead>
                <TableHead>Choice and reason</TableHead>
                <TableHead className="pr-4">Made by</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {decisions.map((item) => (
                <TableRow key={item.id}>
                  <TableCell className="pl-4 text-muted-foreground">
                    {formatMoment(item.created_at)}
                  </TableCell>
                  <TableCell>{sentenceCase(item.agent)}</TableCell>
                  <TableCell>{item.customer_name}</TableCell>
                  <TableCell className="min-w-80 py-3 whitespace-normal">
                    <span className="font-medium">
                      {sentenceCase(item.decision.toLowerCase())}
                    </span>
                    {item.sent_to_human && (
                      <Badge className="ml-2 bg-warning/10 text-warning">Sent to the executive</Badge>
                    )}
                    <p className="text-muted-foreground">{item.reason}</p>
                  </TableCell>
                  <TableCell className="pr-4">
                    <MethodBadge method={item.method} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
    </>
  )
}
