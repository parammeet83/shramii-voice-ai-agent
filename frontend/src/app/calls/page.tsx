import type { Metadata } from "next"

import { StatusBadge } from "@/components/badges"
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
import { getSchedule } from "@/lib/api"
import {
  APPLIANCE_LABELS,
  formatDay,
  formatPeriod,
  formatPhone,
  LANGUAGE_LABELS,
} from "@/lib/format"

export const metadata: Metadata = { title: "AI Calling" }

export default async function CallsPage() {
  const schedule = await getSchedule()
  return (
    <>
      <PageHeader
        title="AI Calling"
        description={`Customers to call about their visit on ${formatDay(schedule.date)}. The calling agent is not built yet, so no calls have been made.`}
      />
      <Card className="py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Visit</TableHead>
              <TableHead>Customer</TableHead>
              <TableHead>Call language</TableHead>
              <TableHead>Appliance</TableHead>
              <TableHead>Time</TableHead>
              <TableHead className="pr-4">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {schedule.allocations.map(({ visit }) => (
              <TableRow key={visit.id}>
                <TableCell className="py-3 pl-4 font-mono text-xs">{visit.reference}</TableCell>
                <TableCell>
                  <p className="font-medium">{visit.customer.full_name}</p>
                  <p className="text-muted-foreground tabular-nums">
                    {formatPhone(visit.customer.phone_number)}
                  </p>
                </TableCell>
                <TableCell>{LANGUAGE_LABELS[visit.customer.preferred_language]}</TableCell>
                <TableCell>{APPLIANCE_LABELS[visit.appliance_type]}</TableCell>
                <TableCell>{formatPeriod(visit.starts_at, visit.ends_at)}</TableCell>
                <TableCell className="pr-4">
                  <StatusBadge status={visit.status} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
    </>
  )
}
