/* How should this video be recorded? The same choices as the website's dialog; also used to record an existing one differently. */
import { useEffect, useMemo, useState } from "react";
import { Modal, Pressable, ScrollView, Text, View } from "react-native";
import type { Clip, MontageQuote } from "./api";
import { Toggle, useAction } from "./kit";
import { CLIP_DEFAULTS, CLIP_FORMATS, CLIP_HUD_MODES, CLIP_TEMPLATES, clipCost, clipHudMode, effectiveUhdSurcharge, EXTRA_COST, lockedClipFormat, normalizeClipOptions, withClipHud, withHudLanguage, withHudPalette, withUhdSurcharge, type ClipHudMode, type ClipKind, type ClipOptions, type ClipTemplate } from "./logic";
import { Button, c, Pills, s, useApp } from "./ui";

import { BrandingFields } from "./BrandingFields";
import { normalizeBranding } from "./branding";
import { HudLanguage } from "./HudLanguage";
import { HudPalettePicker } from "./HudPalettePicker";
import { useRenderCapabilities } from "./useRenderCapabilities";

const plus = (n: number) => (n ? ` +${n}` : "");

export function RecordDialog({ title, kind = "moment", initial, preview, submit, done, close }: {
  title: string; kind?: ClipKind; initial?: Partial<ClipOptions> | null;
  preview?: (options: ClipOptions) => Promise<MontageQuote>;
  submit: (options: ClipOptions, quote?: string) => Promise<Clip>; done: () => void; close: () => void;
}) {
  const { api, t } = useApp();
  const [draft, setO] = useState(() => withUhdSurcharge({ ...CLIP_DEFAULTS, ...initial }, null));
  const [session] = useState(() => ({ api, token: api.token }));
  const current = () => session.api === api && api.isCurrentToken(session.token);
  const { surcharge, localizedHud, hudPalette, branding: brandingAvailable, logoMark } = useRenderCapabilities(api);
  const effectiveSurcharge = effectiveUhdSurcharge(draft.quality, surcharge);
  const { intro_text, outro_text, logo_text, logo_mark } = draft;
  const branding = useMemo(() => normalizeBranding({ intro_text, outro_text, logo_text, logo_mark }), [intro_text, outro_text, logo_text, logo_mark]);
  const o = useMemo(() => {
    const { intro_text: _intro, outro_text: _outro, logo_text: _logo, logo_mark: _mark, ...options } = draft;
    const localized = withHudLanguage(withUhdSurcharge({ ...options, ...branding }, effectiveSurcharge), draft.hud_lang);
    return normalizeClipOptions(withHudPalette(localized, draft.hud_palette));
  }, [draft, effectiveSurcharge, branding]);
  const blocked = (!!o.hud_lang && !localizedHud) || (!!o.hud_palette && !hudPalette)
    || (!!o.logo_mark && !logoMark) || !branding || (!brandingAvailable && Object.keys(branding).length > 0);
  const template = o.template ?? "classic";
  const [exists, setExists] = useState(false);
  const [estimate, setQuote] = useState<{ options: ClipOptions; quote: MontageQuote } | null>(null);
  const quote = estimate?.options === o ? estimate.quote : null;
  const [balance, setBalance] = useState<number>();
  const act = useAction();
  useEffect(() => {
    let active = true;
    api.me().then(({ credits }) => { if (active) setBalance(credits); }).catch(() => {});
    return () => { active = false; };
  }, [api]);
  const set = <K extends keyof ClipOptions>(key: K, value: ClipOptions[K]) => {
    if (act.busy) return;
    setExists(false);
    setQuote(null);
    setO((x) => ({ ...x, [key]: value }));
  };
  const chooseTemplate = (value: ClipTemplate) => {
    if (act.busy || template === value) return;
    setExists(false);
    setQuote(null);
    setO((current) => ({ ...current, template: value, beat: value === "hype" }));
  };
  const chooseHud = (mode: ClipHudMode) => {
    if (act.busy || clipHudMode(o) === mode) return;
    setExists(false);
    setQuote(null);
    setO((current) => withClipHud(current, mode));
  };
  const cost = quote?.credit_cost ?? clipCost(kind, o);
  // The server answers an identical request with the video that is already there.
  const send = () => act.run(async () => {
    if (!current() || blocked) return;
    if (preview && !quote) {
      const value = await preview(o);
      if (current()) setQuote({ options: o, quote: value });
      return;
    }
    setQuote(null);
    const clip = await submit(o, quote?.quote);
    if (!current()) return;
    if (clip.status === "ready") setExists(true);
    else done();
  });
  return (
    <Modal visible animationType="slide" transparent onRequestClose={close}>
      <View style={{ flex: 1, justifyContent: "flex-end", backgroundColor: "rgba(0,0,0,0.7)" }}>
        <View style={{ maxHeight: "88%", backgroundColor: c.surface, borderTopLeftRadius: 20, borderTopRightRadius: 20, borderWidth: 1, borderColor: c.line, paddingBottom: 24 }}>
          <View style={[s.row, { padding: 16, borderBottomWidth: 1, borderColor: c.line }]}>
            <View style={{ flex: 1 }}><Text style={s.h2}>{t("dlgTitle")}</Text><Text style={s.muted}>{title}</Text></View>
            <Pressable accessibilityRole="button" onPress={close} hitSlop={10}><Text style={[s.bold, { color: c.muted }]}>{t("close")}</Text></Pressable>
          </View>
          <ScrollView contentContainerStyle={{ padding: 16, gap: 12 }}>
            <Text style={s.muted}>{t("m.template")}</Text>
            <Pills value={template} onChange={chooseTemplate} items={CLIP_TEMPLATES.map((id) => ({ id, label: t(`m.template.${id}`) }))} />
            <Text style={s.muted}>{t(`m.desc.${template}`)}</Text>
            <Text style={s.muted}>{t("dlgFormat")}</Text>
            {!lockedClipFormat(template) && <Pills value={o.format} onChange={(v) => set("format", v)} items={CLIP_FORMATS.map((v) => ({ id: v, label: v === "4:3-stretched" ? t("format.stretched") : v }))} />}
            <Text style={s.muted}>{t(`fmt.${o.format}`)}</Text>
            <Text style={s.muted}>{t("dlgQuality")}</Text>
            <Pills value={o.quality} onChange={(v) => set("quality", v)} items={[
              ...(["720p", "1080p", "1440p"] as const).map((id) => ({ id, label: (id === "1440p" ? "2K" : id) + plus(EXTRA_COST.quality[id]) })),
              ...(surcharge === null ? [] : [{ id: "2160p" as const, label: "4K" + plus(surcharge) }]),
            ]} />
            <Text style={s.muted}>{t("dlgFps")}</Text>
            <Pills value={String(o.fps)} onChange={(v) => set("fps", Number(v) as 60 | 120)} items={[{ id: "60", label: "60 FPS" }, { id: "120", label: "120 FPS" + plus(EXTRA_COST.fps[120]) }]} />
            <Text style={s.muted}>{t("dlgOverlay")}</Text>
            <Pills value={clipHudMode(o)} onChange={chooseHud} items={CLIP_HUD_MODES.map((id) => ({ id, label: t(`dlgHud.${id}`) }))} />
            {o.broadcast_hud && <HudLanguage available={localizedHud} value={o.hud_lang}
              onChange={(language) => set("hud_lang", language)} />}
            {o.broadcast_hud && <HudPalettePicker available={hudPalette} value={o.hud_palette} disabled={act.busy}
              onChange={(palette) => set("hud_palette", palette === "default" ? undefined : palette)} />}
            <BrandingFields value={draft} available={brandingAvailable} logoAvailable={logoMark} disabled={act.busy} onChange={set} />
            <Toggle label={t("dlgXray")} value={o.xray} onChange={(v) => set("xray", v)} />
            <Toggle label={t("dlgVictim") + plus(EXTRA_COST.victim_pov)} value={o.victim_pov} onChange={(v) => set("victim_pov", v)} />
            <Toggle label={t("dlgSlowmo") + plus(EXTRA_COST.slowmo)} value={o.slowmo} onChange={(v) => set("slowmo", v)} />
            <Text style={s.muted}>{t("dlgSpeed")}</Text>
            <Pills value={o.priority} onChange={(v) => set("priority", v)} items={(["fast", "standard", "economy"] as const).map((v) => ({ id: v, label: t(`pr.${v}`) + plus(EXTRA_COST.priority[v]) }))} />
          </ScrollView>
          <View style={{ paddingHorizontal: 16, gap: 8 }}>
            <Text style={s.muted}>{t("dlgCost", { n: cost })}</Text>
            {balance !== undefined && <Text style={s.muted}>{t("m.balance", { n: balance })}</Text>}
            {act.note}
            {quote && <Text accessibilityLiveRegion="polite" style={s.text}>{t("m.estimate", { n: quote.duration_s })}</Text>}
            {exists && <Text accessibilityRole="alert" style={[s.muted, { color: c.warning }]}>{t("exists")}</Text>}
            <Button title={t(preview && !quote ? "m.preview" : "dlgStart")} disabled={act.busy || exists || !current() || blocked} onPress={send} />
          </View>
        </View>
      </View>
    </Modal>
  );
}
