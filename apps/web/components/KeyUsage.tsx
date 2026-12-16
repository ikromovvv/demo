"use client";

import { useEffect, useState } from "react";
import { getKeyUsage, type KeyUsage as Usage } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

/** Last 30 days of one API key: totals, a bar per day and the busiest routes. */
export function KeyUsage({ id }: { id: number }) {
  const { t } = useI18n();
  const [u, setU] = useState<Usage | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { getKeyUsage(id).then(setU).catch((e: Error) => setErr(e.message)); }, [id]);
  if (err) return <p role="alert" className="text-xs text-error">{err}</p>;
  if (!u) return <p className="text-xs text-muted">…</p>;
  if (!u.total) return <p className="text-xs text-muted">{t("ak.noCalls")}</p>;
  const max = Math.max(...u.per_day.map((d) => d.calls), 1);
  return (
    <div className="space-y-2 rounded-xl bg-surface p-3">
      <p className="text-xs">{t("ak.totals", { n: u.total, e: u.errors, l: u.rate_limited })}</p>
      <div role="img" aria-label={t("ak.chart")} className="flex h-12 items-end gap-px">
        {u.per_day.map((d) => (
          <div key={d.day} title={`${d.day}: ${d.calls} / ${d.errors}`} className={`flex-1 rounded-sm ${d.errors ? "bg-warning" : "bg-primary"}`}
            style={{ height: d.calls ? `${Math.max(8, (d.calls / max) * 100)}%` : "1px" }} />
        ))}
      </div>
      <ul className="text-xs text-muted">
        {u.per_endpoint.slice(0, 5).map((e) => <li key={e.endpoint} className="flex justify-between gap-3"><code>{e.endpoint}</code><span>{e.calls}</span></li>)}
      </ul>
    </div>
  );
}
