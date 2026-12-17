import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, AppState, RefreshControl, ScrollView, Text, View } from "react-native";
import { ApiError } from "../api";
import { blockPlayer, FriendsReader, unblockPlayer, type FriendsSnapshot } from "../friendsData";
import { confirm, Field, Head, Item } from "../kit";
import { Button, c, Pills, s, useApp } from "../ui";

const strings = {
  en: {
    activity: "Recent friend activity", activityTab: "Activity", blockedTab: "Blocked", noActivity: "No shared activity yet.", older: "Older activity", recent: "Back to recent activity",
    blocked: "Blocked players", noBlocks: "You haven’t blocked anyone.", block: "Block", unblock: "Unblock",
    blockUsername: "Username to block", blockPrompt: (name: string) => `Block @${name}? This removes your friendship and requests.`,
    activityLabel: (name: string, map: string) => `${name} played on ${map}`,
    failed: "Couldn’t update your friend settings. Check the username and try again.",
  },
  uz: {
    activity: "Doʻstlarning soʻnggi faolligi", activityTab: "Faollik", blockedTab: "Bloklanganlar", noActivity: "Hali ulashilgan faollik yoʻq.", older: "Avvalgi faollik", recent: "Soʻnggi faollikka qaytish",
    blocked: "Bloklangan oʻyinchilar", noBlocks: "Hech kimni bloklamagansiz.", block: "Bloklash", unblock: "Blokdan chiqarish",
    blockUsername: "Bloklanadigan foydalanuvchi nomi",
    blockPrompt: (name: string) => `@${name} bloklansinmi? Doʻstlik va soʻrovlar bekor qilinadi.`,
    activityLabel: (name: string, map: string) => `${name} ${map} xaritasida oʻynadi`,
    failed: "Doʻstlar roʻyxatini yangilab boʻlmadi. Nomni tekshirib, qayta urinib koʻring.",
  },
  es: {
    activity: "Actividad reciente de tus amigos", activityTab: "Actividad", blockedTab: "Bloqueados", noActivity: "Aún no hay actividad compartida.", older: "Actividad anterior", recent: "Volver a la actividad reciente",
    blocked: "Jugadores bloqueados", noBlocks: "Aún no bloqueaste a nadie.", block: "Bloquear", unblock: "Desbloquear",
    blockUsername: "Nombre de usuario para bloquear", blockPrompt: (name: string) => `¿Quieres bloquear a @${name}? Se eliminará la amistad y cualquier solicitud entre ambos.`,
    activityLabel: (name: string, map: string) => `${name} · Jugó en ${map}`,
    failed: "No se pudieron actualizar los ajustes de amigos. Revisa el nombre de usuario y vuelve a intentarlo.",
  },
  tr: {
    activity: "Arkadaşlarınızın son etkinlikleri", activityTab: "Etkinlik", blockedTab: "Engellenenler", noActivity: "Henüz paylaşılan etkinlik yok.", older: "Önceki etkinlikler", recent: "Son etkinliklere dön",
    blocked: "Engellenen oyuncular", noBlocks: "Henüz kimseyi engellemediniz.", block: "Engelle", unblock: "Engeli kaldır",
    blockUsername: "Engellenecek kullanıcı adı", blockPrompt: (name: string) => `@${name} engellensin mi? Arkadaşlık ilişkiniz ve istekleriniz kaldırılır.`,
    activityLabel: (name: string, map: string) => `${name} · ${map} haritasında oynadı`,
    failed: "Arkadaş ayarları güncellenemedi. Kullanıcı adını kontrol edip tekrar deneyin.",
  },
  ru: {
    activity: "Недавняя активность друзей", activityTab: "Активность", blockedTab: "Заблокированные", noActivity: "Друзья пока не делились активностью.", older: "Ранняя активность", recent: "К недавней активности",
    blocked: "Заблокированные игроки", noBlocks: "Вы никого не заблокировали.", block: "Заблокировать", unblock: "Разблокировать",
    blockUsername: "Имя пользователя для блокировки",
    blockPrompt: (name: string) => `Заблокировать @${name}? Пользователь будет удалён из друзей, а запросы отменятся.`,
    activityLabel: (name: string, map: string) => `${name} сыграл(а) на карте ${map}`,
    failed: "Не удалось обновить настройки друзей. Проверьте имя пользователя и повторите попытку.",
  },
  pt: {
    activity: "Atividade recente dos seus amigos", activityTab: "Atividade", blockedTab: "Bloqueados", noActivity: "Ainda não há atividade compartilhada.", older: "Atividade anterior", recent: "Voltar à atividade recente",
    blocked: "Jogadores bloqueados", noBlocks: "Você ainda não bloqueou ninguém.", block: "Bloquear", unblock: "Desbloquear",
    blockUsername: "Nome de usuário para bloquear", blockPrompt: (name: string) => `Bloquear @${name}? A amizade e as solicitações pendentes entre vocês serão removidas.`,
    activityLabel: (name: string, map: string) => `${name} · Jogou em ${map}`,
    failed: "Não foi possível atualizar seus amigos. Confira o nome de usuário e tente novamente.",
  },
  de: {
    activity: "Letzte Aktivitäten deiner Freunde", activityTab: "Aktivitäten", blockedTab: "Blockiert", noActivity: "Noch keine geteilten Aktivitäten.", older: "Ältere Aktivitäten", recent: "Zurück zu den letzten Aktivitäten",
    blocked: "Blockierte Spieler", noBlocks: "Du hast noch niemanden blockiert.", block: "Blockieren", unblock: "Entsperren",
    blockUsername: "Zu blockierender Benutzername", blockPrompt: (name: string) => `@${name} blockieren? Dadurch werden eure Freundschaft und ausstehenden Anfragen entfernt.`,
    activityLabel: (name: string, map: string) => `${name} · Spielte auf ${map}`,
    failed: "Deine Freundesliste konnte nicht aktualisiert werden. Prüfe den Benutzernamen und versuch es erneut.",
  },
  fr: {
    activity: "Activité récente de vos amis", activityTab: "Activité", blockedTab: "Bloqués", noActivity: "Aucune activité partagée pour l’instant.", older: "Activité précédente", recent: "Revenir à l’activité récente",
    blocked: "Joueurs bloqués", noBlocks: "Vous n’avez encore bloqué personne.", block: "Bloquer", unblock: "Débloquer",
    blockUsername: "Nom d’utilisateur à bloquer", blockPrompt: (name: string) => `Bloquer @${name} ? Le blocage supprime votre lien d’amitié et les demandes en attente entre vous.`,
    activityLabel: (name: string, map: string) => `${name} · A joué sur ${map}`,
    failed: "Impossible de mettre à jour vos amis. Vérifiez le nom d’utilisateur et réessayez.",
  },
};

