import { render } from "@testing-library/react";
import { SessionProvider } from "@/components/providers";
import type { MembershipOut, Role, SessionInfo } from "@/lib/types";

export function membership(orgId: string, role: Role, name = `Org ${orgId}`): MembershipOut {
  return { membership_id: `m-${orgId}`, organization_id: orgId, organization_name: name, timezone: "Asia/Bishkek", role };
}

export function sessionFor(orgId = "org-a", role: Role = "DISPATCHER", others: MembershipOut[] = []): SessionInfo {
  const current = membership(orgId, role);
  return { user: { id: "u-1", email: "u@example.com", full_name: "Test User" }, memberships: [current, ...others], current };
}

export function renderWithSession(ui: React.ReactElement, session: SessionInfo = sessionFor()) {
  return render(<SessionProvider initial={session}>{ui}</SessionProvider>);
}

export function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}
