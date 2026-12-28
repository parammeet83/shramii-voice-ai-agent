import { Database, ShieldAlert, Unplug, Webhook } from "lucide-react"
import type { Metadata } from "next"

import { PageHeader } from "@/components/page-header"
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"

export const metadata: Metadata = { title: "Integration Design" }

const SECTIONS = [
  {
    icon: Unplug,
    title: "APIs",
    text: "The booking platform keeps customers, bookings and technicians. An integration service reads them over REST and sends back only agreed changes, each with an idempotency key.",
  },
  {
    icon: Webhook,
    title: "Webhooks",
    text: "Signed events for new, changed and cancelled bookings, the waiting list and technicians. In return: call completed, and human review required.",
  },
  {
    icon: Database,
    title: "Database tables",
    text: "PostgreSQL holds bookings, cases and the schedule, and refuses to book a technician twice. MongoDB holds conversations, extracted details and decisions.",
  },
  {
    icon: ShieldAlert,
    title: "Failure handling",
    text: "Agreed changes wait until the platform accepts them. Repeated events change nothing. When in doubt, the booking stays and a person decides.",
  },
]

export default function IntegrationPage() {
  return (
    <>
      <PageHeader
        title="Integration Design"
        description="How this would plug into an existing booking platform. This is a proposal: no platform is connected. The full design is in docs/INTEGRATION_DESIGN.md."
      />
      <div className="grid gap-4 sm:grid-cols-2">
        {SECTIONS.map((section) => (
          <Card key={section.title}>
            <CardHeader>
              <section.icon className="mb-2 size-5 text-primary" aria-hidden />
              <CardTitle>{section.title}</CardTitle>
              <CardDescription>{section.text}</CardDescription>
            </CardHeader>
          </Card>
        ))}
      </div>
    </>
  )
}
