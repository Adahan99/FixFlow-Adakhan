"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useSession } from "@/components/providers";

/**
 * Server-sent events (API-06, WEB-08): every `change` event invalidates the active organization's
 * queries (debounced); after a dropped connection comes back, everything is refetched so no
 * event missed during the gap leaves stale data on screen.
 */
export function useLiveUpdates(): "live" | "reconnecting" {
  const { orgId } = useSession();
  const client = useQueryClient();
  const [state, setState] = useState<"live" | "reconnecting">("live");

  useEffect(() => {
    if (typeof EventSource === "undefined") return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let wasDown = false;
    const source = new EventSource("/api/bff/stream");

    const refresh = () => {
      clearTimeout(timer);
      timer = setTimeout(() => void client.invalidateQueries({ queryKey: [orgId] }), 250);
    };
    source.addEventListener("change", refresh);
    source.onopen = () => {
      setState("live");
      if (wasDown) {
        wasDown = false;
        void client.invalidateQueries({ queryKey: [orgId] }); // full refetch after reconnect
      }
    };
    source.onerror = () => {
      wasDown = true;
      setState("reconnecting"); // EventSource retries by itself
    };
    return () => {
      clearTimeout(timer);
      source.close();
    };
  }, [client, orgId]);

  return state;
}
