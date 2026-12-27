import { APPLIANCE_LABELS, sentenceCase, SLOT_LABELS } from "@/lib/format"
import type { ExtractedDetails } from "@/lib/types"

/** What the detail agent understood. Unknown values are shown as not given, never guessed. */
export function ExtractedDetailsList({ details }: { details: ExtractedDetails }) {
  const slot = details.preferred_time_slot
  const rows = [
    ["Problem", details.problem_description],
    ["Landmark", details.address_landmark],
    ["Appliance", details.appliance_type && APPLIANCE_LABELS[details.appliance_type]],
    ["Preferred time", slot && SLOT_LABELS[slot]],
    ["Urgency", sentenceCase(details.urgency_level)],
    ["Confidence", `${Math.round(details.confidence * 100)}%`],
  ]
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-muted-foreground">{label}</dt>
          <dd className="break-words">
            {value || <span className="text-muted-foreground">Not given</span>}
          </dd>
        </div>
      ))}
    </dl>
  )
}
