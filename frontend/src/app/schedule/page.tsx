import type { Metadata } from "next"

import { DoNotCallBadge, StatusBadge } from "@/components/badges"
import { PageHeader } from "@/components/page-header"
import { Card } from "@/components/ui/card"
import { getSchedule } from "@/lib/api"
import { APPLIANCE_LABELS, formatDay, formatPeriod, SLOT_LABELS } from "@/lib/format"
import type { Visit } from "@/lib/types"

export const metadata: Metadata = { title: "Technician Schedule" }

export default async function SchedulePage() {
  const { date, slots, technicians, allocations } = await getSchedule()
  return (
    <>
      <PageHeader
        title="Technician Schedule"
        description={`${allocations.length} visits booked for ${formatDay(date)}. The database refuses overlapping bookings for the same technician.`}
      />
      <Card className="overflow-x-auto py-0">
        <table className="w-full min-w-4xl table-fixed text-sm">
          <thead>
            <tr className="border-b text-left">
              <th scope="col" className="w-48 p-4 font-medium">
                Technician
              </th>
              {slots.map((slot) => (
                <th key={slot.code} scope="col" className="border-l p-4 font-medium">
                  {SLOT_LABELS[slot.code]}
                  <span className="block text-xs font-normal text-muted-foreground">
                    {formatPeriod(slot.start, slot.end)}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {technicians.map((technician) => (
              <tr key={technician.id} className="border-b align-top last:border-0">
                <th scope="row" className="p-4 text-left font-medium">
                  {technician.full_name}
                  {!technician.is_active && " (not active)"}
                  <span className="mt-1 block text-xs font-normal text-muted-foreground">
                    {technician.skills.map((skill) => APPLIANCE_LABELS[skill]).join(", ")}
                  </span>
                </th>
                {slots.map((slot) => {
                  const allocation = allocations.find(
                    (entry) =>
                      entry.technician_id === technician.id &&
                      // Compare overlap, so a booking at an unusual time is still shown.
                      entry.starts_at.slice(11, 19) < slot.end &&
                      entry.ends_at.slice(11, 19) > slot.start
                  )
                  return (
                    <td key={slot.code} className="border-l p-2">
                      {allocation ? <VisitBlock visit={allocation.visit} /> : <FreeBlock />}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  )
}

function VisitBlock({ visit }: { visit: Visit }) {
  return (
    <div className="flex h-full min-h-28 flex-col items-start rounded-lg bg-primary/8 p-3">
      <p className="font-medium">{visit.customer.full_name}</p>
      <p className="text-muted-foreground">{APPLIANCE_LABELS[visit.appliance_type]}</p>
      {visit.customer.do_not_phone && <DoNotCallBadge />}
      <div className="mt-auto flex w-full flex-wrap items-center justify-between gap-1 pt-2">
        <StatusBadge status={visit.status} />
        <span className="font-mono text-xs text-muted-foreground">{visit.reference}</span>
      </div>
    </div>
  )
}

function FreeBlock() {
  return (
    <div className="flex min-h-28 items-center justify-center rounded-lg border border-dashed text-muted-foreground">
      Free
    </div>
  )
}
