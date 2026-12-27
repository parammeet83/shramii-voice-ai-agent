import { CalendarCheck, Hourglass, LifeBuoy, Wrench } from "lucide-react"

import { SlotChart } from "@/components/overview/slot-chart"
import { PageHeader } from "@/components/page-header"
import { StatusBadge } from "@/components/badges"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { getOverview } from "@/lib/api"
import { APPLIANCE_LABELS, formatDay } from "@/lib/format"
import type { Appliance, VisitStatus } from "@/lib/types"

export default async function OverviewPage() {
  const overview = await getOverview()
  const freeSlots = overview.slots.reduce((sum, slot) => sum + slot.free, 0)
  const confirmed = overview.visits_by_status.confirmed ?? 0
  const stats = [
    {
      label: "Visits tomorrow",
      value: overview.visits,
      detail: `${confirmed} confirmed`,
      icon: CalendarCheck,
    },
    {
      label: "Technicians",
      value: overview.technicians,
      detail: `${freeSlots} free slots left`,
      icon: Wrench,
    },
    {
      label: "Waiting list",
      value: overview.waiting,
      detail: "Customers without a visit",
      icon: Hourglass,
    },
    {
      label: "Need a person",
      value: overview.unresolved_escalations,
      detail: "Cases not resolved",
      icon: LifeBuoy,
    },
  ]
  const appliances = Object.entries(overview.visits_by_appliance) as [Appliance, number][]
  const statuses = Object.entries(overview.visits_by_status) as [VisitStatus, number][]
  const largest = Math.max(1, ...appliances.map(([, count]) => count))

  return (
    <>
      <PageHeader
        title="Overview"
        description={`Repair visits for tomorrow, ${formatDay(overview.date)}.`}
      />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map((stat) => (
          <Card key={stat.label}>
            <CardContent>
              <div className="flex items-center justify-between gap-2 text-muted-foreground">
                <p className="text-sm">{stat.label}</p>
                <stat.icon className="size-4 shrink-0" aria-hidden />
              </div>
              <p className="mt-3 text-3xl font-semibold tracking-tight tabular-nums">
                {stat.value}
              </p>
              <p className="mt-1 text-xs text-muted-foreground">{stat.detail}</p>
            </CardContent>
          </Card>
        ))}
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Technicians by time slot</CardTitle>
            <CardDescription>How many are booked and how many are free</CardDescription>
          </CardHeader>
          <CardContent>
            <SlotChart slots={overview.slots} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Visits by appliance</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-1 flex-col justify-between gap-6">
            <ul className="space-y-4">
              {appliances.map(([appliance, count]) => (
                <li key={appliance}>
                  <div className="flex justify-between text-sm">
                    <span>{APPLIANCE_LABELS[appliance]}</span>
                    <span className="font-medium tabular-nums">{count}</span>
                  </div>
                  <div className="mt-1.5 h-1.5 rounded-full bg-muted">
                    <div
                      className="h-full rounded-full bg-primary"
                      style={{ width: `${(count / largest) * 100}%` }}
                    />
                  </div>
                </li>
              ))}
            </ul>
            <ul className="space-y-2 border-t pt-4">
              {statuses.map(([status, count]) => (
                <li key={status} className="flex items-center justify-between text-sm">
                  <StatusBadge status={status} />
                  <span className="font-medium tabular-nums">{count}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </>
  )
}
