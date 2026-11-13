import { SessionProvider } from "@/components/providers";
import { AppShell } from "@/components/app/shell";
import { requireSession } from "@/lib/server/guard";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const session = await requireSession();
  return (
    <SessionProvider initial={session}>
      <AppShell>{children}</AppShell>
    </SessionProvider>
  );
}
