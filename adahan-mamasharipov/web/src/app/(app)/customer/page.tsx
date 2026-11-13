"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { PageHeader } from "@/components/app/page-header";
import { RequestsTable } from "@/components/app/requests-table";
import { buttonVariants } from "@/components/ui/button";

export default function CustomerRequestsPage() {
  const newRequest = (
    <Link href="/customer/new" className={buttonVariants({ variant: "primary" })}>
      <Plus className="size-4" aria-hidden /> New request
    </Link>
  );
  return (
    <>
      <PageHeader
        title="My requests"
        description="Track the maintenance requests you have submitted."
        actions={newRequest}
      />
      <RequestsTable variant="customer" emptyAction={newRequest} />
    </>
  );
}
