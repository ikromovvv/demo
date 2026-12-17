import { useEffect, useRef, useState } from "react";
import { Text, View } from "react-native";
import type { TeamAnalytics, TeamDetail, TeamRow } from "../api";
import { show } from "../logic";
import {
  comparisonDate, comparisonDays, comparisonLabels, comparisonPath, otherComparisonTeams, playerComparisonOptions, teamPermissionDenied, validComparison,
  type ComparisonDays, type ComparisonKind, type ComparisonSide, type TeamComparisonResult,
} from "../teamComparison";
import { Button, Pills, s, useApp } from "../ui";

const copy = {
  en: {
    title: "Compare", players: "Players", teams: "Teams", first: "First player", second: "Second player", other: "Other team", clear: "Clear selection",
    emptyPlayers: "At least two players must share their stats with you.", emptyTeams: "You need owner or coach access to another team.",
    noAnalytics: "Couldn’t load the players’ sharing settings.",
    days: (n: number) => `${n} days`, compare: "Compare stats", busy: "Comparing…", loadingTeams: "Loading teams…",
    failure: "Couldn’t load this comparison. Try again.", noMatches: "No shared matches in this window.",
    period: (start: string, end: string) => `${start} to ${end} (UTC)`, formula: "Rating formula", matches: "Matches",
    contributors: "Contributing players", missing: "A dash means the metric is unavailable.",
  },
  uz: {
    title: "Taqqoslash", players: "Oʻyinchilar", teams: "Jamoalar", first: "Birinchi oʻyinchi", second: "Ikkinchi oʻyinchi", other: "Ikkinchi jamoa", clear: "Tanlovni bekor qilish",
    emptyPlayers: "Kamida ikki oʻyinchi statistikasini siz bilan ulashishi kerak.", emptyTeams: "Boshqa jamoada egasi yoki murabbiyi boʻlishingiz kerak.",
    noAnalytics: "Oʻyinchilarning ulashish sozlamalarini yuklab boʻlmadi.",
    days: (n: number) => `${n} kun`, compare: "Statistikani taqqoslash", busy: "Taqqoslanmoqda…", loadingTeams: "Jamoalar yuklanmoqda…",
    failure: "Taqqoslashni yuklab boʻlmadi. Qayta urinib koʻring.", noMatches: "Bu davrda ulashilgan matchlar yoʻq.",
    period: (start: string, end: string) => `${start} dan ${end} gacha (UTC)`, formula: "Reyting formulasi", matches: "Matchlar",
    contributors: "Statistikasi hisoblangan oʻyinchilar", missing: "Chiziqcha bu koʻrsatkich mavjud emasligini bildiradi.",
  },
  es: {
    title: "Comparar", players: "Jugadores", teams: "Equipos", first: "Primer jugador", second: "Segundo jugador", other: "Otro equipo", clear: "Borrar selección",
    emptyPlayers: "Al menos dos jugadores deben compartir sus estadísticas contigo.", emptyTeams: "Debes ser propietario o entrenador de otro equipo.",
    noAnalytics: "No se pudo cargar la configuración para compartir estadísticas de los jugadores.",
    days: (n: number) => `Días: ${n}`, compare: "Comparar estadísticas", busy: "Comparando…", loadingTeams: "Cargando equipos…",
    failure: "No se pudo cargar la comparación. Vuelve a intentarlo.", noMatches: "No hay partidas compartidas en este período.",
    period: (start: string, end: string) => `${start} – ${end} (UTC)`, formula: "Fórmula de valoración", matches: "Partidas",
    contributors: "Jugadores que aportaron datos", missing: "Las métricas no disponibles se muestran con un guion.",
  },
  tr: {
    title: "Karşılaştır", players: "Oyuncular", teams: "Takımlar", first: "Birinci oyuncu", second: "İkinci oyuncu", other: "Diğer takım", clear: "Seçimi temizle",
    emptyPlayers: "En az iki oyuncunun istatistiklerini sizinle paylaşması gerekir.", emptyTeams: "Başka bir takımda sahip veya koç rolünüz olmalıdır.",
    noAnalytics: "Oyuncuların paylaşım ayarları yüklenemedi.",
    days: (n: number) => `${n} gün`, compare: "İstatistikleri karşılaştır", busy: "Karşılaştırılıyor…", loadingTeams: "Takımlar yükleniyor…",
    failure: "Karşılaştırma yüklenemedi. Tekrar deneyin.", noMatches: "Bu dönemde paylaşılan maç yok.",
    period: (start: string, end: string) => `${start} – ${end} (UTC)`, formula: "Puan formülü", matches: "Maçlar",
    contributors: "Katkıda bulunan oyuncular", missing: "Kullanılamayan ölçümler kısa çizgiyle gösterilir.",
  },
  ru: {
    title: "Сравнение", players: "Игроки", teams: "Команды", first: "Первый игрок", second: "Второй игрок", other: "Другая команда", clear: "Сбросить выбор",
    emptyPlayers: "Как минимум два игрока должны открыть вам доступ к своей статистике.", emptyTeams: "Нужно быть владельцем или тренером другой команды.",
    noAnalytics: "Не удалось загрузить настройки доступа к статистике игроков.",
    days: (n: number) => `${n} дн.`, compare: "Сравнить статистику", busy: "Сравнение…", loadingTeams: "Загрузка команд…",
    failure: "Не удалось загрузить сравнение. Повторите попытку.", noMatches: "За этот период нет матчей с доступной статистикой.",
    period: (start: string, end: string) => `С ${start} по ${end} (UTC)`, formula: "Формула рейтинга", matches: "Матчи",
    contributors: "Игроки в расчёте", missing: "Тире означает, что показатель недоступен.",
  },
  pt: {
    title: "Comparar", players: "Jogadores", teams: "Equipes", first: "Primeiro jogador", second: "Segundo jogador", other: "Outra equipe", clear: "Limpar seleção",
    emptyPlayers: "Pelo menos dois jogadores precisam compartilhar as estatísticas com você.", emptyTeams: "Você precisa ser proprietário ou treinador de outra equipe.",
    noAnalytics: "Não foi possível carregar as preferências de compartilhamento de estatísticas dos jogadores.",
    days: (n: number) => `Dias: ${n}`, compare: "Comparar estatísticas", busy: "Comparando…", loadingTeams: "Carregando equipes…",
    failure: "Não foi possível carregar a comparação. Tente novamente.", noMatches: "Nenhuma partida compartilhada neste período.",
    period: (start: string, end: string) => `${start} – ${end} (UTC)`, formula: "Fórmula da avaliação", matches: "Partidas",
    contributors: "Jogadores com dados", missing: "Métricas indisponíveis aparecem como um traço.",
  },
  de: {
    title: "Vergleichen", players: "Spieler", teams: "Teams", first: "Erster Spieler", second: "Zweiter Spieler", other: "Anderes Team", clear: "Auswahl aufheben",
    emptyPlayers: "Mindestens zwei Spieler müssen ihre Statistiken mit dir teilen.", emptyTeams: "Du musst ein weiteres Team besitzen oder trainieren.",
    noAnalytics: "Die Freigabeeinstellungen der Spielerstatistiken konnten nicht geladen werden.",
    days: (n: number) => `Tage: ${n}`, compare: "Statistiken vergleichen", busy: "Vergleich läuft…", loadingTeams: "Teams werden geladen…",
    failure: "Der Vergleich konnte nicht geladen werden. Versuch es erneut.", noMatches: "Keine freigegebenen Matches in diesem Zeitraum.",
    period: (start: string, end: string) => `${start} – ${end} (UTC)`, formula: "Rating-Formel", matches: "Matches",
    contributors: "Spieler mit Daten", missing: "Für fehlende Kennzahlen wird ein Strich angezeigt.",
  },
  fr: {
    title: "Comparer", players: "Joueurs", teams: "Équipes", first: "Premier joueur", second: "Deuxième joueur", other: "Autre équipe", clear: "Effacer la sélection",
    emptyPlayers: "Au moins deux joueurs doivent partager leurs statistiques avec vous.", emptyTeams: "Vous devez posséder ou entraîner une autre équipe.",
    noAnalytics: "Impossible de charger les paramètres de partage des statistiques des joueurs.",
    days: (n: number) => `Jours : ${n}`, compare: "Comparer les statistiques", busy: "Comparaison…", loadingTeams: "Chargement des équipes…",
    failure: "Impossible de charger la comparaison. Réessayez.", noMatches: "Aucune partie partagée sur cette période.",
    period: (start: string, end: string) => `Du ${start} au ${end} (UTC)`, formula: "Formule de la note", matches: "Parties",
    contributors: "Joueurs pris en compte", missing: "Un tiret indique une statistique indisponible.",
  },
};

