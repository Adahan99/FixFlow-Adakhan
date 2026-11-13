import { PageHeader } from "@/components/app/page-header";
import { NewRequestForm } from "./new-request-form";

export const metadata = { title: "New request" };

export default function NewRequestPage() {
  return (
    <>
      <PageHeader title="New request" description="Describe the problem; we will triage it and schedule a technician." />
      <NewRequestForm />
    </>
  );
}
