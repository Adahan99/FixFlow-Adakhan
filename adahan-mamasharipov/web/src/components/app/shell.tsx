"use client";

import { Building2, Check, ChevronsLeft, ChevronsRight, LogOut, Menu, Moon, Sun, Wrench } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";
import { NotificationBell } from "@/components/app/notification-bell";
import { useSession } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTrigger } from "@/components/ui/dialog";
import {
  DropdownContent,
  DropdownItem,
  DropdownLabel,
  DropdownMenu,
  DropdownSeparator,
  DropdownTrigger,
} from "@/components/ui/dropdown";
import { useLiveUpdates } from "@/hooks/use-live-updates";
import { navFor, type NavGroup } from "@/lib/nav";
import { cn } from "@/lib/utils";

const ROLE_LABEL = { CUSTOMER: "Customer", DISPATCHER: "Dispatcher", ORG_ADMIN: "Administrator", TECHNICIAN: "Technician" };

function isActive(pathname: string, href: string, groups: NavGroup[]): boolean {
  if (pathname === href) return true;
  // The longest matching nav item wins, so "/dispatcher" is not active on "/dispatcher/requests".
  const longer = groups.flatMap((g) => g.items).some((i) => i.href.length > href.length && pathname.startsWith(i.href));
  return pathname.startsWith(`${href}/`) && !longer;
}

function NavList({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  const { role } = useSession();
  const pathname = usePathname();
  const groups = navFor(role);
  return (
    <nav aria-label="Main" className="flex-1 space-y-5 overflow-y-auto px-2 py-3">
      {groups.map((group) => (
        <div key={group.title}>
          {!collapsed && (
            <p className="px-2.5 pb-1.5 text-xs font-medium uppercase tracking-wide text-muted">{group.title}</p>
          )}
          <ul className="space-y-0.5">
            {group.items.map((item) => {
              const active = isActive(pathname, item.href, groups);
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={onNavigate}
                    title={collapsed ? item.label : undefined}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "flex h-9 items-center gap-2.5 rounded-[6px] px-2.5 text-sm",
                      active
                        ? "bg-accent-soft font-medium text-accent"
                        : "text-foreground hover:bg-surface-muted",
                      collapsed && "justify-center px-0",
                    )}
                  >
                    <item.icon className="size-4 shrink-0" aria-hidden />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                    {collapsed && <span className="sr-only">{item.label}</span>}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function Brand({ collapsed }: { collapsed: boolean }) {
  return (
    <div className={cn("flex h-14 items-center gap-2 border-b border-border px-4", collapsed && "justify-center px-0")}>
      <span className="grid size-7 place-items-center rounded-[6px] bg-accent text-accent-foreground">
        <Wrench className="size-4" aria-hidden />
      </span>
      {!collapsed && <span className="text-base font-semibold tracking-tight">FixFlow</span>}
    </div>
  );
}

function OrgSwitcher() {
  const { session, switchOrg } = useSession();
  const [busy, setBusy] = useState(false);
  const { current, memberships } = session;
  return (
    <DropdownMenu>
      <DropdownTrigger asChild>
        <Button variant="secondary" size="sm" className="max-w-56 min-w-0" aria-label={`Organization: ${current.organization_name}`}>
          <Building2 className="size-4 shrink-0" aria-hidden />
          <span className="truncate">{current.organization_name}</span>
        </Button>
      </DropdownTrigger>
      <DropdownContent align="start">
        <DropdownLabel>Organizations</DropdownLabel>
        {memberships.map((m) => (
          <DropdownItem
            key={m.organization_id}
            disabled={busy}
            onSelect={async () => {
              if (m.organization_id === current.organization_id) return;
              setBusy(true);
              try {
                await switchOrg(m.organization_id);
                toast.success(`Switched to ${m.organization_name}`);
              } catch {
                toast.error("Could not switch organization");
              } finally {
                setBusy(false);
              }
            }}
          >
            <span className="min-w-0 flex-1">
              <span className="block truncate">{m.organization_name}</span>
              <span className="block text-xs text-muted">{ROLE_LABEL[m.role]}</span>
            </span>
            {m.organization_id === current.organization_id && <Check className="size-4 text-accent" aria-hidden />}
          </DropdownItem>
        ))}
      </DropdownContent>
    </DropdownMenu>
  );
}

function ThemeToggle() {
  // Mounted only when the menu opens (client-side), so reading the DOM here cannot mismatch SSR.
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === "dark");
  return (
    <DropdownItem
      onSelect={() => {
        const next = !dark;
        setDark(next);
        document.documentElement.dataset.theme = next ? "dark" : "light";
        try {
          localStorage.setItem("ff_theme", next ? "dark" : "light");
        } catch {
          // Storage can be unavailable (private mode); the theme still applies for this visit.
        }
      }}
    >
      {dark ? <Sun className="size-4" aria-hidden /> : <Moon className="size-4" aria-hidden />}
      {dark ? "Light theme" : "Dark theme"}
    </DropdownItem>
  );
}

function UserMenu() {
  const { session, signOut } = useSession();
  const initials = session.user.full_name
    .split(" ")
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
  return (
    <DropdownMenu>
      <DropdownTrigger asChild>
        <button
          type="button"
          aria-label={`Account menu for ${session.user.full_name}`}
          className="grid size-9 place-items-center rounded-full bg-accent-soft text-xs font-semibold text-accent"
        >
          {initials}
        </button>
      </DropdownTrigger>
      <DropdownContent>
        <DropdownLabel>
          <span className="block text-sm text-foreground">{session.user.full_name}</span>
          <span className="block font-normal">{session.user.email}</span>
        </DropdownLabel>
        <DropdownSeparator />
        <ThemeToggle />
        <DropdownItem onSelect={() => void signOut()}>
          <LogOut className="size-4" aria-hidden /> Sign out
        </DropdownItem>
      </DropdownContent>
    </DropdownMenu>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const live = useLiveUpdates();

  return (
    <div className="flex min-h-screen">
      <aside
        className={cn(
          "sticky top-0 hidden h-screen shrink-0 flex-col border-r border-border bg-surface transition-[width] md:flex",
          collapsed ? "w-14" : "w-60",
        )}
      >
        <Brand collapsed={collapsed} />
        <NavList collapsed={collapsed} />
        <div className="border-t border-border p-2">
          <Button
            variant="ghost"
            size="sm"
            className={cn("w-full", collapsed ? "px-0" : "justify-start")}
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronsRight className="size-4" aria-hidden /> : <ChevronsLeft className="size-4" aria-hidden />}
            {!collapsed && "Collapse"}
          </Button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-border bg-surface px-3 sm:px-6">
          <Dialog open={mobileOpen} onOpenChange={setMobileOpen}>
            <DialogTrigger asChild>
              <Button variant="ghost" size="icon" className="md:hidden" aria-label="Open navigation">
                <Menu className="size-5" aria-hidden />
              </Button>
            </DialogTrigger>
            <DialogContent title="Navigation" side="left" className="[&>div:last-child]:p-0">
              <NavList collapsed={false} onNavigate={() => setMobileOpen(false)} />
            </DialogContent>
          </Dialog>
          <OrgSwitcher />
          <div className="ml-auto flex items-center gap-2">
            {live === "reconnecting" && (
              <span role="status" className="hidden text-xs text-warning sm:inline">
                Reconnecting…
              </span>
            )}
            <NotificationBell />
            <UserMenu />
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1400px] min-w-0 flex-1 px-4 py-6 sm:px-6">{children}</main>
      </div>
    </div>
  );
}