type CompareState = { key: string; status: "loading" | "failure" } | { key: string; status: "ready"; data: TeamComparisonResult };
type TeamOptions = { status: "ready"; teams: TeamRow[] } | { status: "loading" | "failure" };

export function TeamComparison({ team, stats, refreshTeam }: { team: TeamDetail; stats: TeamAnalytics | null; refreshTeam: () => void }) {
  const { api, lang, t } = useApp();
  const labels = copy[lang];
  const [kind, setKind] = useState<ComparisonKind>("players");
  const [days, setDays] = useState<ComparisonDays>(30);
  const [left, setLeft] = useState("");
  const [right, setRight] = useState("");
  const [otherTeam, setOtherTeam] = useState("");
  const [teams, setTeams] = useState<TeamOptions>({ status: "loading" });
  const [listRefresh, setListRefresh] = useState(0);
  const [result, setResult] = useState<CompareState | null>(null);
  const pending = useRef<AbortController | null>(null);

  const eligible = playerComparisonOptions(team, stats);
  const teamOptions = teams.status === "ready" ? otherComparisonTeams(teams.teams, team.id) : [];
  const selectedPlayer = (id: string) => eligible.find(({ user_id }) => String(user_id) === id)?.user_id ?? null;
  const selectedTeam = teamOptions.find(({ id }) => String(id) === otherTeam)?.id ?? null;
  const leftId = kind === "players" ? selectedPlayer(left) : team.id;
  const rightId = kind === "players" ? selectedPlayer(right) : selectedTeam;
  const url = comparisonPath(team.id, kind, leftId, rightId, days);
  // Sharing changes can invalidate a team aggregate even when both selected sides stay the same.
  const scope = eligible.map((member) => member.user_id).join(",");
  const comparisonKey = url && `${url}|${scope}`;
  const visible = result?.key === comparisonKey ? result : null;

  function clearResult() {
    pending.current?.abort();
    pending.current = null;
    setResult(null);
  }

  useEffect(() => {
    clearResult();
    return () => pending.current?.abort();
  }, [api, comparisonKey]);

  useEffect(() => {
    if (kind !== "teams") return;
    const controller = new AbortController();
    setTeams({ status: "loading" });
    api.call<{ results: TeamRow[] }>("/auth/teams", undefined, "GET", controller.signal)
      .then(({ results }) => { if (!controller.signal.aborted) setTeams({ status: "ready", teams: results }); })
      .catch(() => { if (!controller.signal.aborted) setTeams({ status: "failure" }); });
    return () => controller.abort();
  }, [api, kind, listRefresh]);

  async function compare() {
    if (!url || !comparisonKey || leftId === null || rightId === null || pending.current) return;
    const request = new AbortController();
    pending.current = request;
    setResult({ key: comparisonKey, status: "loading" });
    try {
      const data = await api.call<TeamComparisonResult>(url, undefined, "GET", request.signal);
      if (!validComparison(data, kind, days, leftId, rightId)) throw new Error("Invalid comparison response");
      if (!request.signal.aborted) setResult({ key: comparisonKey, status: "ready", data });
    } catch (error) {
      if (!request.signal.aborted) {
        if (teamPermissionDenied(error)) {
          clearResult();
          refreshTeam();
        } else {
          setResult({ key: comparisonKey, status: "failure" });
        }
      }
    } finally {
      if (pending.current === request) pending.current = null;
    }
  }

  const playerPills = comparisonLabels(eligible.map(({ user_id, name }) => ({ id: user_id, name })));
  const teamPills = comparisonLabels(teamOptions.map(({ id, tag, name }) => ({ id, name: `[${tag}] ${name}` })));
  const choice = (label: string, items: { id: string; label: string }[], value: string, select: (v: string) => void) => (
    <View style={{ gap: 6 }}>
      <Text style={s.bold} accessibilityRole="header">{label}</Text>
      <Pills items={value ? [...items, { id: "", label: labels.clear }] : items} value={value}
        onChange={(id) => { if (id !== value) { clearResult(); select(id); } }} />
    </View>
  );

  return (
    <View style={s.card}>
      <Text style={s.h2} accessibilityRole="header">{labels.title}</Text>
      <Pills<ComparisonKind> items={[{ id: "players", label: labels.players }, { id: "teams", label: labels.teams }]}
        value={kind} onChange={(id) => {
          if (id === kind) return;
          clearResult();
          setTeams({ status: "loading" });
          setKind(id);
        }} />
      {kind === "players" && (stats === null ? <>
        <Text style={s.error} accessibilityRole="alert">{labels.noAnalytics}</Text>
        <Button quiet title={t("retry")} onPress={refreshTeam} />
      </> : eligible.length < 2 ? <Text style={s.muted}>{labels.emptyPlayers}</Text> : <>
        {choice(labels.first, playerPills.filter(({ id }) => id !== right), left, setLeft)}
        {choice(labels.second, playerPills.filter(({ id }) => id !== left), right, setRight)}
      </>)}
      {kind === "teams" && (teams.status === "loading" ? <Text accessibilityLiveRegion="polite" style={s.muted}>{labels.loadingTeams}</Text>
        : teams.status === "failure" ? <Button quiet title={t("retry")} onPress={() => setListRefresh((count) => count + 1)} />
        : teamOptions.length === 0 ? <Text style={s.muted}>{labels.emptyTeams}</Text>
        : choice(labels.other, teamPills, otherTeam, setOtherTeam))}
      <Pills items={comparisonDays.map((d) => ({ id: String(d), label: labels.days(d) }))} value={String(days)}
        onChange={(id) => {
          const next = comparisonDays.find((d) => String(d) === id);
          if (next !== undefined && next !== days) { clearResult(); setDays(next); }
        }} />
      <Button title={visible?.status === "loading" ? labels.busy : labels.compare}
        disabled={!url || visible?.status === "loading"} onPress={() => void compare()} />
      {visible?.status === "failure" && <Text accessibilityRole="alert" style={s.error}>{labels.failure}</Text>}
      {visible?.status === "ready" && <ComparisonTable data={visible.data} />}
    </View>
  );
}

