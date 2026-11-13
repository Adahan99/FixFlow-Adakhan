import {
  AlertTriangle,
  BarChart3,
  Boxes,
  CalendarDays,
  ClipboardList,
  FilePlus2,
  History,
  LayoutDashboard,
  Building2,
  Repeat,
  Settings,
  Shapes,
  UserCog,
  Users,
  type LucideIcon,
} from "lucide-react";
import type { Role } from "@/lib/types";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
}
export interface NavGroup {
  title: string;
  items: NavItem[];
}

const CUSTOMER: NavGroup[] = [
  {
    title: "Requests",
    items: [
      { href: "/customer", label: "My requests", icon: ClipboardList },
      { href: "/customer/new", label: "New request", icon: FilePlus2 },
    ],
  },
];

const OPERATIONS: NavGroup = {
  title: "Operations",
  items: [
    { href: "/dispatcher", label: "Overview", icon: LayoutDashboard },
    { href: "/dispatcher/requests", label: "Requests", icon: ClipboardList },
    { href: "/dispatcher/overdue", label: "Overdue", icon: AlertTriangle },
    { href: "/dispatcher/schedule", label: "Schedule", icon: CalendarDays },
    { href: "/dispatcher/properties", label: "Properties & assets", icon: Building2 },
    { href: "/dispatcher/reports", label: "Reports", icon: BarChart3 },
  ],
};

const ADMIN: NavGroup = {
  title: "Administration",
  items: [
    { href: "/admin/settings", label: "Organization", icon: Settings },
    { href: "/admin/staff", label: "Staff & roles", icon: Users },
    { href: "/admin/catalog", label: "Categories & skills", icon: Shapes },
    { href: "/admin/technicians", label: "Technicians", icon: UserCog },
    { href: "/admin/inventory", label: "Inventory", icon: Boxes },
    { href: "/admin/maintenance", label: "Maintenance plans", icon: Repeat },
    { href: "/admin/audit", label: "Audit log", icon: History },
  ],
};

export function navFor(role: Role): NavGroup[] {
  if (role === "CUSTOMER") return CUSTOMER;
  if (role === "DISPATCHER") return [OPERATIONS];
  if (role === "ORG_ADMIN") return [OPERATIONS, ADMIN];
  return [];
}

/** Request detail URL for the viewer's role. */
export function requestHref(role: Role, id: string): string {
  return role === "CUSTOMER" ? `/customer/requests/${id}` : `/dispatcher/requests/${id}`;
}
