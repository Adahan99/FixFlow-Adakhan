"use client";

import { PageHeader } from "@/components/app/page-header";
import { RequestsTable } from "@/components/app/requests-table";

export default function OverduePage() {
  return (
    <>
      <PageHeader
        title="Overdue queue"
        description="Running requests past their SLA deadline, most overdue first. Paused clocks are excluded."
      />
      <RequestsTable variant="staff" overdue />
    </>
  );
}
