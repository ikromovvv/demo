import { MatchDetail } from "@/components/MatchDetail";

export default async function MatchPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <MatchDetail key={id} id={id} />;
}
