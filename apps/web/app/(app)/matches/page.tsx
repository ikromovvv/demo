"use client";

import { useAccount } from "@/components/AppShell";
import { MatchesClient } from "@/components/MatchesClient";
import { useT } from "@/lib/i18n";

export default function Matches() {
  const t = useT();
  const { sessionEpoch } = useAccount();
  return (
    <>
      <h1 className="mb-6 text-2xl font-bold">{t("ml.title")}</h1>
      <MatchesClient key={sessionEpoch} />
    </>
  );
}
