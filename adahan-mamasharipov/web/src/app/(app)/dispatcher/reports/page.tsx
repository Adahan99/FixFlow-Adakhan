"use client";

import { PageHeader } from "@/components/app/page-header";
import { Dashboard } from "@/components/dashboard/dashboard";

export default function ReportsPage() {
  return (
    <>
      <PageHeader title="Reports" description="Workload, SLA and cost figures for the selected period." />
      <Dashboard />
    </>
  );
}
