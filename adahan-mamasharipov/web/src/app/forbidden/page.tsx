import { ShieldX } from "lucide-react";
import Link from "next/link";
import { cookies } from "next/headers";
import { buttonVariants } from "@/components/ui/button";
import { homeForRole } from "@/lib/next-path";
import type { Role } from "@/lib/types";

export const metadata = { title: "No access" };

export default async function ForbiddenPage() {
  const role = (await cookies()).get("ff_role")?.value as Role | undefined;
  return (
    <main className="grid min-h-screen place-items-center px-4">
      <div className="max-w-sm text-center">
        <ShieldX className="mx-auto size-10 text-muted" aria-hidden />
        <h1 className="mt-3 text-2xl font-semibold">403 · No access</h1>
        <p className="mt-2 text-sm text-muted">
          Your role does not include this page. If you need access, ask an organization administrator.
        </p>
        <Link href={role ? homeForRole(role) : "/login"} className={`${buttonVariants({ variant: "primary" })} mt-5`}>
          Go to your workspace
        </Link>
      </div>
    </main>
  );
}
