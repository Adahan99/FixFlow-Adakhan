"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { DateTime } from "@/components/app/format-components";
import { useOrgQuery, useSession } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { DropdownContent, DropdownItem, DropdownLabel, DropdownMenu, DropdownTrigger } from "@/components/ui/dropdown";
import { api, describeError } from "@/lib/api";
import { requestHref } from "@/lib/nav";
import type { NotificationOut, Page } from "@/lib/types";
import { cn } from "@/lib/utils";

export function NotificationBell() {
  const { orgId, role } = useSession();
  const router = useRouter();
  const client = useQueryClient();
  const count = useOrgQuery(["notifications", "count"], () => api<{ count: number }>("/notifications/unread-count"));
  const list = useOrgQuery(["notifications", "list"], () =>
    api<Page<NotificationOut>>("/notifications", { query: { page_size: 8 } }),
  );
  const refresh = () => client.invalidateQueries({ queryKey: [orgId, "notifications"] });
  const read = useMutation({
    mutationFn: (id: string) => api(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: refresh,
    onError: (e) => toast.error(describeError(e)),
  });
  const readAll = useMutation({
    mutationFn: () => api("/notifications/read-all", { method: "POST" }),
    onSuccess: refresh,
    onError: (e) => toast.error(describeError(e)),
  });
  const unread = count.data?.count ?? 0;

  return (
    <DropdownMenu>
      <DropdownTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={`Notifications, ${unread} unread`} className="relative">
          <Bell className="size-5" aria-hidden />
          {unread > 0 && (
            <span className="num absolute -right-0.5 -top-0.5 grid min-w-4 place-items-center rounded-full bg-danger px-1 text-[10px] font-semibold leading-4 text-white">
              {unread > 99 ? "99+" : unread}
            </span>
          )}
        </Button>
      </DropdownTrigger>
      <DropdownContent className="w-[min(22rem,calc(100vw-24px))] p-0">
        <div className="flex items-center justify-between border-b border-border px-3 py-2">
          <DropdownLabel className="p-0">Notifications</DropdownLabel>
          <Button variant="link" size="sm" onClick={() => readAll.mutate()} disabled={unread === 0}>
            Mark all read
          </Button>
        </div>
        <div className="max-h-96 overflow-y-auto p-1">
          {list.isError && <p className="p-4 text-sm text-danger">Could not load notifications.</p>}
          {list.data?.items.length === 0 && <p className="p-4 text-sm text-muted">You are all caught up.</p>}
          {list.data?.items.map((n) => (
            <DropdownItem
              key={n.id}
              className="items-start"
              onSelect={() => {
                if (!n.read_at) read.mutate(n.id);
                if (n.service_request_id) router.push(requestHref(role, n.service_request_id));
              }}
            >
              <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", n.read_at ? "bg-transparent" : "bg-accent")} aria-hidden />
              <span className="min-w-0 flex-1">
                <span className={cn("block truncate text-sm", !n.read_at && "font-medium")}>{n.title}</span>
                <span className="block truncate text-xs text-muted">{n.body}</span>
                <span className="block text-xs text-muted">
                  <DateTime value={n.created_at} />
                </span>
              </span>
              {!n.read_at && <span className="sr-only">unread</span>}
            </DropdownItem>
          ))}
        </div>
      </DropdownContent>
    </DropdownMenu>
  );
}
