import { languageNames } from "../locale";
/* The match page's other tabs: coach, economy, utility, videos. */
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Text, View } from "react-native";
import { orEmpty, type BuyType, type Clip, type Economy, type MatchCoach, type MatchDetail, type Utility } from "../api";
import { Findings } from "../screens/Coach";
import { Link } from "../kit";
import { MatchExplanation } from "./MatchExplanation";
import { Button, c, F, Page, s, Tag, useApp, useScreenRefresh } from "../ui";
import { createLiveRefresh } from "../liveRefresh";
import { clipStorageErrorKey, isNewClip, mapLabel, primaryMomentClips, score, weaponName, type ClipOptions } from "../logic";
import { RecordDialog } from "../recordDialog";
import { useSeen } from "../seen";
import { ClipCard } from "../video";
import { Montage } from "./Montage";
import { repeatCrossMatchMontage } from "./montageOptions";
import { RoundCoach } from "./RoundCoach";

export function CoachTab({ id }: { id: number }) {
  const { api, me } = useApp();
  return <MatchCoachContent key={JSON.stringify([api.base, me.id, id])} id={id} />;
}

function MatchCoachContent({ id }: { id: number }) {
  const { api, t, lang } = useApp();
  return (
    <Page get={async () => ({ coach: await api.call<MatchCoach>(`/matches/${id}/coach`), ai: await api.call<{ enabled: boolean }>("/ai/usage").catch(() => ({ enabled: false })) })} deps={[api, id]} inline>
      {({ coach, ai }) => (
        <>
          <RoundCoach rounds={coach.round_analysis} />
          {coach.findings.length
            ? <Findings items={coach.findings} />
            : <Text style={s.muted}>{t("coach.noMatchFindings")}</Text>}
          {ai.enabled && coach.findings.length > 0 && <MatchExplanation key={lang} id={id} />}
        </>
      )}
    </Page>
  );
}

const BUY: Record<BuyType, string> = { pistol: c.cyan, eco: c.error, force: c.warning, full: c.success };

export function EconomyTab({ id }: { id: number }) {
  const { api, t } = useApp();
  return (
    <Page get={() => api.call<Economy>(`/matches/${id}/economy`).catch(orEmpty({ rounds: [] } as unknown as Economy))} deps={[api, id]} inline>
      {(d) => d.rounds.length === 0 ? <Text style={s.muted}>{t("noEconomy")}</Text> : (
        <>
          {(["T", "CT"] as const).map((side) => (
            <View key={side} style={s.card}>
              <Text style={s.bold}>{side}</Text>
              {(["pistol", "eco", "force", "full"] as const).map((b) => (
                <View key={b} style={s.row}><Tag label={t(`buy.${b}`)} color={BUY[b]} /><Text style={s.mono}>{t("won", { w: d.record[side][b].won, n: d.record[side][b].rounds })}</Text></View>
              ))}
            </View>
          ))}
          <View style={s.card}>
            {d.rounds.map((r) => (
              <View key={r.round} style={[s.row, { borderTopWidth: 1, borderColor: c.line, paddingVertical: 6 }]}>
                <Text style={[s.mono, { width: 26, color: c.muted }]}>{r.round}</Text>
                {(["T", "CT"] as const).map((side) => (
                  <View key={side} style={{ flex: 1, flexDirection: "row", gap: 6, alignItems: "center" }}>
                    <Tag label={t(`buy.${r[side].type}`)} color={BUY[r[side].type]} />
                    <Text style={[s.mono, { fontFamily: r.winner === side ? F.monoB : F.mono, color: r.winner === side ? c.success : c.muted }]}>${r[side].equip}</Text>
                  </View>
                ))}
              </View>
            ))}
          </View>
        </>
      )}
    </Page>
  );
}

export function UtilityTab({ id }: { id: number }) {
  const { api, t } = useApp();
  return (
    <Page get={() => api.call<Utility>(`/matches/${id}/utility`).catch(orEmpty<Utility>({ players: [] }))} deps={[api, id]} inline>
      {(d) => d.players.length === 0 ? <Text style={s.muted}>{t("noUtility")}</Text> : (
        <>
          {d.players.map((p) => (
            <View key={p.steamid} style={s.card}>
              <Text style={s.bold}>{p.name}</Text>
              <Text style={s.muted}>{t("utilLine", { s: p.smokes, f: p.flashes, h: p.hes, m: p.fires })}</Text>
              <Text style={s.muted}>{t("utilLine2", { e: p.enemies_blinded ?? "—", t: p.team_blinded ?? "—", d: p.utility_damage })}</Text>
            </View>
          ))}
        </>
      )}
    </Page>
  );
}

const CLIP_EVENTS = ["clips"] as const;

