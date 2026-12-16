import { ThumbsDown, ThumbsUp } from "lucide-react-native";
import { useState } from "react";
import { Pressable, Text, View } from "react-native";
import type { Highlight } from "../api";
import { day, mapLabel } from "../logic";
import { c, Page, Pills, s, Tag, useApp } from "../ui";
import { Watch } from "../video";

// Entry frags and round-winning kills happen every round: "notable" leaves them out, as on the website.
const ROUTINE = ["entry_frag", "round_winner"];
const ORDER = ["ace", "4k", "clutch", "3k", "multi_kill", "wallbang", "noscope", "entry_frag", "round_winner"];

export function Highlights() {
  const { api, t, openMatch } = useApp();
  const [type, setType] = useState("");
  const [marks, setMarks] = useState<Record<number, string>>({});
  const mark = (h: Highlight, fb: "correct" | "wrong") => {
    const before = marks[h.id] ?? h.feedback;
    const next = before === fb ? "" : fb;
    setMarks((m) => ({ ...m, [h.id]: next }));
    api.rate(h.id, next).catch(() => setMarks((m) => ({ ...m, [h.id]: before })));
  };
  return (
    <Page get={api.highlights} deps={[api]} every={() => 10000}>
      {({ results, counts }) => {
        const notable = results.filter((h) => !ROUTINE.includes(h.type));
        const videos = results.filter((h) => h.clip_url);
        const chosen = type || (videos.length ? "video" : "all"); // open on the moments that can be watched
        const list = chosen === "video" ? videos : chosen === "all" ? notable : results.filter((h) => h.type === chosen);
        return (
          <>
            <Text style={s.h1}>{t("highlights")}</Text>
            <Pills value={chosen} onChange={setType} items={[...(videos.length ? [{ id: "video", label: t("withVideo", { n: videos.length }) }] : []), { id: "all", label: t("notable", { n: notable.length }) },
              ...ORDER.filter((k) => counts[k]).map((k) => ({ id: k, label: `${k.replace("_", " ").toUpperCase()} ${counts[k]}` }))]} />
            {list.length === 0 && <Text style={s.muted}>{t("noHl")}</Text>}
            {list.slice(0, 60).map((h) => {
              const fb = marks[h.id] ?? h.feedback;
              return (
                <View key={h.id} style={s.card}>
                  <View style={s.row}><Text style={[s.bold, { flex: 1 }]}>{h.label}</Text><Tag label={`R${h.round}`} color={c.muted} /></View>
                  <Text style={s.muted}>{mapLabel(h.map)} · {day(h.at)} · {t("kills", { n: h.kills })}</Text>
                  {h.clip_url && <Watch url={h.clip_url} />}
                  <View style={[s.row, { marginTop: 4 }]}>
                    <Pressable accessibilityRole="button" onPress={() => openMatch(h.match_id)} style={{ borderWidth: 1, borderColor: c.line, borderRadius: 8, paddingHorizontal: 12, paddingVertical: 8 }}>
                      <Text style={[s.text, { fontSize: 12 }]}>{t("open")}</Text>
                    </Pressable>
                    <View style={{ flexDirection: "row", gap: 8 }}>
                      {([["correct", ThumbsUp, c.success, "rateOk"], ["wrong", ThumbsDown, c.error, "rateBad"]] as const).map(([v, Icon, color, label]) => (
                        <Pressable key={v} accessibilityRole="button" accessibilityLabel={t(label)} accessibilityState={{ selected: fb === v }} onPress={() => mark(h, v)}
                          style={{ borderWidth: 1, borderColor: fb === v ? color : c.line, borderRadius: 8, padding: 8 }}>
                          <Icon size={16} color={fb === v ? color : c.muted} />
                        </Pressable>
                      ))}
                    </View>
                  </View>
                </View>
              );
            })}
          </>
        );
      }}
    </Page>
  );
}
