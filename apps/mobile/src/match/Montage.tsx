import { Check, Clapperboard, Sparkles } from "lucide-react-native";
import { useEffect, useMemo, useRef, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { ApiError, type Clip, type MatchDetail, type MontageOptions, type MontageQuote, type MontageTemplate } from "../api";
import type { Key } from "../i18n";
import { CLIP_FORMATS, CLIP_TEMPLATES, clipCost, EXTRA_COST, lockedClipFormat, mapLabel, renderRequestErrorKey, customHudPalette, type HudPalette } from "../logic";
import { Link, Toggle } from "../kit";
import { Button, c, F, Glow, Page, Pills, s, Tag, useApp } from "../ui";
import { HudLanguage } from "../HudLanguage";
import { BrandingFields } from "../BrandingFields";
import { normalizeBranding, type BrandingOptions } from "../branding";
import { HudPalettePicker } from "../HudPalettePicker";
import { useRenderCapabilities } from "../useRenderCapabilities";
import { Watch } from "../video";
import { MontagePresets } from "./SavedMontageStyles";
import { montagePresetKey } from "./montagePresets";
import { autoMontageRounds, crossMatchMontageRequest, existingMontage, MAX_MONTAGE_ROUNDS, MONTAGE_CREDITS, montageRequest, montageRounds, toggleMontageRound, type MontageRound } from "./montageOptions";

const HIGHLIGHT_LABEL: Record<string, Key> = {
  ace: "m.type.ace", "4k": "m.type.4k", "3k": "m.type.3k", clutch: "m.type.clutch", multi_kill: "m.type.multi_kill",
  noscope: "m.type.noscope", wallbang: "m.type.wallbang", entry_frag: "m.type.entry_frag", round_winner: "m.type.round_winner",
};

type AdditionalMatch = { match: MatchDetail; candidates: MontageRound[]; rounds: number[] };

function RoundChoices({ candidates, selected, remaining, busy, onToggle }: {
  candidates: MontageRound[]; selected: number[]; remaining: number; busy: boolean; onToggle: (round: number) => void;
}) {
  const { t } = useApp();
  return (
    <View style={styles.grid}>
      {candidates.map(({ round, types }) => {
        const checked = selected.includes(round);
        const disabled = busy || (!checked && remaining <= 0);
        const summary = [...new Set(types.map((type) => t(HIGHLIGHT_LABEL[type] ?? "m.type.other")))].join(" · ");
        return (
          <Pressable key={round} accessibilityRole="checkbox" accessibilityState={{ checked, disabled }}
            onPress={() => onToggle(round)} disabled={disabled}
            style={[styles.round, checked && styles.selected, disabled && styles.disabled]}>
            <View style={s.row}>
              <Text style={s.bold}>{t("round", { n: round })}</Text>
              {checked && <Check size={16} color={c.cyan} />}
            </View>
            <Text style={s.muted}>{summary}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

export function Montage({ match, clips, onQueued, initiallyOpen }: {
  match: MatchDetail; clips: Clip[]; onQueued: (clip: Clip) => void; initiallyOpen: boolean;
}) {
  const { api, me, t, regional } = useApp();
  const matchLabel = (source: Pick<MatchDetail, "map_name" | "played_at" | "created_at">) =>
    `${mapLabel(source.map_name)} · ${regional.date(source.played_at ?? source.created_at)}`;
  const presetStorageKey = useMemo(() => montagePresetKey(api.base, me.id), [api.base, me.id]);
  const candidates = useMemo(() => montageRounds(match), [match]);
  const suggested = useMemo(() => autoMontageRounds(candidates), [candidates]);
  const [open, setOpen] = useState(initiallyOpen);
  const token = api.token;
  const [selection, setSelection] = useState<{ api: typeof api; token: typeof token; quality: MontageOptions["quality"] }>();
  const quality = selection?.api === api && selection.token === token ? selection.quality : "1080p";
  const { surcharge, localizedHud, hudPalette: paletteAvailable, branding: brandingAvailable, logoMark } = useRenderCapabilities(api, open);
  const uhdSurcharge = quality === "2160p" ? surcharge : null;
  const [singleRounds, setSingleRounds] = useState(suggested);
  const [multiRounds, setMultiRounds] = useState(suggested);
  const [template, setTemplate] = useState<MontageTemplate>("classic");
  const [format, setFormat] = useState<MontageOptions["format"]>("16:9");
  const [broadcast, setBroadcast] = useState(false);
  const [hudLanguage, setHudLanguage] = useState<MontageOptions["hud_lang"]>("en");
  const [hudPalette, setHudPalette] = useState<HudPalette>("default");
  const [brandingDraft, setBrandingDraft] = useState<BrandingOptions>({});
  const branding = normalizeBranding(brandingDraft);
  const blocked = (broadcast && ((hudLanguage !== "en" && !localizedHud) || (hudPalette !== "default" && !paletteAvailable)))
    || (!!branding?.logo_mark && !logoMark) || !branding || (!brandingAvailable && Object.keys(branding).length > 0);
  const [beatOverrides, setBeatOverrides] = useState<Partial<Record<MontageTemplate, boolean>>>({});
  const [shake, setShake] = useState(false);
  const [freeze, setFreeze] = useState(false);
  const [victimPov, setVictimPov] = useState(false);
  const [linkedSteamId, setLinkedSteamId] = useState<string | null | undefined>(undefined);
  const [balance, setBalance] = useState<number | null>(null);
  const [balanceVersion, setBalanceVersion] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [multi, setMulti] = useState(false);
  const [additional, setAdditional] = useState<AdditionalMatch[]>([]);
  const [picker, setPicker] = useState(false);
  const [page, setPage] = useState(1);
  const [quote, setQuote] = useState<(MontageQuote & { requestKey: string; api: typeof api; token: typeof token }) | null>(null);
  const [expired, setExpired] = useState(false);
  const submitting = useRef(false);

  useEffect(() => {
    if (!open) return;
    let active = true;
    api.me().then(({ credits, steam_id }) => {
      if (!active) return;
      setBalance(credits ?? null);
      setLinkedSteamId(steam_id ?? null);
    }).catch(() => {});
    return () => { active = false; };
  }, [api, open, balanceVersion]);

  if (!match.mine || candidates.length === 0) return null;

  const selected = multi ? multiRounds : singleRounds;
  const setSelected = multi ? setMultiRounds : setSingleRounds;
  const choices = selected.filter((number) => candidates.some(({ round }) => round === number));
  const beat = beatOverrides[template] ?? template === "hype";
  const lockedFormat = lockedClipFormat(template);
  const exportFormat = lockedFormat ?? format;
  const request = montageRequest(match.mine.steamid, candidates, choices, { template, format, broadcast, hudLanguage, hudPalette, branding: brandingDraft, beat, shake, freeze, victim_pov: victimPov, uhdSurcharge });
  const sources = additional.map(({ match, rounds }) => ({ match_id: match.id, rounds }));
  const linkedPlayer = linkedSteamId === match.mine.steamid;
  const cross = multi && linkedPlayer ? crossMatchMontageRequest(request, match.id, sources) : null;
  const requestKey = cross ? JSON.stringify(cross) : "";
  const estimate = requestKey && quote?.requestKey === requestKey && quote.api === api && quote.token === token ? quote : null;
  const existing = multi ? undefined : existingMontage(clips, request);
  const cost = multi ? estimate?.credit_cost : request ? clipCost("montage", request.options) : undefined;
  const short = cost !== undefined && cost > 0 && balance !== null && balance < cost;
  const total = choices.length + (multi ? sources.reduce((n, { rounds }) => n + rounds.length, 0) : 0);
  const remaining = MAX_MONTAGE_ROUNDS - total;

  const resetQuote = () => { setQuote(null); setError(""); };
  const withBusy = async (action: () => Promise<void>) => {
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (failure) {
      setQuote(null);
      const key = renderRequestErrorKey(failure);
      if (key) {
        setError(t(key));
      } else if (failure instanceof ApiError && failure.code === "demo_expired") {
        if (multi) setError(failure.message);
        else setExpired(true);
      } else if (failure instanceof ApiError && failure.code === "insufficient_credits") {
        setError(t("m.insufficient"));
        setBalanceVersion((version) => version + 1);
      } else {
        setError(failure instanceof ApiError ? failure.message : t("offline"));
      }
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  };

  const addMatch = (id: number) => withBusy(async () => {
    const detail = await api.match(id);
    const candidates = montageRounds(detail);
    if (detail.mine?.steamid !== linkedSteamId || !candidates.length) {
      setError(t("m.multiIneligible"));
      return;
    }
    resetQuote();
    setAdditional((groups) => [...groups, { match: detail, candidates, rounds: [] }]);
    setPicker(false);
  });
  const moveMatch = (index: number, step: number) => {
    resetQuote();
    setAdditional((groups) => {
      const order = [...groups];
      [order[index], order[index + step]] = [order[index + step], order[index]];
      return order;
    });
  };

  const preview = () => withBusy(async () => {
    if (blocked || !cross || !api.isCurrentToken(token)) return;
    const value = await api.previewCrossMatchMontage(cross);
    if (api.isCurrentToken(token)) setQuote({ ...value, requestKey, api, token });
  });
  const submit = () => withBusy(async () => {
    if (blocked || !api.isCurrentToken(token) || !request || existing || short || (multi ? !cross || !estimate : expired)) return;
    const clip = cross && estimate
      ? await api.createCrossMatchMontage(cross, estimate.quote)
      : await api.createMontage(match.id, request);
    if (!api.isCurrentToken(token)) return;
    onQueued(clip);
    resetQuote();
    setBalanceVersion((version) => version + 1);
    setSelection(undefined);
    setOpen(false);
  });

  return (
    <Glow style={styles.panel}>
      <View style={styles.header}>
        <View style={styles.icon}><Clapperboard size={21} color={c.cyan} /></View>
        <View style={styles.grow}>
          <Text accessibilityRole="header" style={s.h2}>{t("m.title")}</Text>
          <Text style={s.muted}>{t("m.lead")}</Text>
        </View>
      </View>
      {!open ? <Button title={t("m.open")} onPress={() => setOpen(true)} icon={<Sparkles size={16} color={c.ink} />} /> : (
        <>
          <Toggle label={t("m.multiTitle")} value={multi} onChange={(value) => {
            if (submitting.current) return;
            resetQuote();
            setMulti(value);
          }} />
          <View style={styles.section}>
            <View style={styles.wrap}>
              <Text style={s.bold}>{t("m.rounds")}</Text>
              <Tag label={t("m.count", { n: total, max: MAX_MONTAGE_ROUNDS })} color={c.cyan} />
            </View>
            {multi && <Text style={s.muted}>{t("m.multiHelp")}</Text>}
            {multi && !linkedPlayer && <Text style={s.muted}>{t("m.linkedPlayer")}</Text>}
            {multi && <Text style={s.bold}>1. {matchLabel(match)}</Text>}
            <View style={styles.wrap}>
              {!busy && <Link title={t("m.auto")} onPress={() => {
                resetQuote();
                setSelected(suggested.slice(0, choices.length + remaining));
              }} />}
              {!busy && <Link title={t("m.clear")} onPress={() => { resetQuote(); setSelected([]); }} />}
            </View>
            <RoundChoices candidates={candidates} selected={choices} remaining={remaining} busy={busy}
              onToggle={(round) => { resetQuote(); setSelected(toggleMontageRound(choices, round)); }} />
          </View>
          {multi && additional.map((group, index) => (
            <View key={group.match.id} style={styles.section}>
              <Text style={s.bold}>{index + 2}. {matchLabel(group.match)}</Text>
              <View style={styles.wrap}>
                {!busy && index > 0 && <Link title={t("m.moveUp")} onPress={() => moveMatch(index, -1)} />}
                {!busy && index < additional.length - 1 && <Link title={t("m.moveDown")} onPress={() => moveMatch(index, 1)} />}
                {!busy && <Link title={t("m.removeMatch")} onPress={() => {
                  resetQuote();
                  setAdditional((groups) => groups.filter(({ match }) => match.id !== group.match.id));
                }} />}
              </View>
              <RoundChoices candidates={group.candidates} selected={group.rounds} remaining={remaining} busy={busy}
                onToggle={(round) => {
                  resetQuote();
                  setAdditional((groups) => groups.map((current) => current.match.id === group.match.id
                    ? { ...current, rounds: toggleMontageRound(current.rounds, round) } : current));
                }} />
            </View>
          ))}
          {multi && linkedPlayer && (picker ? (
            <View style={styles.section}>
              <Button title={t("close")} quiet disabled={busy} onPress={() => { resetQuote(); setPicker(false); }} />
              {!!error && <Text accessibilityRole="alert" style={s.error}>{error}</Text>}
              <Page key={page} get={() => api.matchesPage(page)} deps={[api, page]} inline>
                {({ results, next }) => {
                  const options = results.filter((option) => option.id !== match.id && option.mine?.steamid === linkedSteamId
                    && !additional.some((group) => group.match.id === option.id));
                  return (
                    <>
                      {options.length === 0 && <Text style={s.muted}>{t("m.noMoreMatches")}</Text>}
                      {options.map((option) => <Button key={option.id} title={matchLabel(option)} quiet disabled={busy} onPress={() => void addMatch(option.id)} />)}
                      <View style={styles.wrap}>
                        {page > 1 && <Button title={t("m.prevPage")} quiet disabled={busy} onPress={() => { resetQuote(); setPage((n) => n - 1); }} />}
                        {!!next && <Button title={t("m.nextPage")} quiet disabled={busy} onPress={() => { resetQuote(); setPage((n) => n + 1); }} />}
                      </View>
                    </>
                  );
                }}
              </Page>
            </View>
          ) : (
            <Button title={t("m.addMatch")} quiet disabled={busy || additional.length >= MAX_MONTAGE_ROUNDS - 1 || remaining <= 0}
              onPress={() => { setPage(1); setPicker(true); }} />
          ))}
          <View style={styles.section} pointerEvents={busy ? "none" : "auto"}
            accessibilityElementsHidden={busy} importantForAccessibility={busy ? "no-hide-descendants" : "auto"}>
            <Text style={s.bold}>{t("m.template")}</Text>
            <View accessibilityRole="radiogroup" style={styles.wrap}>
              {CLIP_TEMPLATES.map((name) => (
                <Pressable key={name} accessibilityRole="radio" accessibilityState={{ checked: name === template }}
                  onPress={() => { resetQuote(); setTemplate(name); }} style={[styles.preset, name === template && styles.selected]}>
                  <Text style={s.bold}>{t(`m.template.${name}`)}</Text>
                </Pressable>
              ))}
            </View>
            <Text style={s.muted}>{t(`m.desc.${template}`)}</Text>
            {!lockedFormat && (
              <>
                <Text style={s.bold}>{t("dlgFormat")}</Text>
                <Pills items={CLIP_FORMATS.map((id) => ({ id, label: id === "4:3-stretched" ? t("format.stretched") : id }))}
                  value={format} onChange={(value) => { resetQuote(); setFormat(value); }} />
              </>
            )}
            {surcharge !== null && (
              <>
                <Text style={s.bold}>{t("dlgQuality")}</Text>
                <Pills<MontageOptions["quality"]>
                  items={[{ id: "1080p", label: "1080p" }, { id: "2160p", label: surcharge ? `4K +${surcharge}` : "4K" }]}
                  value={quality} onChange={(value) => { resetQuote(); setSelection({ api, token, quality: value }); }} />
              </>
            )}
            <Toggle label={t("m.beat")} value={beat} onChange={(value) => { resetQuote(); setBeatOverrides((overrides) => ({ ...overrides, [template]: value })); }} />
            <Toggle label={t("m.shake")} value={shake} onChange={(value) => { resetQuote(); setShake(value); }} />
            <Toggle label={t("m.freeze")} value={freeze} onChange={(value) => { resetQuote(); setFreeze(value); }} />
            <Toggle label={t("m.broadcast")} value={broadcast} onChange={(value) => { resetQuote(); setBroadcast(value); }} />
            {broadcast && <HudLanguage value={hudLanguage} available={localizedHud} onChange={(language) => {
              if (submitting.current || language === hudLanguage) return;
              resetQuote();
              setHudLanguage(language);
            }} />}
            {broadcast && <HudPalettePicker value={hudPalette} available={paletteAvailable} disabled={busy} onChange={(palette) => {
              if (submitting.current || palette === hudPalette) return;
              resetQuote();
              setHudPalette(palette);
            }} />}
            <Text style={s.muted}>{t("m.broadcastHelp")}</Text>
            <BrandingFields value={brandingDraft} available={brandingAvailable} logoAvailable={logoMark} disabled={busy} onChange={(field, text) => {
              if (submitting.current) return;
              resetQuote();
              setBrandingDraft((current) => ({ ...current, [field]: text }));
            }} />
            <Toggle label={`${t("dlgVictim")} +${EXTRA_COST.victim_pov}`} value={victimPov} onChange={(value) => { resetQuote(); setVictimPov(value); }} />
          </View>
          <MontagePresets key={presetStorageKey} storageKey={presetStorageKey}
            disabled={busy} options={{ template, format: exportFormat, broadcast_hud: broadcast,
              hud_palette: customHudPalette(broadcast, hudPalette), beat, shake, freeze, ...brandingDraft }}
            onApply={(settings) => {
              if (submitting.current) return;
              resetQuote();
              setTemplate(settings.template);
              if (!lockedClipFormat(settings.template)) setFormat(settings.format);
              setBroadcast(settings.broadcast_hud);
              setHudPalette(settings.hud_palette ?? "default");
              setBrandingDraft(normalizeBranding(settings) ?? {});
              setBeatOverrides((overrides) => ({ ...overrides, [settings.template]: settings.beat }));
              setShake(settings.shake);
              setFreeze(settings.freeze);
            }} />
          <View style={styles.section}>
            <View style={styles.wrap}>
              <Text style={styles.format}>{exportFormat === "4:3-stretched" ? t("format.stretched") : exportFormat} · {uhdSurcharge === null ? "1080p" : "4K"} · 60 fps</Text>
              {balance !== null && <Text style={s.muted}>{t("m.balance", { n: balance })}</Text>}
            </View>
            {((!multi && expired) || (error && !(multi && picker)) || (short && !existing)) && (
              <Text accessibilityRole="alert" style={s.error}>{!multi && expired ? t("m.expired") : error || t("m.insufficient")}</Text>
            )}
            {short && !existing && <Link title={t("m.refreshBalance")} onPress={() => {
              setError("");
              setBalanceVersion((version) => version + 1);
            }} />}
            {existing ? (
              <>
                <Text accessibilityLiveRegion="polite" style={s.text}>{t("m.existing")} · {t(`cl.${existing.status}`)}</Text>
                {existing.status === "ready" && existing.url && <Watch url={existing.url} matchId={match.id} clipId={existing.id} format={existing.options?.format} />}
              </>
            ) : multi && !estimate ? (
              <Button title={busy ? t("m.working") : t("m.preview")} onPress={() => void preview()} disabled={busy || blocked || !cross} />
            ) : (
              <>
                {estimate && <Text accessibilityLiveRegion="polite" style={s.text}>{t("m.estimate", { n: estimate.duration_s })}</Text>}
                <Button title={busy ? t("m.sending") : t("m.submit", { n: cost ?? MONTAGE_CREDITS })}
                  onPress={() => void submit()} disabled={busy || blocked || !request || short || (!multi && expired)} />
              </>
            )}
            <Button title={t("close")} quiet onPress={() => { setSelection(undefined); setOpen(false); }} disabled={busy} />
          </View>
        </>
      )}
    </Glow>
  );
}

const styles = StyleSheet.create({
  panel: { gap: 14 },
  header: { flexDirection: "row", alignItems: "center", gap: 12 },
  grow: { flex: 1, gap: 4 },
  icon: { width: 44, height: 44, borderRadius: 12, backgroundColor: `${c.cyan}16`, alignItems: "center", justifyContent: "center" },
  section: { borderTopWidth: 1, borderColor: c.line, paddingTop: 12, gap: 8 },
  wrap: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: 8 },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  round: { flexBasis: "47%", flexGrow: 1, minHeight: 56, borderRadius: 10, borderColor: c.line, borderWidth: 1, padding: 9, gap: 4 },
  preset: { minHeight: 44, justifyContent: "center", borderRadius: 10, borderColor: c.line, borderWidth: 1, paddingHorizontal: 12 },
  selected: { backgroundColor: `${c.primary}1f`, borderColor: c.primary },
  disabled: { opacity: 0.5 },
  format: { color: c.cyan, fontFamily: F.mono, fontSize: 12 },
});
