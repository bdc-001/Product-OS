/** Calls to our own sign-in API (/api/auth/*, AUTH_MODE=native). Errors carry the API's message. */
import { refreshSession } from "@/lib/http";
import { CSRF_HEADERS } from "@/lib/session";

export type AuthUser = { id: number; email: string; name: string; email_verified: boolean };
export type AuthConfig = { password: boolean; sso: boolean; providers: ("google" | "microsoft")[] };
export type Invitation = {
  email: string; workspace_name: string; workspace_slug: string; role: string; role_label?: string; inviter_name: string;
  account_exists: boolean; sso_only: boolean;
};

/** AC-4622: what the create-workspace steps need. `refusal` is why this person may not create one ("" = may). */
export type SignupQuestion = { id: string; label: string; multiple: boolean; required: boolean; options: { id: string; label: string }[] };
export type WorkspaceSetup = {
  email: string; user_name: string; refusal: string; suggested_name: string; suggested_address: string;
  domain_in_use: boolean; questions: SignupQuestion[];
};
export type AddressCheck = { address: string; available: boolean; message: string; suggestion?: string };

/** `session: true` for calls that need the signed-in session: an expired access cookie is renewed once. */
async function call<T>(path: string, init: { method?: string; body?: unknown; session?: boolean } = {}): Promise<T> {
  const send = () => fetch(`/api/auth/${path}`, {
    method: init.method || "POST",
    headers: { ...CSRF_HEADERS, ...(init.body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
    credentials: "same-origin",
    cache: "no-store",
  });
  let response = await send();
  if (response.status === 401 && init.session && (await refreshSession())) response = await send();
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : "Something went wrong. Please try again.";
    throw Object.assign(new Error(detail), { status: response.status });
  }
  return data as T;
}

export const authApi = {
  config: () => call<AuthConfig>("config", { method: "GET" }),
  login: (email: string, password: string) => call<{ user: AuthUser }>("login", { body: { email, password } }),
  logout: () => call<{ ok: boolean }>("logout"),
  logoutAll: () => call<{ ok: boolean; sessions_ended: number }>("logout-all", { session: true }),
  refresh: () => call<{ user: AuthUser }>("refresh"),
  signup: (email: string) => call<{ message: string }>("signup", { body: { email } }),
  /** The email a sign-up link was sent to (the account step shows it as confirmed). */
  signupLink: (token: string) => call<{ email: string }>(`signup/${encodeURIComponent(token)}`, { method: "GET" }),
  /** Step 2: name and password; signs in without a workspace. `next` is /create-workspace. */
  completeSignup: (body: { token: string; name: string; password: string }) => call<{ next: string }>("signup/complete", { body }),
  workspaceSetup: () => call<WorkspaceSetup>("workspace-setup", { method: "GET", session: true }),
  workspaceAddress: (address: string) =>
    call<AddressCheck>(`workspace-address?address=${encodeURIComponent(address)}`, { method: "GET", session: true }),
  /** Steps 3 and 4: the workspace and the "About you" answers (question id -> option id, or ids for multiple). */
  // The browser's time zone and language set the new workspace's defaults (time zone, market country).
  createWorkspace: (workspace_name: string, workspace_address: string, about: Record<string, string | string[]>) =>
    call<{ slug: string }>("workspaces", { body: { workspace_name, workspace_address, about, ...browserDefaults() }, session: true }),
  verifyEmail: (token: string) => call<{ message: string }>("verify-email", { body: { token } }),
  forgotPassword: (email: string) => call<{ message: string }>("forgot-password", { body: { email } }),
  resetPassword: (token: string, password: string) => call<{ message: string }>("reset-password", { body: { token, password } }),
  invitation: (token: string) => call<Invitation>(`invitations/${encodeURIComponent(token)}`, { method: "GET" }),
  acceptInvitation: (token: string, password: string, name = "") =>
    call<{ slug: string }>("invitations/accept", { body: { token, password, name } }),
  ssoStart: (provider: string, intent: "login" | "signup" | "invite", inviteToken = "") =>
    call<{ auth_url: string }>(`sso/${provider}/start`, { body: { intent, invite_token: inviteToken } }),
  ssoExchange: (provider: string, token: string, state: string) =>
    call<{ next: string }>(`sso/${provider}/exchange`, { body: { token, state } }),
};

/** "Acme Corp" -> "acme-corp": a suggested workspace address. */
export function addressFrom(name: string): string {
  return name.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
}


/** Ends this device's session (the API clears the cookies), then opens the sign-in page. */
export async function signOut() {
  await authApi.logout().catch(() => undefined);
  window.location.assign("/sign-in");
}

/** The browser's time zone and language tag ("Europe/Berlin", "de-DE"); empty when unknown. */
export function browserDefaults(): { timezone: string; locale: string } {
  if (typeof window === "undefined") return { timezone: "", locale: "" };
  let timezone = "";
  try {
    timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  } catch {
    timezone = "";
  }
  return { timezone, locale: navigator.language || "" };
}
