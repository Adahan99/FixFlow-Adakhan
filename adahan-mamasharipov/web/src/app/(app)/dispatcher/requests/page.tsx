"use client";

import { PageHeader } from "@/components/app/page-header";
import { RequestsTable } from "@/components/app/requests-table";

export default function DispatcherRequestsPage() {
  return (
    <>
      <PageHeader title="Requests" description="Search, filter and triage all requests of the organization." />
      <RequestsTable variant="staff" />
    </>
  );
}
