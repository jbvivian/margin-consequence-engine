import { notFound } from "next/navigation";
import Link from "next/link";
import { WeeklyBrief } from "@/components/WeeklyBrief";
import { getBriefDetail } from "@/lib/queries";

export default async function BriefDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  const detail = await getBriefDetail(id);
  if (!detail) notFound();

  return (
    <div className="flex flex-col gap-4">
      <Link href="/" className="text-sm text-blue-600 hover:underline">
        ← Back to overview
      </Link>
      <WeeklyBrief brief={detail.brief} auditTrail={detail.auditTrail} />
    </div>
  );
}
