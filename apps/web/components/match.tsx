"use client";

import Link from "next/link";
import {
  AlertTriangle, CheckCircle2, Crosshair, Flame, Layers, Play, ShieldAlert, ShieldCheck, ShieldQuestion, Trophy, Zap,
} from "lucide-react";
import { fmt, mapLabel, type Insight } from "@/lib/data";
import { useT, type T } from "@/lib/i18n";
import type { HighlightInfo, MatchView, PlayerStat } from "@/lib/types";

/* ---------- stat card (C) ---------- */
const TONES = {
  success: "text-success bg-success/10 ring-success/30",
  primary: "text-primary bg-primary/10 ring-primary/30",
  cyan: "text-cyan bg-cyan/10 ring-cyan/30",
  warning: "text-warning bg-warning/10 ring-warning/30",
};
const ICONS = { trophy: Trophy, crosshair: Crosshair, flame: Flame, layers: Layers };

export function StatCard(props: {
  icon: keyof typeof ICONS; tone: keyof typeof TONES; value: string; label: string; hint?: string;
}) {
  const Icon = ICONS[props.icon];
  return (
    <div className="card flex items-center gap-4 p-4">
      <span className={`grid h-12 w-12 shrink-0 place-items-center rounded-xl ring-1 ${TONES[props.tone]}`}>
        <Icon size={22} aria-hidden="true" />
      </span>
      <div className="min-w-0">
        <p className="font-mono text-2xl font-bold leading-none tracking-tight">{props.value}</p>
        <p className="mt-1.5 text-sm text-muted">
          {props.label}
          {props.hint && <span className="ml-2 text-xs text-success">{props.hint}</span>}
        </p>
      </div>
    </div>
  );
}