function ComparisonTable({ data }: { data: TeamComparisonResult }) {
  const { lang, t } = useApp();
  const labels = copy[lang];
  const sideLabels = comparisonLabels([data.left, data.right]).map(({ label }) => label);
  const day = (date: string) => comparisonDate(date, lang);
  const metrics: { field: keyof Pick<ComparisonSide, "kd" | "adr" | "rating" | "kast_pct" | "hs_pct">; title: string; digits: number }[] = [
    { field: "rating", title: t("rating"), digits: 2 }, { field: "kd", title: "K/D", digits: 2 },
    { field: "adr", title: "ADR", digits: 1 }, { field: "kast_pct", title: "KAST %", digits: 1 },
    { field: "hs_pct", title: "HS %", digits: 1 },
  ];
  const columns = (title: string, left: string, right: string, header = false) => (
    <View style={{ flexDirection: "row", gap: 8 }}>
      <Text style={[s.muted, { flex: 1.2 }]}>{title}</Text>
      {[left, right].map((value, index) => (
        <Text key={index} style={[header ? s.bold : s.mono, { flex: 1, textAlign: "right" }]}
          accessibilityLabel={header ? undefined : `${sideLabels[index]}, ${title}, ${value}`}>{value}</Text>
      ))}
    </View>
  );
  return (
    <View style={{ gap: 8 }} accessibilityLiveRegion="polite">
      <Text style={s.muted}>{labels.period(day(data.start), day(data.end))} · {labels.formula} {data.formula === "hltv_1_0" ? "HLTV 1.0" : data.formula}</Text>
      {columns("", sideLabels[0], sideLabels[1], true)}
      {columns(labels.matches, String(data.left.matches), String(data.right.matches))}
      {columns(labels.contributors, String(data.left.players), String(data.right.players))}
      {data.left.matches + data.right.matches === 0
        ? <Text style={s.muted}>{labels.noMatches}</Text>
        : <>
          {metrics.map(({ title, field, digits }) => (
            <View key={field}>{columns(title, show(data.left[field], digits), show(data.right[field], digits))}</View>
          ))}
          <Text style={s.muted}>{labels.missing}</Text>
        </>}
    </View>
  );
}
