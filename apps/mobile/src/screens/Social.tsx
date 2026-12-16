/* Friends and teams. */
import { useState } from "react";
import { Text, View } from "react-native";
import type { Friends as FriendsData, Invite, TeamAnalytics, TeamDetail, TeamRow } from "../api";
import { show } from "../logic";
import { confirm, Field, Head, Item, Link, Toggle, useAction } from "../kit";
import { useNav } from "../nav";
import { Button, c, Page, s, Tag, useApp } from "../ui";

export function Friends() {
  const { api, t } = useApp();
  const [name, setName] = useState("");
  const [done, setDone] = useState("");
  const act = useAction();
  return (
    <Page get={() => api.call<FriendsData>("/auth/friends")} deps={[api]}>
      {(d, reload) => (
        <>
          <Head title={t("friends")} />
          <Field label={t("username")} value={name} onChangeText={setName} autoCapitalize="none" />
          <Button title={t("add")} disabled={act.busy || !name.trim()} onPress={() => act.run(() => api.call("/auth/friends/request", { username: name.trim() }), () => { setName(""); setDone(t("sent")); reload(); })} />
          {!!done && <Text style={s.muted}>{done}</Text>}
          {act.note}
          {d.incoming.length > 0 && <Text style={s.h2}>{t("incoming")}</Text>}
          {d.incoming.map((r) => (
            <Item key={r.id} title={r.name} sub={r.username} right={
              <View style={{ flexDirection: "row", gap: 8 }}>
                <Link title={t("accept")} onPress={() => act.run(() => api.call(`/auth/friends/requests/${r.id}`, { accept: true }), reload)} />
                <Link danger title={t("decline")} onPress={() => act.run(() => api.call(`/auth/friends/requests/${r.id}`, { accept: false }), reload)} />
              </View>
            } />
          ))}
          {d.friends.length === 0 && <Text style={s.muted}>{t("noFriends")}</Text>}
          {d.friends.map((f) => (
            <Item key={f.user_id} title={f.name} sub={f.username} right={<Link danger title={t("remove")} onPress={() => confirm(t("sure"), t("remove"), t("cancel"), () => act.run(() => api.call(`/auth/friends/${f.user_id}`, undefined, "DELETE"), reload))} />} />
          ))}
          {d.outgoing.length > 0 && <Text style={s.h2}>{t("outgoing")}</Text>}
          {d.outgoing.map((r) => <Item key={r.id} title={r.username} right={<Link danger title={t("cancel")} onPress={() => act.run(() => api.call(`/auth/friends/${r.user_id}`, undefined, "DELETE"), reload)} />} />)}
        </>
      )}
    </Page>
  );
}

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
          {invites.length > 0 && <Text style={s.h2}>{t("invites")}</Text>}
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

export function Team({ id }: { id: number }) {
  const { api, t } = useApp();
  const { back } = useNav();
  const [name, setName] = useState("");
  const act = useAction();
  return (
    <Page get={async () => ({ team: await api.call<TeamDetail>(`/auth/teams/${id}`), stats: await api.call<TeamAnalytics>(`/auth/teams/${id}/analytics`).catch(() => null) })} deps={[api, id]}>
      {({ team, stats }, reload) => {
        const owner = team.my_role === "owner";
        const member = (userId: number) => `/auth/teams/${id}/members/${userId}`;
        return (
          <>
            <Head title={`[${team.tag}] ${team.name}`} />
            <View style={s.card}><Toggle label={t("share")} value={team.my_share_stats} onChange={(v) => act.run(() => api.call(member(team.my_user_id), { share_stats: v }, "PATCH"), reload)} /></View>
            {stats?.team && <View style={s.card}><Text style={s.bold}>{t("teamAvg")}</Text><Text style={s.mono}>{t("rating")} {show(stats.team.rating, 2)} · K/D {show(stats.team.kd, 2)} · ADR {show(stats.team.adr, 1)}</Text></View>}
            {team.roster.map((r) => {
              const own = stats?.members.find((x) => x.user_id === r.user_id);
              return (
                <View key={r.user_id} style={s.card}>
                  <View style={s.row}>
                    <Text style={s.bold}>{r.name}</Text>
                    <View style={{ flexDirection: "row", gap: 6 }}>{own?.attention && <Tag label={t("attention")} color={c.warning} />}<Tag label={t(`role.${r.role}`)} color={c.primary} /></View>
                  </View>
                  {own && <Text style={[s.mono, { color: c.muted }]}>{own.career ? `${t("rating")} ${show(own.career.rating, 2)} · K/D ${show(own.career.kd, 2)} · ADR ${show(own.career.adr, 1)}` : t("notShared")}</Text>}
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
    </Page>
  );
}
