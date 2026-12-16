/* How should this video be recorded? The same choices as the website's dialog; also used to record an existing one differently. */
import { useState } from "react";
import { Modal, Pressable, ScrollView, Text, View } from "react-native";
import type { Clip, Me } from "./api";
import { Toggle, useAction } from "./kit";
import { CLIP_DEFAULTS, clipCost, EXTRA_COST, type ClipKind, type ClipOptions } from "./logic";
import { Button, c, Page, Pills, s, useApp } from "./ui";

const plus = (n: number) => (n ? ` +${n}` : "");

export function RecordDialog({ title, kind = "moment", initial, submit, done, close }: { title: string; kind?: ClipKind; initial?: Partial<ClipOptions> | null;
  submit: (options: ClipOptions) => Promise<Clip>; done: () => void; close: () => void }) {
  const { api, t } = useApp();
  const [o, setO] = useState<ClipOptions>({ ...CLIP_DEFAULTS, ...initial });
  const [exists, setExists] = useState(false);
  const act = useAction();
  const set = <K extends keyof ClipOptions>(key: K, value: ClipOptions[K]) => { setExists(false); setO((x) => ({ ...x, [key]: value })); };
  const cost = clipCost(kind, o);
  // The server answers an identical request with the video that is already there.
  const send = () => act.run(async () => { const clip = await submit(o); if (clip.status === "ready") setExists(true); else done(); });
  return (
    <Modal visible animationType="slide" transparent onRequestClose={close}>
      <View style={{ flex: 1, justifyContent: "flex-end", backgroundColor: "rgba(0,0,0,0.7)" }}>
        <View style={{ maxHeight: "88%", backgroundColor: c.surface, borderTopLeftRadius: 20, borderTopRightRadius: 20, borderWidth: 1, borderColor: c.line, paddingBottom: 24 }}>
          <View style={[s.row, { padding: 16, borderBottomWidth: 1, borderColor: c.line }]}>
            <View style={{ flex: 1 }}><Text style={s.h2}>{t("dlgTitle")}</Text><Text style={s.muted}>{title}</Text></View>
            <Pressable accessibilityRole="button" onPress={close} hitSlop={10}><Text style={[s.bold, { color: c.muted }]}>{t("close")}</Text></Pressable>
          </View>
          <ScrollView contentContainerStyle={{ padding: 16, gap: 12 }}>
            <Text style={s.muted}>{t("dlgFormat")}</Text>
            <Pills value={o.format} onChange={(v) => set("format", v)} items={(["16:9", "4:3", "9:16"] as const).map((v) => ({ id: v, label: v }))} />
            <Text style={s.muted}>{t(`fmt.${o.format}`)}</Text>
            <Text style={s.muted}>{t("dlgQuality")}</Text>
            <Pills value={o.quality} onChange={(v) => set("quality", v)} items={(["720p", "1080p", "1440p"] as const).map((v) => ({ id: v, label: (v === "1440p" ? "2K" : v) + plus(EXTRA_COST.quality[v]) }))} />
            <Text style={s.muted}>{t("dlgFps")}</Text>
            <Pills value={String(o.fps)} onChange={(v) => set("fps", Number(v) as 60 | 120)} items={[{ id: "60", label: "60 FPS" }, { id: "120", label: "120 FPS" + plus(EXTRA_COST.fps[120]) }]} />
            <Toggle label={t("dlgHud")} value={o.hud} onChange={(v) => set("hud", v)} />
            <Toggle label={t("dlgXray")} value={o.xray} onChange={(v) => set("xray", v)} />
            <Toggle label={t("dlgVictim") + plus(EXTRA_COST.victim_pov)} value={o.victim_pov} onChange={(v) => set("victim_pov", v)} />
            <Toggle label={t("dlgSlowmo") + plus(EXTRA_COST.slowmo)} value={o.slowmo} onChange={(v) => set("slowmo", v)} />
            <Text style={s.muted}>{t("dlgSpeed")}</Text>
            <Pills value={o.priority} onChange={(v) => set("priority", v)} items={(["fast", "standard", "economy"] as const).map((v) => ({ id: v, label: t(`pr.${v}`) + plus(EXTRA_COST.priority[v]) }))} />
          </ScrollView>
          <View style={{ paddingHorizontal: 16, gap: 8 }}>
            <Page get={() => api.call<Me & { credits: number }>("/auth/me")} deps={[api]} inline>
              {(me) => <Text style={s.muted}>{t("dlgCost", { n: cost, b: me.credits })}</Text>}
            </Page>
            {act.note}
            {exists && <Text accessibilityRole="alert" style={[s.muted, { color: c.warning }]}>{t("exists")}</Text>}
            <Button title={t("dlgStart")} disabled={act.busy} onPress={send} />
          </View>
        </View>
      </View>
    </Modal>
  );
}
