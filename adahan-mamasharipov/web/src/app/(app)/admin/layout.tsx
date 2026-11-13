import { requireSession } from "@/lib/server/guard";

// Authoritative role check for this area (the role comes from the API, not a cookie).
export default async function AreaLayout({ children }: { children: React.ReactNode }) {
  await requireSession(["ORG_ADMIN"]);
  return children;
}
