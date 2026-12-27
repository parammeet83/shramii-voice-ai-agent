"use server"

import { postJson } from "@/lib/api"
import type { ActionResult, Call, CustomerReply, OperatorDecision } from "@/lib/types"

/** Errors are returned, not thrown: Next.js hides the message of a thrown error in production. */
async function attempt(work: () => Promise<Call>): Promise<ActionResult> {
  try {
    return { call: await work() }
  } catch (error) {
    return { error: error instanceof Error ? error.message : "Something went wrong" }
  }
}

export async function startCall(visitId: string): Promise<ActionResult> {
  return attempt(() => postJson("/api/v1/calls/simulate", { visit_id: visitId }))
}

export async function continueCall(callId: string): Promise<ActionResult> {
  return attempt(() => postJson(`/api/v1/calls/${encodeURIComponent(callId)}/continue`, {}))
}

export async function sendReply(callId: string, reply: CustomerReply): Promise<ActionResult> {
  return attempt(() => postJson(`/api/v1/calls/${encodeURIComponent(callId)}/respond`, reply))
}

/** Returns a problem to show, or null. */
export async function addNote(
  escalationId: string,
  operator: string,
  note: string
): Promise<string | null> {
  try {
    await postJson(`/api/v1/escalations/${encodeURIComponent(escalationId)}/notes`, {
      operator,
      note,
    })
    return null
  } catch (error) {
    return error instanceof Error ? error.message : "Something went wrong"
  }
}

export async function resolveEscalation(
  escalationId: string,
  decision: OperatorDecision
): Promise<ActionResult> {
  const path = `/api/v1/escalations/${encodeURIComponent(escalationId)}/resolve`
  return attempt(() => postJson(path, decision))
}
