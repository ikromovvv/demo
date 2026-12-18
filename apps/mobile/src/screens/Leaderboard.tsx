import { useCallback, useEffect, useMemo, useRef, useState, type ComponentRef } from "react";
import { AccessibilityInfo, ActivityIndicator, AppState, RefreshControl, ScrollView, Text, View } from "react-native";
import type { Leaderboard as BoardData } from "../api";
import { leaderboardExclusions, leaderboardPage, LeaderboardReader, offsetForRank } from "../leaderboardData";
import { show } from "../logic";
import { p } from "../parts";
import { Button, c, F, Glow, s, Tag, useApp } from "../ui";

const copy = {
  en: {
    previous: "Previous page", next: "Next page", jump: "Go to my rank", unranked: "Unranked",
    place: (rank: string) => `Your rank: #${rank}`,
    range: (start: string, end: string, total: string) => `${start}–${end} of ${total} ranked players`,
    unavailable: "Couldn’t load the leaderboard.", loading: "Loading leaderboard…",
    emptyPage: "This page is empty. Refresh to see the latest ranks.",
    noValue: "unavailable",
  },
  uz: {
    previous: "Oldingi sahifa", next: "Keyingi sahifa", jump: "Oʻrnimga oʻtish", unranked: "Reytingda oʻrningiz yoʻq",
    place: (rank: string) => `Reytingdagi oʻrningiz: #${rank}`,
    range: (start: string, end: string, total: string) => `Reytingdagi ${total} oʻyinchidan ${start}–${end}`,
    unavailable: "Reytingni yuklab boʻlmadi.", loading: "Reyting yuklanmoqda…",
    emptyPage: "Bu sahifa boʻsh. Soʻnggi reytingni koʻrish uchun yangilang.",
    noValue: "maʼlumot yoʻq",
  },
  es: {
    previous: "Página anterior", next: "Página siguiente", jump: "Ir a mi puesto", unranked: "Sin clasificar",
    place: (rank: string) => `Tu puesto: #${rank}`,
    range: (start: string, end: string, total: string) => `Jugadores en la clasificación · ${start}–${end} de ${total}`,
    unavailable: "No se pudo cargar la clasificación.", loading: "Cargando clasificación…",
    emptyPage: "Esta página está vacía. Actualízala para ver la clasificación actual.",
    noValue: "no disponible",
  },
  tr: {
    previous: "Önceki sayfa", next: "Sonraki sayfa", jump: "Sıralamadaki yerime git", unranked: "Sıralama dışı",
    place: (rank: string) => `Sıranız #${rank}`,
    range: (start: string, end: string, total: string) => `Sıralamadaki oyuncular · ${start}–${end} / ${total}`,
    unavailable: "Sıralama yüklenemedi.", loading: "Sıralama yükleniyor…",
    emptyPage: "Bu sayfa boş. Güncel sıralamayı görmek için sayfayı yenileyin.",
    noValue: "kullanılamıyor",
  },
  ru: {
    previous: "Предыдущая страница", next: "Следующая страница", jump: "К моему месту", unranked: "Вне рейтинга",
    place: (rank: string) => `Ваше место: №${rank}`,
    range: (start: string, end: string, total: string) => `${start}–${end} из ${total} игроков в рейтинге`,
    unavailable: "Не удалось загрузить таблицу лидеров.", loading: "Загрузка таблицы лидеров…",
    emptyPage: "На этой странице никого нет. Обновите рейтинг.",
    noValue: "недоступно",
  },
  pt: {
    previous: "Página anterior", next: "Próxima página", jump: "Ir para minha posição", unranked: "Sem classificação",
    place: (rank: string) => `Sua posição: nº ${rank}`,
    range: (start: string, end: string, total: string) => `Jogadores no ranking · ${start}–${end} de ${total}`,
    unavailable: "Não foi possível carregar o ranking.", loading: "Carregando ranking…",
    emptyPage: "Esta página está vazia. Atualize para ver o ranking atual.", noValue: "indisponível",
  },
  de: {
    previous: "Vorherige Seite", next: "Nächste Seite", jump: "Zu meinem Rang", unranked: "Ohne Rang",
    place: (rank: string) => `Dein Rang: Nr. ${rank}`,
    range: (start: string, end: string, total: string) => `Spieler in der Rangliste · ${start}–${end} von ${total}`,
    unavailable: "Die Rangliste konnte nicht geladen werden.", loading: "Rangliste wird geladen…",
    emptyPage: "Diese Seite ist leer. Aktualisiere sie, um die aktuelle Rangliste zu sehen.", noValue: "nicht verfügbar",
  },
  fr: {
    previous: "Page précédente", next: "Page suivante", jump: "Aller à ma position", unranked: "Non classé",
    place: (rank: string) => `Votre position : n° ${rank}`,
    range: (start: string, end: string, total: string) => `Joueurs classés · ${start}–${end} sur ${total}`,
    unavailable: "Impossible de charger le classement.", loading: "Chargement du classement…",
    emptyPage: "Cette page est vide. Actualisez-la pour voir le classement actuel.", noValue: "indisponible",
  },
};