export function VideoTab({ m, openMontage }: { m: MatchDetail; openMontage: boolean }) {
  const { api } = useApp();
  return (
    <Page get={(signal) => api.clips(m.id, signal)} deps={[api, m.id]} inline>
      {(clips) => <MatchVideos key={m.id} m={m} loaded={clips} openMontage={openMontage} />}
    </Page>
  );
}

function MatchVideos({ m, loaded, openMontage }: { m: MatchDetail; loaded: Clip[]; openMontage: boolean }) {
  const { api, t } = useApp();
  const seen = useSeen();
  const me = m.mine?.steamid;
  const [asking, setAsking] = useState<{ round: number; clip?: Clip } | null>(null);
  const [clips, setClips] = useState(loaded);
  const revision = useRef(0);
  const tracking = clips.some((clip) => clip.status === "queued" || clip.status === "rendering");

  const token = api.token;
  const refreshRef = useRef<{ refresh: () => void } | null>(null);
  const refresh = useCallback(() => refreshRef.current?.refresh(), []);

  useEffect(() => {
    const requests = createLiveRefresh(async (signal) => {
      const before = revision.current;
      const latest = await api.clips(m.id, signal);
      return { before, latest };
    }, () => api.isCurrentToken(token), {
      timeoutMs: 5_000,
      accept: ({ before, latest }) => {
        if (revision.current === before) setClips(latest);
      },
    });
    refreshRef.current = requests;
    return () => {
      refreshRef.current = null;
      requests.close();
    };
  }, [api, m.id, token]);
  useScreenRefresh(api, CLIP_EVENTS, refresh, tracking ? 4_000 : 15_000);

  const acceptClip = (clip: Clip) => {
    if (!api.isCurrentToken(token) || refreshRef.current === null) return;
    revision.current += 1;
    setClips((current) => [clip, ...current.filter(({ id }) => id !== clip.id)]);
    refresh();
  };
  const rounds = new Map<number, string[]>();
  for (const h of m.highlights) if (h.steamid === me) rounds.set(h.round_number, [...(rounds.get(h.round_number) ?? []), h.label]);
  const primary = primaryMomentClips(clips, me, new Set(rounds.keys()));
  const primaryIds = new Set([...primary.values()].map(({ id }) => id));
  const montages = clips.filter((clip) => clip.kind === "montage");
  const others = clips.filter((clip) => clip.kind !== "montage" && !primaryIds.has(clip.id));
  const fresh = (clip: Clip | undefined) => !!clip?.url && isNewClip(clip.id, clip.finished_at, seen, Date.now());
  const list = [...rounds].sort(([a], [b]) => {
    const left = primary.get(a);
    const right = primary.get(b);
    return Number(fresh(right)) - Number(fresh(left)) || Number(!!right?.url) - Number(!!left?.url)
      || (right?.finished_at ?? "").localeCompare(left?.finished_at ?? "") || a - b;
  });
  const repeat = (clip: Clip) => setAsking({ round: clip.round_number, clip });
  const editing = asking?.clip;
  const preview = editing?.sources?.length
    ? (options: ClipOptions) => api.previewCrossMatchMontage(repeatCrossMatchMontage(editing, options))
    : undefined;
  const submit = async (options: ClipOptions, quote?: string) => {
    if (!asking || !api.isCurrentToken(token)) throw new Error("No recording selected");
    const kind = editing?.kind ?? "moment";
    const clip = editing && quote
      ? await api.createCrossMatchMontage(repeatCrossMatchMontage(editing, options), quote)
      : await api.call<Clip>(`/matches/${m.id}/clips`, {
        kind, steamid: editing?.steamid ?? me, options,
        ...(kind !== "montage" ? { round_number: asking.round } : editing?.all_kills ? { all_kills: true } : { rounds: editing?.rounds }),
      });
    acceptClip(clip);
    return clip;
  };

  return (
    <>
      <Montage match={m} clips={clips} onQueued={acceptClip} initiallyOpen={openMontage} />
      {montages.length > 0 && <Text accessibilityRole="header" style={s.h2}>{t("m.videos")}</Text>}
      {montages.map((clip) => <VideoCard key={clip.id} match={m} clip={clip} onRepeat={repeat} />)}
      {list.length > 0 && <Text style={s.h2}>{t("moments")}</Text>}
      {list.map(([round, labels]) => {
        const clip = primary.get(round);
        const storageError = clip?.status === "failed" ? clipStorageErrorKey(clip.error) : undefined;
        const waiting = clips.find((x) => x.kind === "moment" && !x.options?.weapon && x.steamid === me && x.round_number === round
          && (x.status === "queued" || x.status === "rendering"));
        if (clip?.status === "ready" && clip.url) {
          return (
            <VideoCard key={round} match={m} clip={clip} tag={labels.join(", ")} onRepeat={repeat}>
              {waiting && <View style={{ flexDirection: "row" }}><Tag label={`${t(`cl.${waiting.status}`)} · ${waiting.options?.format ?? ""}`} color={c.cyan} /></View>}
            </VideoCard>
          );
        }
        return (
          <View key={round} style={s.card}>
            <View style={s.row}>
              <Text style={[s.bold, { flex: 1 }]}>{t("round", { n: round })} · {labels.join(", ")}</Text>
              {clip && clip.status !== "ready" && <Tag label={t(`cl.${clip.status}`)} color={clip.status === "failed" ? c.error : c.cyan} />}
            </View>
            {storageError && <Text accessibilityLiveRegion="polite" style={s.error}>{t(storageError)}</Text>}
            {(!clip || clip.status === "failed") && !waiting && <Link title={t("record")} onPress={() => setAsking({ round })} />}
          </View>
        );
      })}
      {asking && (
        <RecordDialog title={editing?.kind === "montage" ? t(editing.sources?.length ? "m.multiTitle" : "m.title") : `${m.map_name} · ${t("round", { n: asking.round })}`}
          kind={editing?.kind} initial={editing?.options} preview={preview}
          close={() => setAsking(null)} done={() => setAsking(null)} submit={submit} />
      )}
      {clips.length === 0 && <Text style={s.muted}>{t("noClips")}</Text>}
      <Text style={s.muted}>{t("recordNote")}</Text>
      {others.map((clip) => <VideoCard key={clip.id} match={m} clip={clip} onRepeat={repeat} />)}
    </>
  );
}

