/* How should this moment be recorded? The same choices as the website's dialog. */
import { useEffect, useState } from "react";
import { Modal, Pressable, ScrollView, Text, View } from "react-native";
import { Toggle, useAction } from "./kit";
import { CLIP_DEFAULTS, EXTRA_COST, momentCost, type ClipOptions } from "./logic";
import { Button, c, Pills, s, useApp } from "./ui";

const plus = (n: number) => (n ? ` +${n}` : "");

export function RecordDialog({ title, submit, done, close }: { title: string; submit: (options: ClipOptions) => Promise<unknown>; done: () => void; close: () => void }) {
  const { api, t } = useApp();
  const [o, setO] = useState<ClipOptions>(CLIP_DEFAULTS);
  const act = useAction();
  const set = <K extends keyof ClipOptions>(key: K, value: ClipOptions[K]) => setO((x) => ({ ...x, [key]: value }));
  const cost = momentCost(o);
  const [balance, setBalance] = useState<number>();
  useEffect(() => {
    let active = true;
    api.me().then(({ credits }) => { if (active) setBalance(credits); }).catch(() => {});
    return () => { active = false; };
  }, [api]);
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
            <Toggle label={t("dlgSlowmo") + plus(EXTRA_COST.slowmo)} value={o.slowmo} onChange={(v) => set("slowmo", v)} />
            <Text style={s.muted}>{t("dlgSpeed")}</Text>
            <Pills value={o.priority} onChange={(v) => set("priority", v)} items={(["fast", "standard", "economy"] as const).map((v) => ({ id: v, label: t(`pr.${v}`) + plus(EXTRA_COST.priority[v]) }))} />
          </ScrollView>
          <View style={{ paddingHorizontal: 16, gap: 8 }}>
            <Text style={s.muted}>{t("dlgCost", { n: cost })}</Text>
            {balance !== undefined && <Text style={s.muted}>{t("m.balance", { n: balance })}</Text>}
            {act.note}
            <Button title={t("dlgStart")} disabled={act.busy} onPress={() => act.run(() => submit(o), done)} />
          </View>
        </View>
      </View>
    </Modal>
  );
}
