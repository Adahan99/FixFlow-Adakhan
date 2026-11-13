"use client";

import { QueryClient, QueryClientProvider, useQuery, type QueryKey } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { toast, Toaster } from "sonner";
import { ApiError, setActiveOrg, setSessionExpiredHandler } from "@/lib/api";
import type { MembershipOut, Role, SessionInfo } from "@/lib/types";

function makeQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        refetchOnWindowFocus: true,
        retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
      },
    },
  });
}

interface SessionCtx {
  session: SessionInfo;
  orgId: string;
  role: Role;
  timezone: string;
  switchOrg: (organizationId: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const SessionContext = createContext<SessionCtx | null>(null);

export function homeFor(role: Role): string {
  return role === "CUSTOMER" ? "/customer" : "/dispatcher";
}

export function SessionProvider({ initial, children }: { initial: SessionInfo; children: React.ReactNode }) {
  const [client] = useState(makeQueryClient);
  const [session, setSession] = useState(initial);
  const router = useRouter();
  const pathname = usePathname();
  const pathRef = useRef(pathname);
  useEffect(() => {
    pathRef.current = pathname;
  }, [pathname]);
  // Set synchronously so the very first child queries already carry the organization.
  setActiveOrg(session.current.organization_id);

  useEffect(() => {
    let fired = false;
    setSessionExpiredHandler(() => {
      if (fired) return;
      fired = true;
      toast.error("Session expired. Please sign in again.");
      router.replace(`/login?expired=1&next=${encodeURIComponent(pathRef.current)}`);
    });
    return () => setSessionExpiredHandler(null);
  }, [router]);

  const switchOrg = useCallback(
    async (organizationId: string) => {
      const res = await fetch("/api/session/org", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ organization_id: organizationId }),
      });
      if (!res.ok) throw new Error("Cannot switch organization");
      const next = (await res.json()) as SessionInfo;
      setActiveOrg(next.current.organization_id);
      client.clear(); // WEB-07: nothing from the previous organization may stay in the cache
      setSession(next);
      router.push(homeFor(next.current.role));
      router.refresh();
    },
    [client, router],
  );

  const signOut = useCallback(async () => {
    await fetch("/api/session", { method: "DELETE" });
    client.clear();
    setActiveOrg(null);
    router.replace("/login");
    router.refresh();
  }, [client, router]);

  const value = useMemo<SessionCtx>(
    () => ({
      session,
      orgId: session.current.organization_id,
      role: session.current.role,
      timezone: session.current.timezone,
      switchOrg,
      signOut,
    }),
    [session, switchOrg, signOut],
  );

  return (
    <QueryClientProvider client={client}>
      <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
      <Toaster position="bottom-right" richColors closeButton />
    </QueryClientProvider>
  );
}

export function useSession(): SessionCtx {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside SessionProvider");
  return ctx;
}

export type { MembershipOut };

/** Query bound to the active organization: the org id is the first element of every key (WEB-07). */
export function useOrgQuery<T>(
  key: QueryKey,
  fn: (signal: AbortSignal) => Promise<T>,
  options: { enabled?: boolean; refetchInterval?: number } = {},
) {
  const { orgId } = useSession();
  return useQuery({
    queryKey: [orgId, ...key],
    queryFn: ({ signal }) => fn(signal),
    placeholderData: (previous) => previous,
    ...options,
  });
}
