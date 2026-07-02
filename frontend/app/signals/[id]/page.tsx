import { notFound } from "next/navigation";
import Link from "next/link";
import { SignalCard } from "@/components/SignalCard";
import { getCropsByCode, getSignalDetail } from "@/lib/queries";

export default async function SignalDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;

  const [detail, cropsByCode] = await Promise.all([getSignalDetail(id), getCropsByCode()]);
  if (!detail) notFound();

  const cropCodeById = new Map<string, string>();
  for (const crop of cropsByCode.values()) {
    cropCodeById.set(crop.id, crop.name);
  }

  return (
    <div className="flex flex-col gap-4">
      <Link href="/" className="text-sm text-blue-600 hover:underline">
        ← Back to overview
      </Link>
      <SignalCard detail={detail} cropCodeById={cropCodeById} />
    </div>
  );
}
