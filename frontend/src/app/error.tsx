"use client"

import { ServerOff } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty"

export default function ErrorPage({ retry }: { error: unknown; retry: () => void }) {
  return (
    <Card>
      <Empty className="min-h-96">
        <EmptyHeader>
          <EmptyMedia variant="icon">
            <ServerOff aria-hidden />
          </EmptyMedia>
          <EmptyTitle>This page could not load its data</EmptyTitle>
          <EmptyDescription>
            Check that the backend and both databases are running, then try again. The README lists
            the start commands.
          </EmptyDescription>
        </EmptyHeader>
        <EmptyContent>
          <Button onClick={() => retry()}>Try again</Button>
        </EmptyContent>
      </Empty>
    </Card>
  )
}
