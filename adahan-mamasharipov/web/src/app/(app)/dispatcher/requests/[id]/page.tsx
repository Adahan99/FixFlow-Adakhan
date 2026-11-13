import { RequestDetailView } from "@/components/request/request-detail";

export const metadata = { title: "Request" };

export default async function RequestPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <RequestDetailView requestId={id} />;
}
