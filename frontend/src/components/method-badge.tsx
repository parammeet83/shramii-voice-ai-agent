import { Badge } from "@/components/ui/badge"

const METHODS: Record<string, { label: string; className: string }> = {
  language_model: { label: "AI model", className: "bg-primary/10 text-primary" },
  fallback_no_model: {
    label: "Fallback, no AI model",
    className: "bg-secondary text-secondary-foreground",
  },
  fallback_model_error: {
    label: "AI model failed, sent to a person",
    className: "bg-warning/10 text-warning",
  },
  rules: { label: "Fixed rules", className: "bg-secondary text-secondary-foreground" },
  human: { label: "Person", className: "bg-success/10 text-success" },
}

/** Says how a result was made, so a rule-based result is never mistaken for an AI one. */
export function MethodBadge({ method }: { method: string | null }) {
  const known = method ? METHODS[method] : undefined
  return known ? <Badge className={known.className}>{known.label}</Badge> : null
}
