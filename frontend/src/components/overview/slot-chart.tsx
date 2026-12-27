"use client"

import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts"

import {
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart"
import { formatPeriod } from "@/lib/format"
import type { SlotLoad } from "@/lib/types"

const config = {
  booked: { label: "Booked", color: "var(--chart-1)" },
  free: { label: "Free", color: "var(--chart-2)" },
} satisfies ChartConfig

/** Technicians booked and free in each time slot. */
export function SlotChart({ slots }: { slots: SlotLoad[] }) {
  const data = slots.map((slot) => ({
    period: formatPeriod(slot.start, slot.end),
    booked: slot.booked,
    free: slot.free,
  }))
  const capacity = Math.max(1, ...slots.map((slot) => slot.booked + slot.free))
  return (
    <ChartContainer config={config} className="aspect-auto h-64 w-full">
      <BarChart data={data} accessibilityLayer margin={{ left: -24, right: 0, top: 8 }}>
        <CartesianGrid vertical={false} />
        <XAxis dataKey="period" tickLine={false} axisLine={false} tickMargin={10} interval={0} />
        <YAxis
          allowDecimals={false}
          domain={[0, "dataMax"]}
          tickCount={capacity + 1}
          tickLine={false}
          axisLine={false}
        />
        <ChartTooltip content={<ChartTooltipContent />} />
        <ChartLegend content={<ChartLegendContent />} />
        <Bar
          dataKey="booked"
          stackId="slot"
          fill="var(--color-booked)"
          maxBarSize={56}
          isAnimationActive={false}
        />
        <Bar
          dataKey="free"
          stackId="slot"
          fill="var(--color-free)"
          maxBarSize={56}
          radius={[4, 4, 0, 0]}
          isAnimationActive={false}
        />
      </BarChart>
    </ChartContainer>
  )
}
