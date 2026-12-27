import type { Metadata } from "next"
import type { ReactNode } from "react"

import { PageHeader } from "@/components/page-header"
import { StatusDot } from "@/components/status-dot"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { getReadiness, getSystemStatus } from "@/lib/api"
import { sentenceCase } from "@/lib/format"
import type { DatabaseHealth } from "@/lib/types"

export const metadata: Metadata = { title: "Settings" }

export default async function SettingsPage() {
  const readiness = await getReadiness()
  // The status endpoint reads MongoDB, so only ask for it when both databases are up.
  const system = readiness?.status === "ready" ? await getSystemStatus() : null
  return (
    <>
      <PageHeader
        title="Settings"
        description="Live connection status and current configuration. Values are changed in the .env file."
      />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Connections</CardTitle>
            <CardDescription>Checked when this page loaded</CardDescription>
          </CardHeader>
          <CardContent>
            <dl className="divide-y">
              <Row label="API">
                <StatusDot tone={readiness ? "good" : "bad"} />
                {readiness ? "Connected" : "Offline"}
              </Row>
              {readiness && (
                <>
                  <DatabaseRow label="PostgreSQL" health={readiness.databases.postgresql} />
                  <DatabaseRow label="MongoDB" health={readiness.databases.mongodb} />
                </>
              )}
            </dl>
          </CardContent>
        </Card>
        {system && (
          <Card>
            <CardHeader>
              <CardTitle>Configuration</CardTitle>
              <CardDescription>AI keys are optional at this stage</CardDescription>
            </CardHeader>
            <CardContent>
              <dl className="divide-y">
                <Row label="Environment">{sentenceCase(system.environment)}</Row>
                <Row label="Time zone">{system.business_timezone}</Row>
                <Row label="Language model">
                  <Configured value={system.llm_configured} />
                </Row>
                <Row label="LangSmith tracing">
                  <Configured value={system.langsmith_configured} />
                </Row>
              </dl>
            </CardContent>
          </Card>
        )}
      </div>
    </>
  )
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 py-3">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="flex items-center gap-2 text-right font-medium">{children}</dd>
    </div>
  )
}

function DatabaseRow({ label, health }: { label: string; health: DatabaseHealth }) {
  const up = health.status === "up"
  return (
    <Row label={label}>
      <StatusDot tone={up ? "good" : "bad"} />
      {up ? `Connected, version ${health.version?.split(" ")[0]}` : `Down (${health.error})`}
    </Row>
  )
}

function Configured({ value }: { value: boolean }) {
  return (
    <>
      <StatusDot tone={value ? "good" : "off"} />
      {value ? "Configured" : "Not configured"}
    </>
  )
}
