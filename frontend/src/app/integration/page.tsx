import { Database, ShieldAlert, Unplug, Webhook } from "lucide-react"
import type { Metadata } from "next"

import { PageHeader } from "@/components/page-header"
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"

export const metadata: Metadata = { title: "Integration Design" }

const SECTIONS = [
  {
    icon: Unplug,
    title: "APIs",
    text: "How the booking platform sends visits in and reads the final schedule.",
  },
  {
    icon: Webhook,
    title: "Webhooks",
    text: "How telephony events and visit changes are delivered between the two systems.",
  },
  {
    icon: Database,
    title: "Database tables",
    text: "Which tables are shared, and which system owns each record.",
  },
  {
    icon: ShieldAlert,
    title: "Failure handling",
    text: "Retries, duplicate events, missed calls and what happens when a service is down.",
  },
]

export default function IntegrationPage() {
  return (
    <>
      <PageHeader
        title="Integration Design"
        description="How this would plug into an existing booking platform. The design is not written yet. These are the four parts it will cover."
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
