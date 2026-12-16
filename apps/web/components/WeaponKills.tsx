"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Play } from "lucide-react";
import { getWeaponKills, requestClip, type WeaponMatch, type WeaponVideo } from "@/lib/api";
import { mapLabel } from "@/lib/data";
import { useT } from "@/lib/i18n";
import { weaponName } from "@/lib/weapons";
import { ClipDialog } from "./ClipDialog";

/** Weapon chips and, for the chosen weapon, every match and round with its kills. Renders `children` while no weapon is chosen. */
export function WeaponKills({ children }: { children: React.ReactNode }) {
  const t = useT();
  const [weapon, setWeapon] = useState("");
  const [data, setData] = useState<Awaited<ReturnType<typeof getWeaponKills>> | null>(null);
  const [asking, setAsking] = useState<{ match: WeaponMatch; round: number | null } | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const load = useCallback(() => getWeaponKills(weapon).then(setData).catch(() => {}), [weapon]);
  useEffect(() => {
    load();
    const timer = window.setInterval(load, 10_000);
    return () => window.clearInterval(timer);
  }, [load]);
  const chips = Object.entries(data?.weapons ?? {});

  const action = (m: WeaponMatch, round: number | null, video: WeaponVideo | null) => {
    if (video?.url) return (
      <button onClick={() => setPlaying(video.url)} className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-white">
        <Play size={14} aria-hidden="true" /> {t("clip.watch")}
      </button>
    );
    if (video) return <span className="text-xs text-cyan">{t(`wp.${video.status}` as never)}</span>;
    if (!m.can_record) return <span className="text-xs text-muted">{t("wp.noDemo")}</span>;
    return (
      <button onClick={() => setAsking({ match: m, round })} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-primary">
        {round === null ? t("wp.all") : t("wp.record")}
      </button>
    );
  };

  return (
    <div className="space-y-3">
      {chips.length > 0 && (
        <div role="tablist" aria-label={t("wp.filter")} className="flex flex-wrap gap-2 text-sm">
          {[["", 0] as const, ...chips].map(([w, n]) => (
            <button key={w} role="tab" aria-selected={weapon === w} onClick={() => setWeapon(w)}
              className={`rounded-full border px-3 py-1 ${weapon === w ? "border-primary bg-primary font-semibold text-white" : "border-line text-muted hover:text-ink"}`}>
              {w ? `${weaponName(w)} (${n})` : t("wp.moments")}
            </button>
          ))}
        </div>
      )}
      {!weapon ? children : (
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {data?.matches.map((m) => (
            <li key={m.match_id} className="card space-y-2 p-4">
              <Link href={`/matches/${m.match_id}`} className="block font-semibold hover:text-primary">{mapLabel(m.map)} · {new Date(m.at).toLocaleDateString()}</Link>
              <div className="flex items-center justify-between gap-2"><span className="text-sm text-muted">{weaponName(weapon)}: {t("hl.kills", { n: m.kills })}</span>{action(m, null, m.video)}</div>
              {m.rounds.map((r) => (
                <div key={r.round} className="flex items-center justify-between gap-2 border-t border-line pt-2 text-sm">
                  <span>R{r.round} · {t("hl.kills", { n: r.kills })}{r.headshots ? ` · HS ${r.headshots}` : ""}</span>{action(m, r.round, r.video)}
                </div>
              ))}
            </li>
          ))}
        </ul>
      )}
      {asking && data && (
        <ClipDialog credits={null} onClose={() => setAsking(null)}
          target={{ kind: asking.round === null ? "montage" : "moment", round: asking.round ?? 0, rounds: asking.round === null ? asking.match.rounds.map((r) => r.round) : [], steamid: data.steamid }}
          onSubmit={async (options) => {
            try {
              await requestClip(String(asking.match.match_id), { kind: asking.round === null ? "montage" : "moment", steamid: data.steamid, weapon, options,
                ...(asking.round === null ? {} : { round_number: asking.round }) });
              setAsking(null);
              load();
              return null;
            } catch (e) {
              return e instanceof Error ? e.message : "Error";
            }
          }} />
      )}
      {playing && (
        <div role="dialog" aria-modal="true" aria-label={weaponName(weapon)} className="fixed inset-0 z-50 grid place-items-center bg-black/80 p-4" onClick={() => setPlaying(null)}>
          <video src={playing} controls autoPlay className="max-h-[85vh] max-w-full rounded-xl" onClick={(e) => e.stopPropagation()} />
        </div>
      )}
    </div>
  );
}
