import { Hourglass } from "lucide-react"
import type { Metadata } from "next"

import { DoNotCallBadge, PriorityBadge } from "@/components/badges"
import { EmptyState } from "@/components/empty-state"
import { PageHeader } from "@/components/page-header"
import { Card } from "@/components/ui/card"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { getWaitingList } from "@/lib/api"
import { APPLIANCE_LABELS, formatDay, SLOT_LABELS } from "@/lib/format"

export const metadata: Metadata = { title: "Waiting List" }

export default async function WaitingListPage() {
  const entries = await getWaitingList()
  return (
    <>
      <PageHeader
        title="Waiting List"
        description="Customers waiting for a free slot. Higher priority comes first, then the longest wait."
      />
      {entries.length === 0 ? (
        <EmptyState
          icon={Hourglass}
          title="Nobody is waiting"
          description="Customers without a visit will appear here."
        />
      ) : (
        <Card className="py-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Customer</TableHead>
                <TableHead>Appliance and problem</TableHead>
                <TableHead>Preferred slot</TableHead>
                <TableHead>Priority</TableHead>
                <TableHead className="pr-4">Waiting since</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {entries.map((entry) => (
                <TableRow key={entry.id}>
                  <TableCell className="pl-4 font-medium">
                    <p>{entry.customer.full_name}</p>
                    {entry.customer.do_not_phone && <DoNotCallBadge />}
                  </TableCell>
                  <TableCell className="min-w-64 py-3 whitespace-normal">
                    <p>{APPLIANCE_LABELS[entry.appliance_type]}</p>
                    <p className="text-muted-foreground">{entry.issue_description}</p>
                  </TableCell>
                  <TableCell>
                    {entry.preferred_slot ? SLOT_LABELS[entry.preferred_slot] : "Any time"}
                  </TableCell>
                  <TableCell>
                    <PriorityBadge priority={entry.priority} />
                  </TableCell>
                  <TableCell className="pr-4">{formatDay(entry.joined_at)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Card>
      )}
    </>
  )
}
