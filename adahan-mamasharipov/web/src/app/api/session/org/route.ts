import { NextResponse, type NextRequest } from "next/server";
import { rejectCrossOrigin } from "@/lib/server/csrf";
import { getServerSession, setOrgCookies } from "@/lib/server/session";

/** Switch the active organization; only memberships of the signed-in user are accepted. */
export async function POST(req: NextRequest) {
  const rejected = rejectCrossOrigin(req);
  if (rejected) return rejected;
  const { organization_id } = (await req.json()) as { organization_id?: string };
  const result = await getServerSession();
  if (result.status !== "ok") {
    return NextResponse.json({ error: { code: "UNAUTHENTICATED", message: "Session expired" } }, { status: 401 });
  }
  const target = result.session.memberships.find((m) => m.organization_id === organization_id);
  if (!target) {
    return NextResponse.json(
      { error: { code: "NOT_A_MEMBER", message: "Not a member of that organization" } },
      { status: 403 },
    );
  }
  const out = NextResponse.json({ ...result.session, current: target });
  setOrgCookies(out, target);
  return out;
}
