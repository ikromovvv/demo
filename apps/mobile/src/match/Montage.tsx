import { Check, Clapperboard, Sparkles } from "lucide-react-native";
import { useEffect, useMemo, useRef, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { ApiError, type Clip, type MatchDetail, type MontageTemplate } from "../api";
import type { Key } from "../i18n";
import { Link, Toggle } from "../kit";
import { Button, c, F, Glow, s, Tag, useApp } from "../ui";
import { Watch } from "../video";
import { autoMontageRounds, existingMontage, MAX_MONTAGE_ROUNDS, MONTAGE_CREDITS, montageRequest, montageRounds, toggleMontageRound } from "./montageOptions";

const TEMPLATES: MontageTemplate[] = ["classic", "pulse", "cinema", "hype"];
const HIGHLIGHT_LABEL: Record<string, Key> = {
  ace: "m.type.ace", "4k": "m.type.4k", "3k": "m.type.3k", clutch: "m.type.clutch", multi_kill: "m.type.multi_kill",
  noscope: "m.type.noscope", wallbang: "m.type.wallbang", entry_frag: "m.type.entry_frag", round_winner: "m.type.round_winner",
};

export function Montage({ match, clips, onQueued, initiallyOpen }: {
  match: MatchDetail; clips: Clip[]; onQueued: (clip: Clip) => void; initiallyOpen: boolean;
}) {
  const { api, t } = useApp();
  const candidates = useMemo(() => montageRounds(match), [match]);
  const suggested = useMemo(() => autoMontageRounds(candidates), [candidates]);
  const [open, setOpen] = useState(initiallyOpen);
  const [selected, setSelected] = useState(suggested);
  const [template, setTemplate] = useState<MontageTemplate>("classic");
  const [broadcast, setBroadcast] = useState(false);
  const [beatOverrides, setBeatOverrides] = useState<Partial<Record<MontageTemplate, boolean>>>({});
  const [shake, setShake] = useState(false);
  const [freeze, setFreeze] = useState(false);
  const [balance, setBalance] = useState<number | null>(null);
  const [balanceVersion, setBalanceVersion] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [expired, setExpired] = useState(false);
  const submitting = useRef(false);

  useEffect(() => {
    if (!open) return;
    let active = true;
    api.me().then(({ credits }) => { if (active) setBalance(credits ?? null); }).catch(() => {});
    return () => { active = false; };
  }, [api, open, balanceVersion]);

  if (!match.mine || candidates.length === 0) return null;

  const choices = selected.filter((number) => candidates.some(({ round }) => round === number));
  const beat = beatOverrides[template] ?? template === "hype";
  const request = montageRequest(match.mine.steamid, candidates, choices, { template, broadcast, beat, shake, freeze });
  const existing = existingMontage(clips, request);
  const short = balance !== null && balance < MONTAGE_CREDITS;

  const submit = async () => {
    if (!request || expired || existing || short || submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      const clip = await api.createMontage(match.id, request);
      onQueued(clip);
      setOpen(false);
    } catch (failure) {
      if (failure instanceof ApiError && failure.code === "demo_expired") {
        setExpired(true);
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
          <View style={styles.section}>
            <View style={styles.wrap}>
              <Text style={s.bold}>{t("m.rounds")}</Text>
              <Tag label={t("m.count", { n: choices.length, max: MAX_MONTAGE_ROUNDS })} color={c.cyan} />
            </View>
            <View style={styles.wrap}>
              <Link title={t("m.auto")} onPress={() => setSelected(suggested)} />
              <Link title={t("m.clear")} onPress={() => setSelected([])} />
            </View>
            <View style={styles.grid}>
              {candidates.map(({ round, types }) => {
                const checked = choices.includes(round);
                const disabled = !checked && choices.length >= MAX_MONTAGE_ROUNDS;
                const summary = [...new Set(types.map((type) => t(HIGHLIGHT_LABEL[type] ?? "m.type.other")))].join(" · ");
                return (
                  <Pressable key={round} accessibilityRole="checkbox" accessibilityState={{ checked, disabled }}
                    onPress={() => setSelected(toggleMontageRound(choices, round))} disabled={disabled}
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
          </View>
          <View style={styles.section}>
            <Text style={s.bold}>{t("m.template")}</Text>
            <View accessibilityRole="radiogroup" style={styles.wrap}>
              {TEMPLATES.map((name) => (
                <Pressable key={name} accessibilityRole="radio" accessibilityState={{ checked: name === template }}
                  onPress={() => setTemplate(name)} style={[styles.preset, name === template && styles.selected]}>
                  <Text style={s.bold}>{t(`m.template.${name}`)}</Text>
                </Pressable>
              ))}
            </View>
            <Text style={s.muted}>{t(`m.desc.${template}`)}</Text>
            <Toggle label={t("m.beat")} value={beat} onChange={(value) => setBeatOverrides((overrides) => ({ ...overrides, [template]: value }))} />
            <Toggle label={t("m.shake")} value={shake} onChange={setShake} />
            <Toggle label={t("m.freeze")} value={freeze} onChange={setFreeze} />
            <Toggle label={t("m.broadcast")} value={broadcast} onChange={setBroadcast} />
            <Text style={s.muted}>{t("m.broadcastHelp")}</Text>
          </View>
          <View style={styles.section}>
            <View style={styles.wrap}>
              <Text style={styles.format}>{template === "hype" ? "9:16" : "16:9"} · 1080p · 60 fps</Text>
              {balance !== null && <Text style={s.muted}>{t("m.balance", { n: balance })}</Text>}
            </View>
            {(expired || error || (short && !existing)) && (
              <Text accessibilityRole="alert" style={s.error}>{expired ? t("m.expired") : error || t("m.insufficient")}</Text>
            )}
            {short && !existing && <Link title={t("m.refreshBalance")} onPress={() => {
              setError("");
              setBalanceVersion((version) => version + 1);
            }} />}
            {existing ? (
              <>
                <Text accessibilityLiveRegion="polite" style={s.text}>{t("m.existing")} · {t(`cl.${existing.status}`)}</Text>
                {existing.status === "ready" && existing.url && <Watch url={existing.url} portrait={existing.options?.format === "9:16"} />}
              </>
            ) : (
              <Button title={busy ? t("m.sending") : t("m.submit", { n: MONTAGE_CREDITS })}
                onPress={() => void submit()} disabled={busy || !request || short || expired} />
            )}
            <Button title={t("close")} quiet onPress={() => setOpen(false)} disabled={busy} />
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
