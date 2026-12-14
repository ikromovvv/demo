"use client";

import { useEffect, useState } from "react";
import { getEconomy, type BuyType, type EconomyData } from "@/lib/api";
import { useT } from "@/lib/i18n";

const TYPES: BuyType[] = ["pistol", "eco", "force", "full"];
const SIDES = ["T", "CT"] as const;
const FILL: Record<BuyType, string> = { pistol: "#8b93a7", eco: "#6a7186", force: "#e0a63a", full: "#855cff" };

/** Money per round for both sides (bar = equipment bought, dot = round winner), then how each kind of buy fared. */
export function EconomyPanel({ matchId }: { matchId: string | number }) {
  const t = useT();
  const [d, setD] = useState<EconomyData | null>(null);
  const [missing, setMissing] = useState(false);
  useEffect(() => { getEconomy(matchId).then(setD).catch(() => setMissing(true)); }, [matchId]);
  if (missing || !d) return null;
  const max = Math.max(1, ...d.rounds.flatMap((r) => [r.T.equip, r.CT.equip]));
  const W = Math.max(480, d.rounds.length * 34), H = 150, bw = 12;
  const sideName = (s: "T" | "CT") => t(s === "T" ? "ec.t" : "ec.ct");
  return (
    <section aria-labelledby="econ" className="card p-5">
      <h2 id="econ" className="font-semibold">{t("ec.title")}</h2>
      <p className="mb-3 text-xs text-muted">{t("ec.lead", { eco: d.thresholds.eco_below, full: d.thresholds.full_from })}</p>
      <div className="overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H + 26}`} width={W} height={H + 26} role="img" aria-label={t("ec.title")}>
          {d.rounds.map((r, i) => {
            const x = i * 34 + 6;
            return (
              <g key={r.round}>
                {SIDES.map((s, k) => {
                  const h = (r[s].equip / max) * H;
                  return <rect key={s} x={x + k * (bw + 2)} y={H - h} width={bw} height={h} rx="2" fill={FILL[r[s].type]} opacity={s === "T" ? 1 : 0.7}>
                    <title>{`${t("ec.round")} ${r.round} · ${sideName(s)}: ${r[s].equip}$ (${t(`ec.k.${r[s].type}` as never)}) · ${t("ec.bank")} ${r[s].bank}$`}</title>
                  </rect>;
                })}
                <circle cx={x + bw + 1} cy={H + 8} r="3.5" fill={r.winner === "T" ? "#e0a63a" : "#4aa8ff"}><title>{r.winner}</title></circle>
                <text x={x + bw + 1} y={H + 22} textAnchor="middle" fontSize="9" fill="#8b93a7">{r.round}</text>
              </g>
            );
          })}
        </svg>
      </div>
      <ul className="mt-2 flex flex-wrap gap-3 text-xs text-muted">
        {TYPES.map((k) => <li key={k} className="flex items-center gap-1"><span className="inline-block size-2.5 rounded-sm" style={{ background: FILL[k] }} />{t(`ec.k.${k}` as never)}</li>)}
        <li>{t("ec.dots")}</li>
      </ul>

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {SIDES.map((s) => (
          <table key={s} className="w-full text-left text-sm">
            <caption className="mb-1 text-left font-semibold">{sideName(s)}</caption>
            <thead className="text-xs text-muted"><tr><th scope="col">{t("ec.type")}</th><th scope="col">{t("ec.rounds")}</th><th scope="col">{t("ec.won")}</th></tr></thead>
            <tbody>
              {TYPES.filter((k) => d.record[s][k].rounds > 0).map((k) => (
                <tr key={k}><th scope="row" className="font-normal">{t(`ec.k.${k}` as never)}</th><td>{d.record[s][k].rounds}</td><td>{d.record[s][k].won} ({Math.round((100 * d.record[s][k].won) / d.record[s][k].rounds)}%)</td></tr>
              ))}
            </tbody>
          </table>
        ))}
      </div>
      {d.upsets.length > 0 && <p className="mt-3 text-sm">{t("ec.upsets", { rounds: d.upsets.join(", ") })}</p>}
    </section>
  );
}
