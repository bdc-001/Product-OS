import { NextResponse, type NextRequest } from "next/server";
import { enterUrl, routeLocal, routeNative, type RouteDecision } from "@/lib/workspace-routing";
import { ACCESS_COOKIE, INTERNAL_SLUG, WORKSPACE_HINT_COOKIE, nativeAuth } from "@/lib/session";

/** Set by the API with the session (no secret): the refresh cookie itself is sent only to /api/auth. */
const SESSION_MARKER_COOKIE = "pos_session";

/** Turns a routing decision (lib/workspace-routing.ts) into a response. */
function respond(request: NextRequest, decision: RouteDecision) {
  if (decision.kind === "next") return NextResponse.next();
  const to = decision.kind === "redirect" ? decision.to : enterUrl(decision);
  return NextResponse.redirect(new URL(to, request.url));
}

// Routing only: the cookies here are hints. The API checks the session on every request (and the page
// renews an expired access cookie with the refresh cookie on its first 401).
export default function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  if (!nativeAuth) return respond(request, routeLocal({ pathname, search }));
  const signedIn = Boolean(request.cookies.get(ACCESS_COOKIE)?.value || request.cookies.get(SESSION_MARKER_COOKIE)?.value);
  const active = (request.cookies.get(WORKSPACE_HINT_COOKIE)?.value || "").toLowerCase();
  return respond(request, routeNative({ pathname, search, signedIn, active, internalSlug: INTERNAL_SLUG }));
}

export const config = {
  matcher: ["/((?!_next|api/|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest|mp4|mp3|wav)).*)"],
};
