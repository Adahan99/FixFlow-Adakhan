import type { Role } from "@/lib/types";

const HOME: Record<Role, string> = {
  CUSTOMER: "/customer",
  DISPATCHER: "/dispatcher",
  ORG_ADMIN: "/dispatcher",
  TECHNICIAN: "/forbidden",
};

const AREA_ROLES: Record<string, Role[]> = {
  customer: ["CUSTOMER"],
  dispatcher: ["DISPATCHER", "ORG_ADMIN"],
  admin: ["ORG_ADMIN"],
};

/**
 * Where to go after sign-in: the requested page if it is a same-site path the role may open,
 * otherwise the role's home. Rejects absolute and protocol-relative URLs (open-redirect guard).
 */
export function safeNextPath(next: string, role: Role): string {
  if (!next.startsWith("/") || next.startsWith("//") || next.includes("\\")) return HOME[role];
  const area = next.split("/")[1]?.split("?")[0] ?? "";
  const roles = AREA_ROLES[area];
  if (!roles || !roles.includes(role)) return HOME[role];
  return next;
}

export function homeForRole(role: Role): string {
  return HOME[role];
}
