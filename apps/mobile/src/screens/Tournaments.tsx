import { useRef, useState } from "react";
import { Text, View } from "react-native";
import type { TDetail, TFixture, TFormat, TeamRow, TMode } from "../api";
import { confirm, Field, Head, Item, Link, useAction } from "../kit";
import { parseTournamentScore, tournamentList, tournamentScoreActions, tournamentResultPath, type TournamentList } from "../tournamentScores";
import { useNav } from "../nav";
import { Button, c, F, Page, Pills, s, Tag, useApp } from "../ui";

function TeamPicker({ team, onSelect }: { team: string; onSelect: (id: string) => void }) {
  const { api, t } = useApp();
  return (
    <Page get={() => api.call<{ results: TeamRow[] }>("/auth/teams")} deps={[api]} inline>
      {({ results }) => {
        const teams = results.filter((row) => row.role === "owner");
        return teams.length ? (
          <View style={{ gap: 8 }}>
            <Text style={s.muted}>{t("tt.teamChoice")}</Text>
            <Pills value={team} onChange={onSelect} items={teams.map(({ id, name }) => ({ id: String(id), label: `${name} · #${id}` }))} />
          </View>
        ) : <Text style={s.muted}>{t("tt.noTeams")}</Text>;
      }}
    </Page>
  );
}

export function Tournaments() {
  const { api, me } = useApp();
  return <TournamentListScreen key={JSON.stringify([api.base, me.id])} />;
}

function TournamentListScreen() {
  const { api, t } = useApp();
  const { push } = useNav();
  const [name, setName] = useState("");
  const [size, setSize] = useState("8");
  const [format, setFormat] = useState<TFormat>("single");
  const [mode, setMode] = useState<TMode>("solo");
  const [team, setTeam] = useState("");
  const act = useAction();
  return (
    <Page get={() => api.call<TournamentList>("/tournaments?modes=1").then(tournamentList)} deps={[api]}>
      {({ rows, teamEnabled }, reload) => (
        <>
          <Head title={t("tournaments")} />
          {rows.length === 0 && <Text style={s.muted}>{t("noTournaments")}</Text>}
          {rows.map((x) => <Item key={x.id} title={x.name} sub={`${t(`f.${x.format}`)} · ${t(`st.${x.status}`)} · ${t(x.mode === "team" ? "tt.team" : "tt.solo")} · ${x.players}/${x.max_players}`} onPress={() => push({ name: "tournament", id: x.id })} />)}
          <View style={s.card}>
            <Text style={s.bold}>{t("newTournament")}</Text>
            <Field label={t("tName")} value={name} onChangeText={setName} maxLength={60} />
            {teamEnabled && <Pills value={mode} onChange={(value) => { setMode(value); setTeam(""); }}
              items={(["solo", "team"] as const).map((value) => ({ id: value, label: t(`tt.${value}`) }))} />}
            {teamEnabled && mode === "team" && <TeamPicker team={team} onSelect={setTeam} />}
            <Text style={s.muted}>{t(teamEnabled && mode === "team" ? "tt.maxTeams" : "maxPlayers")}</Text>
            <Pills value={size} onChange={setSize} items={["4", "8", "16", "32", "64"].filter((value) => format !== "groups" || value !== "4").map((v) => ({ id: v, label: v }))} />
            <Pills value={format} onChange={(value) => { setFormat(value); if (value === "groups" && size === "4") setSize("8"); }} items={(["single", "double", "groups"] as const).map((v) => ({ id: v, label: t(`f.${v}`) }))} />
            <Button title={t("create")} disabled={act.busy || name.trim().length < 3 || (teamEnabled && mode === "team" && !team)}
              onPress={() => act.run(() => api.call("/tournaments", {
                name: name.trim(), max_players: Number(size), format,
                ...(teamEnabled && mode === "team" ? { mode, team_id: Number(team) } : {}),
              }), () => { setName(""); reload(); })} />
            {act.note}
          </View>
        </>
      )}
    </Page>
  );
}

function ScoreEditor({ fixture, tournament, busy, onSubmit }: {
  fixture: TFixture; tournament: TDetail; busy: boolean;
  onSubmit: (score: { score_a: number; score_b: number; resolve?: true }) => void;
}) {
  const { t } = useApp();
  const { report, resolve } = tournamentScoreActions(fixture, tournament.mode, tournament.status === "running", tournament.is_owner);
  const [open, setOpen] = useState(false);
  const [a, setA] = useState(fixture.score_a == null ? "" : String(fixture.score_a));
  const [b, setB] = useState(fixture.score_b == null ? "" : String(fixture.score_b));
  const score = parseTournamentScore(a, b);
  const result = fixture.score_a != null && fixture.score_b != null
    ? { a: fixture.score_a, b: fixture.score_b } : null;
  return <>
    {result && <Text style={s.bold}>{t(fixture.score_status === "final" ? "tt.finalScore" : "tt.reportedScore", result)}</Text>}
    {fixture.counter_a != null && fixture.counter_b != null && (
      <Text style={s.muted}>{t("tt.counterScore", { a: fixture.counter_a, b: fixture.counter_b })}</Text>
    )}
    {fixture.score_status === "pending" && (
      <Text style={s.muted}>{t(report ? "tt.opponentReported" : "tt.awaiting")}</Text>
    )}
    {fixture.score_status === "disputed" && <Text style={s.muted}>{t("tt.disputed")}</Text>}
    {(report || resolve) && fixture.a && fixture.b && (open ? (
      <View style={{ gap: 8 }}>
        <View style={{ flexDirection: "row", gap: 8 }}>
          {[
            { side: "A", name: fixture.a.name, value: a, onChangeText: setA },
            { side: "B", name: fixture.b.name, value: b, onChangeText: setB },
          ].map(({ side, name, value, onChangeText }) => {
            const label = t("tt.scoreFor", { side, name });
            return (
              <View key={side} style={{ flex: 1, minWidth: 0, gap: 4 }}>
                <Text style={s.muted}>{label}</Text>
                <Field label={label} placeholder="" value={value} onChangeText={onChangeText}
                  keyboardType="number-pad" maxLength={2} editable={!busy} />
              </View>
            );
          })}
        </View>
        <Text style={s.muted}>{t("tt.scoreRange")}</Text>
        {report && <Button title={t("tt.report")} disabled={busy || !score} onPress={() => { if (score) onSubmit(score); }} />}
        {resolve && <Button title={t("tt.resolve")} quiet={report} disabled={busy || !score} onPress={() => {
          if (score) confirm(t("tt.finalize", { a: score.score_a, b: score.score_b }), t("tt.resolve"), t("cancel"),
            () => onSubmit({ ...score, resolve: true }));
        }} />}
        <Button title={t("close")} quiet disabled={busy} onPress={() => setOpen(false)} />
      </View>
    ) : <Button title={t(report ? "tt.report" : "tt.resolve")} quiet disabled={busy} onPress={() => setOpen(true)} />)}
  </>;
}

