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
  urgent_escalations: number
  /** Phone numbers on the do-not-call registry */
  do_not_call: number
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
  /** The number is on the do-not-call registry */
  do_not_phone: boolean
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
  recommended_action: string | null
  human_call_at: string | null
  customer_update: string | null
  stage: ReviewStage
  /** The customer is on the do-not-call registry */
  do_not_phone: boolean
  /** The danger the customer was warned about */
  danger: "gas" | "electrical" | null
  customer_request: string | null
  requested_day: string | null
  requested_slots: SlotCode[] | null
  requested_location: string | null
  decisions: ExecutiveDecision[]
  notes: { id: string; author: string; note: string; created_at: string }[]
  priority: Priority
  status: "open" | "in_progress" | "resolved"
  assigned_to: string | null
  created_at: string
  customer: Customer
  visit_id: string | null
  visit: Visit | null
  conversation_history: Turn[] | null
}

export type ReviewStage =
  | "executive_review"
  | "pending_customer_acceptance"
  | "executive_will_call"
  | "completed"

export type ReviewAction =
  | "accept"
  | "reject"
  | "clarify"
  | "move"
  | "keep"
  | "cancel"
  | "human_call"

export type CallbackStatus =
  | "pending"
  | "accepted"
  | "rejected"
  | "answered"
  | "no_answer"
  | "opted_out"
  | "slot_taken"
  | "not_needed"

export type ExecutiveDecision = {
  id: string
  action: ReviewAction
  decided_by: string
  notes: string
  proposed_starts_at: string | null
  proposed_ends_at: string | null
  proposed_address: string | null
  message: string | null
  callback_status: CallbackStatus
  callback_attempts: number
  customer_answer: string | null
  created_at: string
}

export type Turn = { speaker: "agent" | "customer" | "system"; text: string; at: string }

export type ExtractedDetails = {
  appliance_type: Appliance | null
  problem_description: string | null
  address_landmark: string | null
  preferred_time_slot: SlotCode | null
  urgency_level: Priority
  language: "en" | "hi" | "hinglish"
  confidence: number
  missing_fields: string[]
  requires_human: boolean
}

export type DecisionType =
  | "CONFIRM_VISIT"
  | "CANCEL_VISIT"
  | "RESCHEDULE_VISIT"
  | "ASSIGN_WAITLIST_CUSTOMER"
  | "HUMAN_HANDOFF"
  | "NO_ANSWER_RETRY"
  | "INVALID_INPUT_RETRY"
  | "DO_NOT_CALL"

export type CallStatus =
  | "in_progress"
  | "no_answer"
  | "not_called"
  | "waiting_for_human"
  | "calling_back"
  | "completed"

export type Call = {
  call_id: string
  visit_id: string
  customer_name: string
  call_status: CallStatus
  /** callback: press 1 or 2 about a proposal. callback_reply: answer the executive's question */
  expects: "key" | "reply" | "callback" | "callback_reply" | null
  conversation_language: "en" | "hi"
  conversation_history: Turn[]
  extracted_details: ExtractedDetails | null
  decisions: { decision: DecisionType; reason: string; method: string }[]
  human_handoff_required: boolean
  handoff_reason: string | null
  errors: { step: string; message: string; at: string }[]
}

export type CustomerReply =
  | { type: "key" | "text"; value: string }
  | { type: "no_answer" | "hang_up" }

export type OperatorDecision = {
  action: ReviewAction
  /** The customer already agreed, so the agent does not call back */
  agreed: boolean
  slot?: SlotCode
  day?: string
  call_at?: string
  address?: string
  message?: string
  operator: string
  notes: string
}

export type ActionResult = { call: Call } | { error: string }

export type Conversation = {
  call_id: string
  visit_reference: string | null
  customer_name: string | null
  status: CallStatus
  turns: Turn[]
  extracted_details: ExtractedDetails | null
  extraction_method: string | null
  created_at: string
}

export type AgentDecision = {
  id: string
  customer_name: string | null
  agent: "calling" | "detail" | "decision"
  decision: string
  reason: string
  method: string | null
  sent_to_human: boolean
  created_at: string
}

export type AgentStatus = {
  mode: "language_model" | "deterministic_fallback"
  provider: string | null
  model: string | null
  /** Why no model is used, or why it cannot be asked now */
  note: string | null
  requests_used: number
  requests_allowed: number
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