function VideoCard({ clip, match, tag, children, onRepeat }: {
  clip: Clip; match: MatchDetail; tag?: string; children?: ReactNode; onRepeat: (clip: Clip) => void;
}) {
  const { t, regional } = useApp();
  const template = clip.options?.template;
  const montage = clip.kind === "montage";
  const sources = clip.sources ?? [];
  const format = clip.options?.format;
  const formatLabel = format === "4:3-stretched" ? t("format.stretched") : format;
  const title = montage ? t(sources.length ? "m.multiTitle" : "m.title")
    : [t("round", { n: clip.round_number }), formatLabel].filter(Boolean).join(" · ");
  const count = sources.length ? sources.reduce((total, source) => total + source.rounds.length, 0) : clip.rounds.length;
  const details = montage
    ? `${t(`m.template.${template ?? "classic"}`)} · ${t("m.roundCount", { n: count })}${formatLabel ? ` · ${formatLabel}` : ""}`
    : "";
  if (clip.status === "ready" && clip.url) {
    const steamid = clip.steamid;
    const hasPlayer = !!steamid && match.teams.slice(0, 2).some((team) => team.players.includes(steamid));
    const result = !sources.length && hasPlayer ? score(match.teams, steamid) : null;
    const version = [clip.player_name, clip.options?.weapon && weaponName(clip.options.weapon), clip.options?.quality,
      clip.options?.broadcast_hud && `HUD · ${languageNames[clip.options.hud_lang ?? "en"]}`,
      clip.options?.broadcast_hud && clip.options.hud_palette && t(`hud.palette.${clip.options.hud_palette}`),
      clip.options?.intro_text, clip.options?.outro_text, clip.options?.logo_text,
      clip.options?.victim_pov && t("povTag")].filter(Boolean).join(" · ");
    return (
      <ClipCard id={clip.id} url={clip.url} matchId={match.id} format={clip.options?.format} poster={clip.poster}
        seconds={clip.duration_s} readyAt={clip.finished_at} title={sources.length ? title : `${match.map_name} · ${title}`}
        tag={tag ?? (details || t("roundTag"))} score={result ? [result.mine, result.theirs] : null}
        map={sources.length ? undefined : mapLabel(match.map_name)} date={sources.length ? undefined : regional.date(match.played_at ?? match.created_at)}>
        {children}
        <Text style={s.muted}>{version}</Text>
        <Link title={t("again")} onPress={() => onRepeat(clip)} />
      </ClipCard>
    );
  }
  const color = clip.status === "ready" ? c.success : clip.status === "failed" ? c.error : c.cyan;
  const storageError = clip.status === "failed" ? clipStorageErrorKey(clip.error) : undefined;
  return (
    <View style={s.card}>
      <View style={s.row}>
        <Text style={[s.bold, { flex: 1 }]}>{title} · {clip.player_name}</Text>
        <View accessibilityLiveRegion="polite"><Tag label={t(`cl.${clip.status}`)} color={color} /></View>
      </View>
      {!!details && <Text style={s.muted}>{details}</Text>}
      {storageError ? <Text accessibilityLiveRegion="polite" style={s.error}>{t(storageError)}</Text>
        : !!clip.error && <Text style={s.error}>{clip.error}</Text>}
    </View>
  );
}
