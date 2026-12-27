// Shapes returned by the FastAPI backend (backend/app/schemas).

export type Appliance =
  | "refrigerator"
  | "washing_machine"
  | "air_conditioner"
  | "microwave"

export type VisitStatus =
  | "scheduled"
  | "confirmed"
  | "reschedule_requested"
  | "needs_human"
  | "cancelled"
  | "completed"

export type Priority = "normal" | "high" | "urgent"

export type SlotCode = "morning" | "late_morning" | "afternoon" | "evening"

export type SlotLoad = {
  code: SlotCode
  start: string
  end: string
  booked: number
  free: number
}

export type Overview = {
  date: string
  customers: number
  visits: number
  visits_by_status: Partial<Record<VisitStatus, number>>
  visits_by_appliance: Partial<Record<Appliance, number>>
  technicians: number
  waiting: number
  unresolved_escalations: number
  slots: SlotLoad[]
}

export type Customer = {
  id: string
  full_name: string
  phone_number: string
  preferred_language: "en" | "hi"
  address_line: string
  landmark: string | null
  city: string
  postal_code: string
}

export type CustomerPage = { total: number; items: Customer[] }

export type Technician = {
  id: string
  employee_code: string
  full_name: string
  skills: Appliance[]
  is_active: boolean
}

export type Visit = {
  id: string
  reference: string
  appliance_type: Appliance
  appliance_brand: string | null
  issue_description: string | null
  starts_at: string
  ends_at: string
  status: VisitStatus
  priority: Priority
  customer: Customer
}

export type Allocation = {
  id: string
  technician_id: string
  starts_at: string
  ends_at: string
  reason: string | null
  visit: Visit
}

export type Schedule = {
  date: string
  slots: SlotLoad[]
  technicians: Technician[]
  allocations: Allocation[]
}

export type WaitingEntry = {
  id: string
  appliance_type: Appliance
  appliance_brand: string | null
  issue_description: string | null
  preferred_date: string | null
  preferred_slot: SlotCode | null
  priority: Priority
  joined_at: string
  customer: Customer
}

export type Escalation = {
  id: string
  reason: string
  summary: string
  priority: Priority
  status: "open" | "in_progress" | "resolved"
  assigned_to: string | null
  created_at: string
  customer: Customer
  visit_id: string | null
}

export type DatabaseHealth = {
  status: "up" | "down"
  version: string | null
  latency_ms: number | null
  error: string | null
}

export type Readiness = {
  status: "ready" | "degraded"
  databases: { postgresql: DatabaseHealth; mongodb: DatabaseHealth }
}

export type SystemStatus = {
  environment: string
  business_timezone: string
  llm_configured: boolean
  langsmith_configured: boolean
  mongo_documents: {
    call_transcripts: number
    extracted_customer_details: number
    agent_decision_logs: number
    rag_interaction_logs: number
  }
}
