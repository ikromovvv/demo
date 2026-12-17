import { FaceitImports } from "../IntegrationsPanel";
import { useState } from "react";
import { Text, View } from "react-native";
import { byDay } from "../logic";
import { MatchRow, p } from "../parts";
import { c, Page, Pills, s, useApp } from "../ui";
import { UploadDemo } from "../upload";

const LIVE = ["demos"] as const;

export function Matches() {
  const { api, t, openMatch, regional } = useApp();
  const [source, setSource] = useState<"all" | "faceit" | "other">("all");
  return (
    <Page get={api.matches} deps={[api]} live={LIVE} every={() => 60_000}>
      {({ results }, reload) => {
        const shown = results.filter((m) => source === "all" || (source === "faceit") === (m.demo?.source === "faceit"));
        return (
          <>
            <Text style={s.h1}>{t("matches")}</Text>
            <UploadDemo done={reload} />
            <Pills value={source} onChange={setSource} items={[{ id: "all", label: `${t("all")} ${regional.number(results.length)}` }, { id: "faceit", label: "FACEIT" }, { id: "other", label: t("other") }]} />
            {source === "faceit" && <FaceitImports onRefresh={reload} />}
            {source !== "faceit" && shown.length === 0 && <Text style={s.muted}>{t(results.length ? "noneHere" : "noMatches")}</Text>}
            {byDay(shown, regional.date).map((g) => (
              <View key={g.day} style={p.list}>
                <View style={[s.row, { backgroundColor: c.elevated, paddingHorizontal: 14, paddingVertical: 8, justifyContent: "flex-start" }]}>
                  <Text style={s.bold}>{g.day}</Text><Text style={s.muted}>· {t("games", { n: regional.number(g.items.length) })}</Text>
                </View>
                {g.items.map((m) => <MatchRow key={m.id} m={m} onPress={() => openMatch(m.id)} />)}
              </View>
            ))}
          </>
        );
      }}
    </Page>
  );
}
