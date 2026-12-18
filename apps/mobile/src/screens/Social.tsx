/* Friends and teams. */
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { ActivityIndicator, AppState, RefreshControl, ScrollView, Text, View } from "react-native";
import type { Invite, TeamRow } from "../api";
import { show } from "../logic";
import { canCompareTeams, TeamReader, type TeamLoadProblem, type TeamSnapshot } from "../teamComparison";
import { TeamComparison } from "./TeamComparison";
import { confirm, Field, Head, Item, Link, Toggle, useAction } from "../kit";
import { useNav } from "../nav";
import { Button, c, Page, s, Tag, useApp } from "../ui";

const teamUnavailable = {
  en: "This team is unavailable or you don’t have access.",
  uz: "Bu jamoa mavjud emas yoki uni koʻrishga ruxsatingiz yoʻq.",
  es: "Este equipo no está disponible o no tienes acceso.",
  tr: "Bu takım mevcut değil veya takıma erişiminiz yok.",
  ru: "Команда недоступна или у вас нет к ней доступа.",
  pt: "Esta equipe está indisponível ou você não tem acesso.",
  de: "Dieses Team ist nicht verfügbar oder du hast keinen Zugriff.",
  fr: "Cette équipe est indisponible ou vous n’y avez pas accès.",
};

export { Friends } from "./Friends";

export function Teams() {
  const { api, t } = useApp();
  const { push } = useNav();
  const [name, setName] = useState("");
  const [tag, setTag] = useState("");
  const act = useAction();
  return (
    <Page get={async () => ({ teams: (await api.call<{ results: TeamRow[] }>("/auth/teams")).results, invites: (await api.call<{ results: Invite[] }>("/auth/teams/invites")).results })} deps={[api]}>
      {({ teams, invites }, reload) => (
        <>
          <Head title={t("teams")} />
          {invites.length > 0 && <>
            <Text style={s.h2}>{t("invites")}</Text>
            <Text style={s.muted}>{t("team.shareNote")}</Text>
          </>}
          {invites.map((i) => (
            <Item key={i.id} title={i.team} sub={`${i.from} · ${t(`role.${i.role}`)}`} right={
              <View style={{ flexDirection: "row", gap: 8 }}>
                <Link title={t("accept")} onPress={() => act.run(() => api.call("/auth/teams/invites", { id: i.id, accept: true }), reload)} />
                <Link danger title={t("decline")} onPress={() => act.run(() => api.call("/auth/teams/invites", { id: i.id, accept: false }), reload)} />
              </View>
            } />
          ))}
          {teams.length === 0 && <Text style={s.muted}>{t("noTeams")}</Text>}
          {teams.map((x) => <Item key={x.id} title={`[${x.tag}] ${x.name}`} sub={`${t(`role.${x.role}`)} · ${t("members", { n: x.members })}`} onPress={() => push({ name: "team", id: x.id })} />)}
          <View style={s.card}>
            <Text style={s.bold}>{t("newTeam")}</Text>
            <Field label={t("teamName")} value={name} onChangeText={setName} maxLength={40} />
            <Field label={t("teamTag")} value={tag} onChangeText={setTag} maxLength={5} autoCapitalize="characters" />
            <Button title={t("create")} disabled={act.busy || name.trim().length < 3 || tag.trim().length < 2} onPress={() => act.run(() => api.call("/auth/teams", { name: name.trim(), tag: tag.trim() }), () => { setName(""); setTag(""); reload(); })} />
          </View>
          {act.note}
        </>
      )}
    </Page>
  );
}

