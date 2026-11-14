"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { useSession } from "@/components/providers";
import { connectLive, staleKeys } from "@/lib/live";

/**
 * Live updates (API-06, WEB-08). One stream per mounted shell, scoped to the active organization:
 * switching organization or leaving the shell (logout) aborts it and the cleanup closes the HTTP
 * stream. A `change` event invalidates only the queries it affects (debounced); after a dropped
 * connection returns, everything is refetched because events may have been missed.
 */
export function useLiveUpdates(): "live" | "reconnecting" {
  const { orgId } = useSession();
  const client = useQueryClient();
  const router = useRouter();
  const [state, setState] = useState<"live" | "reconnecting">("live");

  useEffect(() => {
    const pending = new Map<string, string[]>();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const flush = () => {
      timer = undefined;
      for (const key of pending.values()) void client.invalidateQueries({ queryKey: key });
      pending.clear();
    };
    const mark = (keys: string[][] | null) => {
      for (const key of keys ?? [[]]) {
        const full = [orgId, ...key];
        pending.set(full.join("/"), full);
      }
      timer ??= setTimeout(flush, 250);
    };

    const close = connectLive(orgId, {
      onChange: (event) => mark(staleKeys(event)),
      onReady: (afterDrop) => {
        setState("live");
        if (afterDrop) mark(null); // full refetch after a reconnect
      },
      onDown: () => setState("reconnecting"),
      onUnauthorized: () => {
        toast.error("Session expired. Please sign in again.");
        router.replace("/login?expired=1");
      },
    });
    return () => {
      close();
      clearTimeout(timer);
    };
  }, [client, orgId, router]);

  return state;
}
