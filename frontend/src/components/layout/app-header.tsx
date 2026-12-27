import Link from "next/link"
import { Suspense } from "react"

import { StatusDot } from "@/components/status-dot"
import { Separator } from "@/components/ui/separator"
import { SidebarTrigger } from "@/components/ui/sidebar"
import { Skeleton } from "@/components/ui/skeleton"
import { getReadiness } from "@/lib/api"

export function AppHeader() {
  return (
    <header className="sticky top-0 z-10 flex h-16 shrink-0 items-center gap-3 border-b bg-card px-4 md:px-6">
      <SidebarTrigger />
      <Separator orientation="vertical" className="h-5 data-vertical:self-center" />
      <p className="truncate text-sm text-muted-foreground">
        Appliance repair, Pune <span className="hidden sm:inline">(demo data)</span>
      </p>
      <div className="ml-auto">
        <Suspense fallback={<Skeleton className="h-5 w-32" />}>
          <ConnectionStatus />
        </Suspense>
      </div>
    </header>
  )
}

async function ConnectionStatus() {
  const readiness = await getReadiness()
  const [tone, label] =
    readiness === null
      ? (["bad", "API offline"] as const)
      : readiness.status === "ready"
        ? (["good", "Systems connected"] as const)
        : (["warn", "Database problem"] as const)
  return (
    <Link href="/settings" className="flex items-center gap-2 rounded-md text-sm whitespace-nowrap hover:underline">
      <StatusDot tone={tone} />
      {label}
    </Link>
  )
}
