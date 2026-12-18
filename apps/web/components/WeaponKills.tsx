"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Play } from "lucide-react";
import { getWeaponKills, requestClip, type WeaponMatch, type WeaponVideo } from "@/lib/api";
import { renderRequestErrorKey } from "@/lib/clipQueue";
import { mapLabel } from "@/lib/data";
import { useT } from "@/lib/i18n";
import { useRegionalFormats } from "@/lib/RegionalContext";
import { weaponName } from "@/lib/weapons";
import { ClipDialog } from "./ClipDialog";
import { ClipPlayer } from "./clips";

/** Weapon chips and, for the chosen weapon, every match and round with its kills. Renders `children` while no weapon is chosen. */
export function WeaponKills({ children, onlyClips }: { children: React.ReactNode; onlyClips: boolean }) {
  const t = useT();
  const format = useRegionalFormats();
  const [weapon, setWeapon] = useState("");
  const [result, setResult] = useState<{ weapon: string; data: Awaited<ReturnType<typeof getWeaponKills>> } | null>(null);
  const [asking, setAsking] = useState<{ match: WeaponMatch; round: number | null; video: WeaponVideo | null; weapon: string; steamid: string } | null>(null);
  const [playing, setPlaying] = useState<{ matchId: string; clipId: number; title: string } | null>(null);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true;
    const load = () => getWeaponKills(weapon).then((data) => {
      if (active) setResult({ weapon, data });
    }).catch(() => {});
    load();
    const timer = window.setInterval(() => { if (!document.hidden) load(); }, 60_000); // the API allows 600 requests an hour
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [weapon, reload]);
  const chips = Object.entries(result?.data.weapons ?? {});
  const data = result?.weapon === weapon ? result.data : null;

  const action = (m: WeaponMatch, round: number | null, video: WeaponVideo | null) => {
    const record = () => {
      if (data?.steamid) setAsking({ match: m, round, video, weapon, steamid: data.steamid });
    };
    if (video?.status === "ready") return (
      <span className="inline-flex flex-wrap gap-1.5">
        <button type="button" onClick={() => setPlaying({
          matchId: String(m.match_id), clipId: video.id,
          title: `${weaponName(weapon)} · ${round === null ? t("mont.all") : `${t("clip.round")} ${round}`}`,
        })} className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-1.5 text-xs font-semibold text-white">
          <Play size={14} aria-hidden="true" /> {t("clip.watch")}
        </button>
        {m.can_record && <button type="button" onClick={record} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-primary">
          {t("studio.remix")}
        </button>}
      </span>
    );
    if (video) return <span role="status" className="text-xs text-cyan">{t(video.status === "queued" ? "wp.queued" : "wp.rendering")}</span>;
    if (!m.can_record) return <span className="text-xs text-muted">{t("wp.noDemo")}</span>;
    return (
      <button type="button" onClick={record} className="rounded-lg border border-line px-3 py-1.5 text-xs hover:border-primary">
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
              {w ? `${weaponName(w)} (${format.number(n)})` : t("wp.moments")}
            </button>
          ))}
        </div>
      )}
      {!weapon ? children : !data ? <p role="status" className="text-sm text-muted">{t("mp.loading")}</p> : (
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {data.matches.filter((m) => !onlyClips || m.video?.status === "ready" || m.rounds.some((r) => r.video?.status === "ready")).map((m) => (
            <li key={m.match_id} className="card space-y-2 p-4">
              <Link href={`/matches/${m.match_id}`} className="block font-semibold hover:text-primary">{mapLabel(m.map)} · {format.date(m.at, { dateStyle: "medium" })}</Link>
              <div className="flex items-center justify-between gap-2"><span className="text-sm text-muted">{weaponName(weapon)}: {t("hl.kills", { n: m.kills })}</span>{(!onlyClips || m.video?.status === "ready") && action(m, null, m.video)}</div>
              {m.rounds.filter((r) => !onlyClips || r.video?.status === "ready").map((r) => (
                <div key={r.round} className="flex items-center justify-between gap-2 border-t border-line pt-2 text-sm">
                  <span>R{r.round} · {t("hl.kills", { n: r.kills })}{r.headshots ? ` · HS ${r.headshots}` : ""}</span>{action(m, r.round, r.video)}
                </div>
              ))}
            </li>
          ))}
        </ul>
      )}
      {asking && (
        <ClipDialog credits={null} onClose={() => setAsking(null)}
          target={{ kind: asking.round === null ? "montage" : "moment", round: asking.round ?? 0, rounds: asking.round === null ? asking.match.rounds.map((r) => r.round) : [], steamid: asking.steamid, initialOptions: asking.video?.options }}
          onSubmit={async (options) => {
            try {
              await requestClip(String(asking.match.match_id), { kind: asking.round === null ? "montage" : "moment", steamid: asking.steamid, weapon: asking.weapon, options,
                ...(asking.round === null ? {} : { round_number: asking.round }) });
              setAsking(null);
              setReload((previous) => previous + 1);
              return null;
            } catch (e) {
              const key = renderRequestErrorKey(e);
              return key ? t(key) : e instanceof Error ? e.message : "Error";
            }
          }} />
      )}
      {playing && <ClipPlayer key={playing.clipId} {...playing} onClose={() => setPlaying(null)} />}
    </div>
  );
}
