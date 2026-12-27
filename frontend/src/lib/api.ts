import "server-only"

import type {
  CustomerPage,
  Escalation,
  Overview,
  Readiness,
  Schedule,
  SystemStatus,
  WaitingEntry,
} from "@/lib/types"

// 127.0.0.1 rather than localhost, which can resolve to IPv6 on Windows.
const API_BASE_URL = process.env.API_BASE_URL ?? "http://127.0.0.1:8000"

async function request(path: string): Promise<Response> {
  return fetch(`${API_BASE_URL}${path}`, { signal: AbortSignal.timeout(10_000) })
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
export const getEscalations = () => getJson<Escalation[]>("/api/v1/escalations")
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