export function Tournament({ id }: { id: number }) {
  const { api, me } = useApp();
  return <TournamentDetail key={JSON.stringify([api.base, me.id, id])} id={id} />;
}

function TournamentDetail({ id }: { id: number }) {
  const { api, t } = useApp();
  const act = useAction();
  const [team, setTeam] = useState("");
  const [errorFixture, setErrorFixture] = useState<number | null>(null);
  const pending = useRef(false);
  const change = (action: () => Promise<unknown>, onSuccess: () => void, fixtureId: number | null = null) => {
    if (pending.current) return;
    pending.current = true;
    setErrorFixture(fixtureId);
    act.run(async () => {
      try {
        await action();
      } finally {
        pending.current = false;
      }
    }, onSuccess);
  };
  return (
    <Page get={() => api.call<TDetail>(`/tournaments/${id}`)} deps={[api, id]}>
      {(d, reload) => {
        const url = `/tournaments/${id}`;
        const win = (f: TFixture, player: { id: number; name: string }) => confirm(t("pick", { name: player.name }), t("accept"), t("cancel"),
          () => change(() => api.call(`${url}/fixtures/${f.id}/result`, { winner: player.id }), reload));
        return (
          <>
            <Head title={d.name} />
            <Text style={s.muted}>{t(`f.${d.format}`)} · {t(`st.${d.status}`)} · {t(d.mode === "team" ? "tt.teamsCount" : "players", { n: d.players, m: d.max_players })}</Text>
            {!!d.champion && <View style={s.card}><Text style={[s.bold, { color: c.warning }]}>{t("champion", { name: d.champion })}</Text></View>}
            {d.status === "open" && (
              <>
                {d.mode === "team" && !d.joined && <TeamPicker team={team} onSelect={setTeam} />}
                <Button title={t(d.joined ? "leaveT" : "join")} quiet={d.joined}
                  disabled={act.busy || (!d.joined && d.mode === "team" && !team)}
                  onPress={() => change(() => api.call(`${url}/join`,
                    !d.joined && d.mode === "team" ? { team_id: Number(team) } : undefined, d.joined ? "DELETE" : "POST"),
                  () => { setTeam(""); reload(); })} />
                {d.is_owner && <Button title={t("start")} disabled={act.busy} onPress={() => change(() => api.call(`${url}/start`, undefined, "POST"), reload)} />}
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
                        {!act.busy && tournamentScoreActions(f, d.mode, d.status === "running", d.is_owner).legacy && p && <Link title={t("pick", { name: p.name })} onPress={() => win(f, p)} />}
                      </View>
                    ))}
                    <ScoreEditor key={`${f.score_status}:${f.reported_by}:${f.score_a}:${f.score_b}`}
                      fixture={f} tournament={d} busy={act.busy}
                      onSubmit={(score) => change(() => api.call(`${url}/fixtures/${f.id}/result`, score), reload, f.id)} />
                    {tournamentScoreActions(f, d.mode, d.status === "running", d.is_owner).clear && (
                      <Button title={t("tt.clearReports")} quiet disabled={act.busy} onPress={() => {
                        confirm(t("tt.confirmClear"), t("tt.clearReports"), t("cancel"),
                          () => change(() => api.call(tournamentResultPath(id, f.id, "clear"), undefined, "DELETE"), reload, f.id));
                      }} />
                    )}
                    {errorFixture === f.id && act.note}
                    {!act.busy && d.is_owner && f.winner !== null && d.status !== "cancelled" && <Link danger title={t("undo")} onPress={() => confirm(t("sure"), t("undo"), t("cancel"), () => change(() => api.call(tournamentResultPath(id, f.id, "undo"), undefined, "DELETE"), reload))} />}
                  </View>
                )))}
              </View>
            ))}
            {errorFixture === null && act.note}
            {d.is_owner && (d.status === "open" || d.status === "running") && <Button quiet title={t("cancelT")} disabled={act.busy} onPress={() => confirm(t("sure"), t("cancelT"), t("cancel"), () => change(() => api.call(`${url}/cancel`, undefined, "POST"), reload))} />}
          </>
        );
      }}
    </Page>
  );
}