type State = { status: "loading" | "error" } | { status: "ready"; data: BoardData; offset: number };

export function Leaderboard() {
  const { api, me } = useApp();
  return <LeaderboardSession key={`${api.base}:${me.id}`} />;
}

function LeaderboardSession() {
  const { api, t, lang, regional } = useApp();
  const labels = copy[lang];
  const token = api.token;
  const scope = useMemo(() => ({ api, token }), [api, token]);
  const [result, setResult] = useState<{ scope: typeof scope; state: State } | null>(null);
  const state: State = result?.scope === scope && api.isCurrentToken(token) ? result.state : { status: "loading" };
  const [reader] = useState(() => new LeaderboardReader());
  const offset = useRef(0);
  const list = useRef<ComponentRef<typeof ScrollView>>(null);
  const myRowY = useRef<number | null>(null);
  const jumpPending = useRef(false);

  const load = useCallback((next: number, scroll = false, jump = false) => {
    if (!api.isCurrentToken(token)) return;
    offset.current = next;
    myRowY.current = null;
    jumpPending.current = jump;
    if (scroll) list.current?.scrollTo({ y: 0, animated: false });
    setResult({ scope, state: { status: "loading" } });
    void reader.read(api, next, (data, actualOffset) => {
      offset.current = actualOffset;
      setResult({ scope, state: { status: "ready", data, offset: actualOffset } });
    }, () => setResult({ scope, state: { status: "error" } }));
  }, [api, reader, scope, token]);

  useEffect(() => {
    load(0);
    const foreground = AppState.addEventListener("change", (appState) => {
      if (appState === "active") load(offset.current);
    });
    return () => {
      foreground.remove();
      reader.invalidate();
    };
  }, [load, reader]);

  const data = state.status === "ready" ? state.data : null;
  const page = state.status === "ready" ? leaderboardPage(state.offset, state.data.total, state.data.results.length) : null;
  const jumpOffset = offsetForRank(data?.me?.rank);
  const number = regional.number;
  const excluded = leaderboardExclusions(data?.me ?? null);
  const exclusionText = excluded && excluded.total > 0
    ? [
      t("lb.left", { n: number(excluded.total) }),
      ...(["unverified", "risk", "flagged"] as const)
        .filter((reason) => excluded[reason] > 0)
        .map((reason) => t(`lb.${reason}`, { n: number(excluded[reason]) })),
    ].join(" · ")
    : null;
  const revealMyRow = (y: number, rank: number) => {
    list.current?.scrollTo({ y, animated: true });
    AccessibilityInfo.announceForAccessibility(labels.place(number(rank)));
  };
  const jumpToRank = () => {
    const rank = data?.me?.rank;
    if (rank == null || jumpOffset === null || state.status !== "ready") return;
    if (jumpOffset !== state.offset) {
      load(jumpOffset, true, true);
    } else if (myRowY.current !== null) {
      revealMyRow(myRowY.current, rank);
    } else {
      jumpPending.current = true;
    }
  };
  const pagination = page && data && data.total > 0 ? (
    <View style={s.card}>
      <Text style={s.muted} accessibilityLiveRegion="polite">
        {page.first ? labels.range(number(page.first), number(page.last), number(data.total)) : labels.emptyPage}
      </Text>
      <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
        <View style={{ flexGrow: 1 }}><Button quiet title={labels.previous} disabled={page.previous === null}
          onPress={() => { if (page.previous !== null) load(page.previous, true); }} /></View>
        <View style={{ flexGrow: 1 }}><Button quiet title={labels.next} disabled={page.next === null}
          onPress={() => { if (page.next !== null) load(page.next, true); }} /></View>
      </View>
    </View>
  ) : null;

  return (
    <ScrollView ref={list} contentContainerStyle={s.pad}
      refreshControl={<RefreshControl refreshing={state.status === "loading"} onRefresh={() => load(offset.current)} tintColor={c.primary} />}>
      <View style={{ gap: 10 }}>
        <Text accessibilityRole="header" style={s.h1}>{t("leaderboard")}</Text>
        {data && <Text style={s.muted}>{t("lbRule", { n: data.min_matches })}</Text>}
        {data?.me && (
          <Glow>
            <Text style={s.bold} accessibilityRole="header">{data.me.rank != null ? labels.place(number(data.me.rank)) : labels.unranked}</Text>
            <Text style={s.muted}>{t("lbCounted", { n: data.me.matches })}</Text>
            {data.me.needs > 0 && <Text style={[s.muted, { color: c.warning }]}>{t("lbNeeds", { n: data.me.needs })}</Text>}
            {exclusionText && <Text style={s.muted}>{exclusionText}</Text>}
            {data.me.public === false && <Text style={s.muted}>{t("lb.private")}</Text>}
            {jumpOffset !== null && <Button quiet title={labels.jump} onPress={jumpToRank} />}
          </Glow>
        )}
        {pagination}
      </View>
      {state.status === "loading" ? (
        <View style={s.card}><ActivityIndicator color={c.primary} /><Text style={s.muted} accessibilityLiveRegion="polite">{labels.loading}</Text></View>
      ) : state.status === "error" ? (
        <View style={s.card}><Text style={s.error} accessibilityRole="alert">{labels.unavailable}</Text>
          <Button quiet title={t("retry")} onPress={() => load(offset.current)} /></View>
      ) : data?.results.length === 0 && (
        <View style={s.card}>
          {data.total === 0 && <Text style={s.muted}>{t("lbEmpty")}</Text>}
          <Button quiet title={t("retry")} onPress={() => load(offset.current)} />
        </View>
      )}
      {data?.results.map((r) => (
        <View key={r.rank} accessible={r.me} accessibilityLabel={r.me
          ? `${labels.place(number(r.rank))}. ${r.user}. ${t("games", { n: r.matches })}. ${t("rating")} ${r.rating === null ? labels.noValue : show(r.rating, 2)}. K/D ${r.kd == null ? labels.noValue : show(r.kd, 2)}. ADR ${r.adr == null ? labels.noValue : show(r.adr, 1)}.`
          : undefined} style={[s.card, p.row, r.me && { backgroundColor: "rgba(133,92,255,0.12)" }]}
          onLayout={r.me && state.status === "ready" ? (event) => {
            if (state.offset !== offset.current) return;
            myRowY.current = event.nativeEvent.layout.y;
            if (jumpPending.current) {
              jumpPending.current = false;
              revealMyRow(myRowY.current, r.rank);
            }
          } : undefined}>
          <Text style={[s.mono, { color: c.muted, minWidth: 30 }]}>#{number(r.rank)}</Text>
          <View style={{ flex: 1, gap: 3 }}>
            <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
              <Text style={[s.bold, { flexShrink: 1 }]}>{r.user}</Text>
              {r.me && <Tag label={t("you")} color={c.cyan} />}
            </View>
            <Text style={[s.mono, { color: c.muted, fontSize: 11 }]}>{t("games", { n: r.matches })} · K/D {show(r.kd, 2)} · ADR {show(r.adr, 1)}</Text>
          </View>
          <Text style={[s.mono, { fontFamily: F.monoB, fontSize: 16 }]}
            accessibilityLabel={`${t("rating")} ${show(r.rating, 2)}`}>{show(r.rating, 2)}</Text>
        </View>
      ))}
      {data && data.results.length > 12 ? pagination : null}
    </ScrollView>
  );
}
