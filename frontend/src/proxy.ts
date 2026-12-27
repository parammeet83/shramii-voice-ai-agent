import { NextResponse, type NextRequest } from "next/server"

const ALLOWED_HOSTS = (process.env.ALLOWED_HOSTS ?? "127.0.0.1,localhost")
  .split(",")
  .map((host) => host.trim())

/**
 * Refuse other host names. Otherwise a hostile website could point its own name at this computer
 * and use the dashboard, which has no sign-in, from the visitor's browser.
 */
export function proxy(request: NextRequest) {
  const host = request.headers.get("host")?.replace(/:\d+$/, "") ?? ""
  if (!ALLOWED_HOSTS.includes(host)) {
    return new NextResponse("This host name is not allowed", { status: 400 })
  }
  return NextResponse.next()
}
