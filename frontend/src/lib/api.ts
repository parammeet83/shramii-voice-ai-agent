import "server-only"

import type {
  AgentDecision,
  AgentStatus,
  Conversation,
  CustomerPage,
  Escalation,
  Overview,
  Readiness,
  Schedule,
  SystemStatus,
  Visit,
  WaitingEntry,
} from "@/lib/types"

// 127.0.0.1 rather than localhost, which can resolve to IPv6 on Windows.
const API_BASE_URL = process.env.API_BASE_URL ?? "http://127.0.0.1:8000"

async function request(path: string): Promise<Response> {
  return fetch(`${API_BASE_URL}${path}`, { signal: AbortSignal.timeout(10_000) })
}

/** Send a change. Throws an error with a message that can be shown to the user. */
export async function postJson<T>(path: string, body: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      // A language model may be asked twice for each reply.
      signal: AbortSignal.timeout(60_000),
    })
  } catch {
    throw new Error("The backend did not answer. Check that it is running, then try again.")
  }
  const result = await response.json().catch(() => null)
  if (!response.ok) {
    throw new Error(result?.error?.message ?? `The backend returned error ${response.status}`)
  }
  return result as T
}

async function getJson<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) {
    throw new Error(`GET ${path} returned ${response.status}`)
  }
  return response.json() as Promise<T>
}

export const getOverview = () => getJson<Overview>("/api/v1/overview")
export const getCustomers = () => getJson<CustomerPage>("/api/v1/customers?limit=100")
export const getSchedule = () => getJson<Schedule>("/api/v1/schedule")
export const getWaitingList = () => getJson<WaitingEntry[]>("/api/v1/waiting-list")

/**
 * Open and settled cases. Open cases are read first: a case that is settled in between is then in
 * both lists and is shown as settled. The other way round it would be missing from both.
 */
export async function getReviewCases(): Promise<{ open: Escalation[]; settled: Escalation[] }> {
  const open = await getJson<Escalation[]>("/api/v1/escalations")
  const settled = await getJson<Escalation[]>("/api/v1/escalations?resolved=true&limit=20")
  const done = new Set(settled.map((escalation) => escalation.id))
  return { open: open.filter((escalation) => !done.has(escalation.id)), settled }
}

export const getVisits = () => getJson<Visit[]>("/api/v1/visits")
export const getConversations = () => getJson<Conversation[]>("/api/v1/conversations")
export const getActiveCalls = () =>
  getJson<Conversation[]>("/api/v1/conversations?active=true&limit=200")
export const getAgentDecisions = () => getJson<AgentDecision[]>("/api/v1/agents/decisions")
export const getAgentStatus = () => getJson<AgentStatus>("/api/v1/agents/status")
export const getSystemStatus = () => getJson<SystemStatus>("/api/v1/system/status")

/** Database health, or null when the API itself cannot be reached. */
export async function getReadiness(): Promise<Readiness | null> {
  try {
    const response = await request("/health/ready")
    // 503 is a valid answer here: it says which database is down.
    return response.ok || response.status === 503
      ? ((await response.json()) as Readiness)
      : null
  } catch {
    return null
  }
}