/* ---------- verification badge (spec §8.2: never color alone) ---------- */
export function VerificationBadge({ v }: { v: MatchView["verification"] }) {
  const t = useT();
  const cfg = {
    verified: { Icon: ShieldCheck, cls: "text-success border-success/40", label: t("ver.verified") },
    partially_verified: { Icon: ShieldAlert, cls: "text-warning border-warning/40", label: t("ver.partial") },
    unverified: { Icon: ShieldQuestion, cls: "text-muted border-line", label: t("ver.unverified") },
  }[v];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs ${cfg.cls}`}
      title={t("ver.tip")}>
      <cfg.Icon size={13} aria-hidden="true" /> {cfg.label}
    </span>
  );
}

/* ---------- abstract map art (no Valve assets: spec §10.3) ---------- */
export function MapArt({ map, className = "" }: { map: string; className?: string }) {
  return (
    <div className={`relative overflow-hidden rounded-xl bg-[linear-gradient(135deg,#2a1d5c,#151b2b_55%,#0e3a47)] ${className}`}>
      <svg viewBox="0 0 320 180" className="absolute inset-0 h-full w-full opacity-60" aria-hidden="true">
        <g fill="none" stroke="#855CFF" strokeOpacity=".35" strokeWidth="2">
          <path d="M20 150 L20 90 L90 90 L90 30 L200 30 L200 70 L300 70 L300 150 Z" />
          <path d="M90 90 L150 90 L150 150" />
          <path d="M200 70 L200 120 L250 120" />
        </g>
        <circle cx="70" cy="120" r="5" fill="#22D3EE" />
        <circle cx="240" cy="50" r="5" fill="#F59E0B" />
      </svg>
      <span className="absolute inset-0 grid place-items-center">
        <span className="grid h-12 w-12 place-items-center rounded-full bg-black/50 ring-1 ring-white/30 backdrop-blur">
          <Play size={20} className="ml-0.5 fill-white text-white" aria-hidden="true" />
        </span>
      </span>
      <span className="absolute bottom-2 left-3 text-xs font-medium text-white/90">{mapLabel(map)}</span>
    </div>
  );
}

/* ---------- insights (rule-based, evidence shown) ---------- */
export function InsightList({ items }: { items: Insight[] }) {
  const t = useT();
  if (!items.length) return <p className="text-sm text-muted">{t("ins.none")}</p>;
  return (
    <ul className="space-y-2">
      {items.map((i) => (
        <li key={i.text} className="flex gap-3 rounded-xl bg-elevated/70 px-3 py-2.5">
          {i.tone === "good" ? (
            <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-success" aria-label={t("ins.good")} />
          ) : (
            <AlertTriangle size={18} className="mt-0.5 shrink-0 text-warning" aria-label={t("ins.warn")} />
          )}
          <span className="text-sm">
            {i.text}
            <span className="block font-mono text-[11px] text-muted">{i.evidence}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/* ---------- radar (with table alternative) ---------- */
export function radarAxes(p: PlayerStat, t: T) {
  const perRound = p.rounds ? p.utility_damage / p.rounds : 0;
  return [
    { label: t("radar.firepower"), value: p.adr ?? 0, max: 120, shown: fmt(p.adr, 1), basis: "ADR / 120" },
    { label: t("radar.consistency"), value: p.kast_pct ?? 0, max: 100, shown: fmt(p.kast_pct, 1, "%"), basis: "KAST %" },
    { label: t("radar.entry"), value: p.entry_success_pct ?? 0, max: 100, shown: fmt(p.entry_success_pct, 0, "%"), basis: t("radar.entryBasis") },
    { label: t("radar.precision"), value: p.hs_pct ?? 0, max: 70, shown: fmt(p.hs_pct, 1, "%"), basis: "HS % / 70" },
    { label: t("radar.utility"), value: perRound, max: 15, shown: perRound.toFixed(1), basis: t("radar.utilBasis") },
  ];
}

export function Radar({ player }: { player: PlayerStat }) {
  const t = useT();
  const axes = radarAxes(player, t);
  const cx = 130, cy = 120, R = 86;
  const pt = (i: number, r: number) => {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / axes.length;
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
  };
  const poly = (r: (i: number) => number) => axes.map((_, i) => pt(i, r(i)).join(",")).join(" ");
  return (
    <figure>
      <svg viewBox="0 0 260 250" className="mx-auto w-full max-w-[300px]" role="img"
        aria-label={`${t("radar.aria")}: ${axes.map((a) => `${a.label} ${a.shown}`).join(", ")}`}>
        <defs>
          <linearGradient id="radar-fill" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#22D3EE" stopOpacity=".55" />
            <stop offset="1" stopColor="#855CFF" stopOpacity=".55" />
          </linearGradient>
        </defs>
        {[0.25, 0.5, 0.75, 1].map((f) => (
          <polygon key={f} points={poly(() => R * f)} fill="none" stroke="#2B3448" />
        ))}
        {axes.map((_, i) => {
          const [x, y] = pt(i, R);
          return <line key={i} x1={cx} y1={cy} x2={x} y2={y} stroke="#2B3448" />;
        })}
        <polygon points={poly((i) => R * Math.min(axes[i].value / axes[i].max, 1))} fill="url(#radar-fill)" stroke="#855CFF" strokeWidth="2" />
        {axes.map((a, i) => {
          const [x, y] = pt(i, R + 18);
          return (
            <text key={a.label} x={x} y={y} textAnchor="middle" dominantBaseline="middle" className="fill-[#A1A1AA] text-[10px]">
              {a.label}
            </text>
          );
        })}
      </svg>
      <details className="mt-2 text-xs text-muted">
        <summary className="cursor-pointer select-none hover:text-ink">{t("radar.table")}</summary>
        <table className="mt-2 w-full">
          <thead><tr className="text-left"><th className="py-1 font-medium">{t("radar.axis")}</th><th className="font-medium">{t("radar.value")}</th><th className="font-medium">{t("radar.scale")}</th></tr></thead>
          <tbody>
            {axes.map((a) => (
              <tr key={a.label} className="border-t border-line"><td className="py-1">{a.label}</td><td className="font-mono text-ink">{a.shown}</td><td>{a.basis}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}

/* ---------- round timeline ---------- */
export function RoundTimeline({ match, me }: { match: MatchView; me: string }) {
  const t = useT();
  return (
    <ol className="flex flex-wrap gap-1.5" aria-label={t("rounds.aria")}>
      {match.rounds.map((r) => {
        const side = r.t_players.includes(me) ? "T" : r.ct_players.includes(me) ? "CT" : null;
        const won = side && r.winner === side;
        return (
          <li key={r.number}
            title={`${t("rounds.round", { n: r.number })}: ${won ? t("rounds.won") : t("rounds.lost")}${r.reason ? ` (${r.reason.replaceAll("_", " ")})` : ""} · ${t("rounds.side", { side: side ?? "?" })}`}
            className={`grid h-9 w-9 place-items-center rounded-lg font-mono text-xs font-semibold ring-1 ${
              won ? "bg-success/15 text-success ring-success/40" : "bg-error/10 text-error ring-error/30"
            }`}>
            <span className="sr-only">{t("rounds.round", { n: r.number })} {won ? t("rounds.won") : t("rounds.lost")}</span>
            <span aria-hidden="true">{won ? t("rounds.W") : t("rounds.L")}</span>
          </li>
        );
      })}
    </ol>
  );
}

/* ---------- scoreboard ---------- */
export function Scoreboard({ players, caption }: { players: PlayerStat[]; caption: string }) {
  const t = useT();
  const cols: [string, (p: PlayerStat) => string][] = [
    ["K", (p) => String(p.kills)], ["D", (p) => String(p.deaths)], ["A", (p) => String(p.assists)],
    ["K/D", (p) => fmt(p.kd, 2)], ["ADR", (p) => fmt(p.adr, 1)], ["HS%", (p) => fmt(p.hs_pct, 0)],
    ["KAST", (p) => fmt(p.kast_pct, 0, "%")], [t("sb.rating"), (p) => fmt(p.rating, 2)],
  ];
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-left text-xs uppercase tracking-wide text-muted">
            <th scope="col" className="py-2 pl-3 font-medium">{t("sb.player")}</th>
            {cols.map(([h]) => <th key={h} scope="col" className="py-2 text-right font-medium last:pr-3">{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {players.map((p) => (
            <tr key={p.steamid} className={`border-t border-line ${p.is_me ? "bg-primary/10" : ""}`}>
              <th scope="row" className="py-2.5 pl-3 text-left font-medium">
                {p.name}
                {p.is_me && <span className="ml-2 rounded bg-primary px-1.5 py-0.5 text-[10px] font-bold text-white">{t("common.you")}</span>}
              </th>
              {cols.map(([h, f]) => <td key={h} className="py-2.5 text-right font-mono tabular-nums last:pr-3">{f(p)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* ---------- highlights ---------- */
const HL_STYLE: Record<string, string> = {
  ace: "bg-warning/15 text-warning ring-warning/40",
  "4k": "bg-primary/15 text-primary ring-primary/40",
  "3k": "bg-primary/10 text-primary ring-primary/30",
  clutch: "bg-cyan/15 text-cyan ring-cyan/40",
};

export function HighlightList({ items, names, tickrate }: { items: HighlightInfo[]; names: Record<string, string>; tickrate: number }) {
  const t = useT();
  if (!items.length) return <p className="text-sm text-muted">{t("hl.none")}</p>;
  return (
    <ul className="divide-y divide-line">
      {items.map((h, i) => (
        <li key={`${h.type}-${h.round}-${h.player}-${i}`} className="flex items-center gap-3 py-2.5">
          <span className={`w-20 shrink-0 rounded-md px-2 py-1 text-center text-[11px] font-bold uppercase ring-1 ${HL_STYLE[h.type] ?? "bg-elevated text-muted ring-line"}`}>
            {h.type.replace("_", " ")}
          </span>
          <span className="min-w-0 flex-1 text-sm">
            <span className="font-medium">{names[h.player] ?? h.player}</span>
            <span className="text-muted"> · {h.label}</span>
          </span>
          <span className="shrink-0 font-mono text-xs text-muted">
            R{h.round} · {((h.end_tick - h.start_tick) / tickrate).toFixed(0)}s
          </span>
        </li>
      ))}
    </ul>
  );
}

export function SampleNotice() {
  const t = useT();
  return (
    <p className="mb-5 flex items-center gap-2 rounded-xl border border-cyan/30 bg-cyan/5 px-4 py-2.5 text-sm text-cyan">
      <Zap size={16} aria-hidden="true" />
      <span>
        {t("sample.text")}{" "}
        <Link href="/matches" className="font-semibold underline underline-offset-2">{t("sample.upload")}</Link>
      </span>
    </p>
  );
}
