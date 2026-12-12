"use client";

import Link from "next/link";
import { notFound, useParams } from "next/navigation";
import { Construction } from "lucide-react";
import { useT, type Key } from "@/lib/i18n";

// Sections that exist in the navigation but belong to later roadmap phases (docs/ROADMAP.md).
const PLANNED: Record<string, string> = {
  highlights: "Phase 2–4",
  teams: "Phase 3",
  analytics: "Phase 3",
  leaderboard: "Phase 6",
  community: "Phase 6",
  pro: "Phase 7",
};

export default function Planned() {
  const { section } = useParams<{ section: string }>();
  const t = useT();
  const phase = PLANNED[section];
  if (!phase) notFound();
  return (
    <div className="card-glow mx-auto mt-10 max-w-xl p-8 text-center">
      <Construction className="mx-auto mb-4 text-warning" size={32} aria-hidden="true" />
      <p className="text-xs font-semibold uppercase tracking-wider text-primary">{phase}</p>
      <h1 className="mt-1 text-2xl font-bold">{t(`plan.${section}.t` as Key)}</h1>
      <p className="mt-3 text-muted">{t(`plan.${section}.x` as Key)}</p>
      <Link href="/dashboard" className="btn-primary mt-6 inline-block rounded-xl px-5 py-2.5 text-sm font-semibold text-white">
        {t("plan.back")}
      </Link>
    </div>
  );
}
