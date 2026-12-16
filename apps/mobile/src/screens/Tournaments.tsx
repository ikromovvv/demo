import { useState } from "react";
import { Text, View } from "react-native";
import type { TBrief, TDetail, TFixture, TFormat } from "../api";
import { confirm, Field, Head, Item, Link, useAction } from "../kit";
import { useNav } from "../nav";
import { Button, c, F, Page, Pills, s, Tag, useApp } from "../ui";

export function Tournaments() {
  const { api, t } = useApp();
  const { push } = useNav();
  const [name, setName] = useState("");
  const [size, setSize] = useState("8");
  const [format, setFormat] = useState<TFormat>("single");
  const act = useAction();
  return (
    <Page get={() => api.call<TBrief[]>("/tournaments")} deps={[api]}>
      {(rows, reload) => (
        <>
          <Head title={t("tournaments")} />
          {rows.length === 0 && <Text style={s.muted}>{t("noTournaments")}</Text>}
          {rows.map((x) => <Item key={x.id} title={x.name} sub={`${t(`f.${x.format}`)} · ${t(`st.${x.status}`)} · ${x.players}/${x.max_players}`} onPress={() => push({ name: "tournament", id: x.id })} />)}
          <View style={s.card}>
            <Text style={s.bold}>{t("newTournament")}</Text>
            <Field label={t("tName")} value={name} onChangeText={setName} maxLength={60} />
            <Text style={s.muted}>{t("maxPlayers")}</Text>
            <Pills value={size} onChange={setSize} items={["4", "8", "16", "32", "64"].map((v) => ({ id: v, label: v }))} />
            <Pills value={format} onChange={setFormat} items={(["single", "double", "groups"] as const).map((v) => ({ id: v, label: t(`f.${v}`) }))} />
            <Button title={t("create")} disabled={act.busy || name.trim().length < 3} onPress={() => act.run(() => api.call("/tournaments", { name: name.trim(), max_players: Number(size), format, description: "" }), () => { setName(""); reload(); })} />
            {act.note}
          </View>
        </>
      )}
    </Page>
  );
}

export function Tournament({ id }: { id: number }) {
  const { api, t } = useApp();
  const act = useAction();
  return (
    <Page get={() => api.call<TDetail>(`/tournaments/${id}`)} deps={[api, id]}>
      {(d, reload) => {
        const url = `/tournaments/${id}`;
        const win = (f: TFixture, player: { id: number; name: string }) => confirm(t("pick", { name: player.name }), t("accept"), t("cancel"),
          () => act.run(() => api.call(`${url}/fixtures/${f.id}/result`, { winner: player.id }), reload));
        return (
          <>
            <Head title={d.name} />
            <Text style={s.muted}>{t(`f.${d.format}`)} · {t(`st.${d.status}`)} · {t("players", { n: d.players, m: d.max_players })}</Text>
            {!!d.champion && <View style={s.card}><Text style={[s.bold, { color: c.warning }]}>{t("champion", { name: d.champion })}</Text></View>}
            {d.status === "open" && (
              <>
                <Button title={t(d.joined ? "leaveT" : "join")} quiet={d.joined} onPress={() => act.run(() => api.call(`${url}/join`, undefined, d.joined ? "DELETE" : "POST"), reload)} />
                {d.is_owner && <Button title={t("start")} onPress={() => act.run(() => api.call(`${url}/start`, undefined, "POST"), reload)} />}
                <View style={s.card}>{d.entries.map((e) => <Text key={e.id} style={s.text}>{e.name}</Text>)}</View>
              </>
            )}
            {d.standings.map((g) => (
              <View key={g.group} style={s.card}>
                <Text style={s.bold}>{t("sg.group", { n: g.group })}</Text>
                {g.rows.map((r) => <View key={r.id} style={s.row}><Text style={s.text}>{r.name}</Text><Text style={s.mono}>{r.wins}–{r.losses}</Text></View>)}
              </View>
            ))}
            {d.status !== "open" && d.stages.map((stage) => (
              <View key={`${stage.stage}-${stage.group}`} style={{ gap: 8 }}>
                <Text style={s.h2}>{t(`sg.${stage.stage}`, { n: stage.group })}</Text>
                {stage.rounds.flatMap((r) => r.fixtures.filter((f) => !f.bye && !f.void).map((f) => (
                  <View key={f.id} style={s.card}>
                    <Tag label={`R${r.round}`} color={c.muted} />
                    {[f.a, f.b].map((p, i) => (
                      <View key={i} style={s.row}>
                        <Text style={[s.text, f.winner !== null && p?.id === f.winner && { color: c.success, fontFamily: F.b }]}>{p?.name ?? t("tbd")}</Text>
                        {d.is_owner && d.status === "running" && f.winner === null && f.a && f.b && p && <Link title="✓" onPress={() => win(f, p)} />}
                      </View>
                    ))}
                    {d.is_owner && f.winner !== null && d.status !== "cancelled" && <Link danger title={t("undo")} onPress={() => confirm(t("sure"), t("undo"), t("cancel"), () => act.run(() => api.call(`${url}/fixtures/${f.id}/result`, undefined, "DELETE"), reload))} />}
                  </View>
                )))}
              </View>
            ))}
            {act.note}
            {d.is_owner && (d.status === "open" || d.status === "running") && <Button quiet title={t("cancelT")} onPress={() => confirm(t("sure"), t("cancelT"), t("cancel"), () => act.run(() => api.call(`${url}/cancel`, undefined, "POST"), reload))} />}
          </>
        );
      }}
    </Page>
  );
}