export function Friends() {
  const { api, me } = useApp();
  return <FriendsSession key={`${api.base}:${me.id}`} />;
}

function FriendsSession() {
  const { api, t, lang, regional } = useApp();
  const copy = strings[lang];
  const [reader] = useState(() => new FriendsReader());
  const mutation = useRef<AbortController | null>(null);
  const [snapshot, setSnapshot] = useState<FriendsSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [mutating, setMutating] = useState(false);
  const [actionError, setActionError] = useState(false);
  const [section, setSection] = useState<"friends" | "activity" | "blocked">("friends");
  const [name, setName] = useState("");
  const [blockName, setBlockName] = useState("");

  const refresh = useCallback((before?: number) => {
    if (mutation.current) return;
    setLoading(true);
    setFailed(false);
    setSnapshot(null);
    void reader.read(api, before, (data) => {
      setSnapshot(data);
      setLoading(false);
    }, () => {
      setFailed(true);
      setLoading(false);
    }, section);
  }, [api, reader, section]);

  useEffect(() => {
    refresh();
    const foreground = AppState.addEventListener("change", (state) => {
      if (state === "active") refresh();
    });
    return () => {
      foreground.remove();
      reader.invalidate();
    };
  }, [reader, refresh]);

  useEffect(() => {
    return () => {
      mutation.current?.abort();
      mutation.current = null;
    };
  }, []);

  async function change(action: (signal: AbortSignal) => Promise<unknown>, onSuccess?: () => void) {
    if (mutation.current) return;
    const request = new AbortController();
    mutation.current = request;
    reader.invalidate();
    setMutating(true);
    setActionError(false);
    setSnapshot(null);
    try {
      await action(request.signal);
      if (!request.signal.aborted) onSuccess?.();
    } catch (error) {
      if (!request.signal.aborted && !(error instanceof ApiError && error.status === 401)) setActionError(true);
    } finally {
      if (mutation.current === request) {
        mutation.current = null;
        setMutating(false);
        refresh();
      }
    }
  }

  const post = (url: string, body: unknown, done?: () => void) => void change((signal) => api.call(url, body, "POST", signal), done);
  const remove = (id: number) => void change((signal) => api.call(`/auth/friends/${id}`, undefined, "DELETE", signal));
  const block = (target: string | { username: string; user_id: number }, done?: () => void) =>
    confirm(copy.blockPrompt(typeof target === "string" ? target : target.username), copy.block, t("cancel"),
      () => void change((signal) => blockPlayer(api, target, signal), done));
  const busy = loading || mutating;
  const relationships = snapshot?.relationships;
  const feed = snapshot?.feed;
  return (
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={s.pad}
      refreshControl={<RefreshControl refreshing={loading} onRefresh={() => refresh()} tintColor={c.primary} />}>
      <Head title={t("friends")} />
      {actionError && <Text accessibilityRole="alert" style={s.error}>{copy.failed}</Text>}
      <Pills value={section} onChange={(next) => { if (!mutating && section !== next) { setSnapshot(null); setSection(next); } }} items={[
        { id: "friends", label: t("friends") },
        { id: "activity", label: copy.activityTab },
        { id: "blocked", label: copy.blockedTab },
      ]} />
      {busy && <ActivityIndicator color={c.primary} />}
      {failed && <View style={s.card}><Text accessibilityRole="alert" style={s.error}>{t("offline")}</Text><Button title={t("retry")} quiet onPress={() => refresh()} /></View>}
      {section === "friends" && <>
        <View style={s.card}>
          <Field label={t("username")} value={name} onChangeText={setName} autoCapitalize="none" editable={!busy} />
          <Button title={t("add")} disabled={busy || !name.trim()} onPress={() => post("/auth/friends/request", { username: name.trim() }, () => setName(""))} />
        </View>
        {!!relationships?.incoming.length && <Text accessibilityRole="header" style={s.h2}>{t("incoming")}</Text>}
        {relationships?.incoming.map((r) => (
          <View key={r.id} style={s.card}>
            <Text style={s.bold}>{r.name} · @{r.username}</Text>
            <Button quiet title={t("accept")} onPress={() => post(`/auth/friends/requests/${r.id}`, { accept: true })} />
            <Button quiet title={t("decline")} onPress={() => post(`/auth/friends/requests/${r.id}`, { accept: false })} />
            <Button quiet title={copy.block} onPress={() => block(r)} />
          </View>
        ))}
        {relationships?.friends.length === 0 && <Text style={s.muted}>{t("noFriends")}</Text>}
        {relationships?.friends.map((f) => (
          <View key={f.user_id} style={s.card}>
            <Text style={s.bold}>{f.name} · @{f.username}</Text>
            <Button quiet title={t("remove")} onPress={() => confirm(t("sure"), t("remove"), t("cancel"), () => remove(f.user_id))} />
            <Button quiet title={copy.block} onPress={() => block(f)} />
          </View>
        ))}
        {!!relationships?.outgoing.length && <Text accessibilityRole="header" style={s.h2}>{t("outgoing")}</Text>}
        {relationships?.outgoing.map((r) => (
          <View key={r.id} style={s.card}>
            <Text style={s.bold}>@{r.username}</Text>
            <Button quiet title={t("cancel")} onPress={() => remove(r.user_id)} />
            <Button quiet title={copy.block} onPress={() => block(r)} />
          </View>
        ))}
      </>}
      {section === "activity" && <>
        <Text accessibilityRole="header" style={s.h2}>{copy.activity}</Text>
        {feed?.results.length === 0 && <Text style={s.muted}>{copy.noActivity}</Text>}
        {feed?.results.map((event) => (
          <Item key={`${event.id}:${event.username}`} title={copy.activityLabel(event.name || event.username, event.map_name)}
            sub={regional.dateTime(event.played_at)} />
        ))}
        {feed?.next_before != null && <Button quiet title={copy.older} onPress={() => refresh(feed.next_before ?? undefined)} />}
        {snapshot?.before !== undefined && <Button quiet title={copy.recent} onPress={() => refresh()} />}

      </>}
      {section === "blocked" && <>
        <Text accessibilityRole="header" style={s.h2}>{copy.blocked}</Text>
        <View style={s.card}>
          <Field label={copy.blockUsername} value={blockName} maxLength={150} onChangeText={setBlockName} autoCapitalize="none" editable={!busy} />
          <Button quiet title={copy.block} disabled={busy || !blockName.trim()} onPress={() => block(blockName.trim(), () => setBlockName(""))} />
        </View>
        {snapshot?.blocked?.length === 0 && <Text style={s.muted}>{copy.noBlocks}</Text>}
        {snapshot?.blocked?.map((player) => (
          <View key={player.id} style={s.card}>
            <Text style={s.bold}>{player.name} · @{player.username}</Text>
            <Button quiet title={copy.unblock} onPress={() => void change((signal) => unblockPlayer(api, player.id, signal))} />
          </View>
        ))}
      </>}
    </ScrollView>
  );
}