function TeamPage({ id, children }: { id: number; children: (data: TeamSnapshot, reload: () => void, revision: number) => ReactNode }) {
  const { api, lang, t } = useApp();
  const [reader] = useState(() => new TeamReader());
  const [data, setData] = useState<TeamSnapshot | null>(null);
  const [error, setError] = useState<TeamLoadProblem | null>(null);
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => {
    setRevision((value) => value + 1);
    setData(null);
    setError(null);
    void reader.read(api, id, setData, setError);
  }, [api, id, reader]);
  useEffect(() => {
    reload();
    const foreground = AppState.addEventListener("change", (state) => {
      if (state === "active") reload();
    });
    return () => {
      foreground.remove();
      reader.invalidate();
    };
  }, [reader, reload]);
  const message = error === "permission" ? teamUnavailable[lang] : t("offline");
  return (
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={s.pad}
      refreshControl={<RefreshControl refreshing={data === null && !error} onRefresh={reload} tintColor={c.primary} />}>
      {data ? children(data, reload, revision) : <>
        <Head title={t("teams")} />
        {error ? <><Text style={s.error} accessibilityRole="alert">{message}</Text><Button quiet title={t("retry")} onPress={reload} /></>
          : <ActivityIndicator color={c.primary} />}
      </>}
    </ScrollView>
  );
}

export function Team({ id }: { id: number }) {
  const { api, me } = useApp();
  return <TeamScreen key={`${api.base}:${me.id}:${id}`} id={id} />;
}

function TeamScreen({ id }: { id: number }) {
  const { api, t } = useApp();
  const { back } = useNav();
  const [name, setName] = useState("");
  const act = useAction();
  return (
    <TeamPage id={id}>
      {({ team, stats }, reload, revision) => {
        const owner = team.my_role === "owner";
        const member = (userId: number) => `/auth/teams/${id}/members/${userId}`;
        return (
          <>
            <Head title={`[${team.tag}] ${team.name}`} />
            <View style={s.card}><Toggle label={t("share")} value={team.my_share_stats} disabled={act.busy} onChange={(v) => act.run(() => api.call(member(team.my_user_id), { share_stats: v }, "PATCH"), reload)} /></View>
            {stats?.team && <View style={s.card}><Text style={s.bold}>{t("teamAvg")}</Text><Text style={s.mono}>{t("rating")} {show(stats.team.rating, 2)} · K/D {show(stats.team.kd, 2)} · ADR {show(stats.team.adr, 1)}</Text></View>}
            {canCompareTeams(team.my_role) && <TeamComparison key={revision} team={team} stats={stats} refreshTeam={reload} />}
            {team.roster.map((r) => {
              const own = stats?.members.find((x) => x.user_id === r.user_id);
              return (
                <View key={r.user_id} style={s.card}>
                  <View style={s.row}>
                    <Text style={s.bold}>{r.name}</Text>
                    <View style={{ flexDirection: "row", gap: 6 }}>{own?.attention && <Tag label={t("attention")} color={c.warning} />}<Tag label={t(`role.${r.role}`)} color={c.primary} /></View>
                  </View>
                  {own && <Text style={[s.mono, { color: c.muted }]}>{own.shared
                    ? `${t("rating")} ${show(own.career?.rating, 2)} · K/D ${show(own.career?.kd, 2)} · ADR ${show(own.career?.adr, 1)}`
                    : t("notShared")}</Text>}
                  {owner && r.user_id !== team.my_user_id && <Link danger title={t("remove")} onPress={() => confirm(t("sure"), t("remove"), t("cancel"), () => act.run(() => api.call(member(r.user_id), undefined, "DELETE"), reload))} />}
                </View>
              );
            })}
            {owner && (
              <View style={s.card}>
                <Field label={t("username")} value={name} onChangeText={setName} autoCapitalize="none" />
                <Button title={t("invite")} disabled={act.busy || !name.trim()} onPress={() => act.run(() => api.call(`/auth/teams/${id}/invite`, { username: name.trim(), role: "member" }), () => { setName(""); reload(); })} />
                {team.invites?.map((i) => <View key={i.id} style={s.row}><Text style={s.muted}>{i.username}</Text><Link danger title={t("cancel")} onPress={() => act.run(() => api.call(`/auth/teams/${id}/invites/${i.id}`, undefined, "DELETE"), reload)} /></View>)}
              </View>
            )}
            {act.note}
            <Button quiet title={t(owner ? "disband" : "leave")} onPress={() => confirm(t("sure"), t(owner ? "disband" : "leave"), t("cancel"),
              () => act.run(() => api.call(owner ? `/auth/teams/${id}` : member(team.my_user_id), undefined, "DELETE"), back))} />
          </>
        );
      }}
    </TeamPage>
  );
}
