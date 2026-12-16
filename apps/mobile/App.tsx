import { Inter_400Regular, Inter_500Medium, Inter_600SemiBold, Inter_700Bold, Inter_800ExtraBold } from "@expo-google-fonts/inter";
import { JetBrainsMono_500Medium, JetBrainsMono_700Bold } from "@expo-google-fonts/jetbrains-mono";
import { useFonts } from "expo-font";
import { LinearGradient } from "expo-linear-gradient";
import { StatusBar } from "expo-status-bar";
import { BarChart3, Bell, Clapperboard, LayoutDashboard, LogOut, Swords, Trophy } from "lucide-react-native";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ActivityIndicator, BackHandler, Modal, Pressable, Text, View } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { Api, ApiError, type Me } from "./src/api";
import { translate, type Lang } from "./src/i18n";
import { Alerts } from "./src/screens/Alerts";
import { Analytics } from "./src/screens/Analytics";
import { Dashboard } from "./src/screens/Dashboard";
import { Highlights } from "./src/screens/Highlights";
import { Leaderboard } from "./src/screens/Leaderboard";
import { Login } from "./src/screens/Login";
import { Match } from "./src/screens/Match";
import { Matches } from "./src/screens/Matches";
import { drop, load, save } from "./src/store";
import { Button, c, Ctx, F, LogoMark, s } from "./src/ui";

const DEFAULT_SERVER = process.env.EXPO_PUBLIC_API_URL ?? "";
type Tab = "dashboard" | "matches" | "highlights" | "analytics" | "leaderboard" | "alerts";
const TABS = [["dashboard", LayoutDashboard], ["matches", Swords], ["highlights", Clapperboard], ["analytics", BarChart3], ["leaderboard", Trophy]] as const;

export default function App() {
  const [fonts, fontError] = useFonts({ Inter_400Regular, Inter_500Medium, Inter_600SemiBold, Inter_700Bold, Inter_800ExtraBold, JetBrainsMono_500Medium, JetBrainsMono_700Bold });
  const [menu, setMenu] = useState(false);
  const [unread, setUnread] = useState(0);
  const [ready, setReady] = useState(false);
  const [lang, setLangState] = useState<Lang>("uz");
  const [server, setServer] = useState(DEFAULT_SERVER);
  const [api, setApi] = useState<Api | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [offline, setOffline] = useState(false);
  const [tab, setTab] = useState<Tab>("dashboard");
  const [matchId, setMatchId] = useState<number | null>(null);
  const t = useMemo(() => translate(lang), [lang]);
  const setLang = (l: Lang) => { setLangState(l); void save("lang", l); };

  const forget = useCallback(() => { void drop("token"); setApi(null); setMe(null); setMatchId(null); setTab("dashboard"); setOffline(false); setMenu(false); setUnread(0); }, []);

  const start = useCallback((base: string, token: string) => {
    const next = new Api(base, token);
    next.onExpired = forget;
    setApi(next);
    setOffline(false);
    next.me().then(setMe).catch((e) => { if (!(e instanceof ApiError && e.status === 401)) setOffline(true); });
  }, [forget]);

  useEffect(() => {
    (async () => {
      const [token, base, l] = await Promise.all([load("token"), load("server"), load("lang")]);
      if (l === "uz" || l === "en") setLangState(l);
      if (base) setServer(base);
      if (token && base) start(base, token);
      setReady(true);
    })().catch(() => setReady(true));
  }, [start]);

  useEffect(() => { // Android back button: leave the match before leaving the app
    const sub = BackHandler.addEventListener("hardwareBackPress", () => (matchId !== null ? (setMatchId(null), true) : false));
    return () => sub.remove();
  }, [matchId]);

  useEffect(() => { // the bell badge; refreshed whenever the person moves between screens
    api?.notifications().then((r) => setUnread(r.unread)).catch(() => {});
  }, [api, tab, matchId]);

  const signedIn = (base: string, token: string) => { setServer(base); void save("server", base); void save("token", token); start(base, token); };
  const signOut = () => { api?.logout().catch(() => {}); forget(); }; // forget locally even if the server cannot be told

  let body;
  if (!ready || (!fonts && !fontError)) body = <View style={s.center}><ActivityIndicator color={c.primary} /></View>;
  else if (!api) body = <Login t={t} lang={lang} setLang={setLang} server={server} onSignedIn={signedIn} />;
  else if (!me) {
    body = (
      <View style={s.center}>
        {offline ? <><Text style={s.error}>{t("offline")}</Text><Button title={t("retry")} onPress={() => start(api.base, api.token!)} /><Button quiet title={t("signOut")} onPress={signOut} /></>
          : <ActivityIndicator color={c.primary} />}
      </View>
    );
  } else {
    const name = me.faceit_nickname || me.username;
    body = (
      <Ctx.Provider value={{ api, me, t, openMatch: setMatchId }}>
        <View style={[s.row, { paddingHorizontal: 16, paddingVertical: 10, borderBottomWidth: 1, borderColor: c.line }]}>
          <Pressable accessibilityRole="button" accessibilityLabel="DemoLens" onPress={() => { setTab("dashboard"); setMatchId(null); }} style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
            <LogoMark size={28} /><Text style={{ color: c.ink, fontFamily: F.b, fontSize: 18 }}>DemoLens</Text>
          </Pressable>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
            <Pressable accessibilityRole="button" onPress={() => setLang(lang === "uz" ? "en" : "uz")} style={{ borderWidth: 1, borderColor: c.line, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 6 }}>
              <Text style={{ color: c.muted, fontFamily: F.s, fontSize: 12 }}>{lang === "uz" ? "EN" : "UZ"}</Text>
            </Pressable>
            <Pressable accessibilityRole="button" accessibilityLabel={t("alerts")} onPress={() => { setTab("alerts"); setMatchId(null); }} hitSlop={8}>
              <Bell size={22} color={tab === "alerts" ? c.primary : c.ink} />
              {unread > 0 && <View style={{ position: "absolute", right: -5, top: -5, backgroundColor: c.error, borderRadius: 8, minWidth: 16, alignItems: "center" }}><Text style={{ color: "#fff", fontFamily: F.b, fontSize: 10 }}>{unread > 9 ? "9+" : unread}</Text></View>}
            </Pressable>
            <Pressable accessibilityRole="button" accessibilityLabel={name} onPress={() => setMenu(true)}>
              <LinearGradient colors={[c.cyan, c.primary]} style={{ width: 34, height: 34, borderRadius: 17, alignItems: "center", justifyContent: "center" }}>
                <Text style={{ color: c.bg, fontFamily: F.b, fontSize: 12 }}>{name.slice(0, 2).toUpperCase()}</Text>
              </LinearGradient>
            </Pressable>
          </View>
        </View>
        <View style={{ flex: 1 }}>
          {matchId !== null ? <Match id={matchId} back={() => setMatchId(null)} />
            : tab === "dashboard" ? <Dashboard /> : tab === "matches" ? <Matches /> : tab === "highlights" ? <Highlights />
            : tab === "analytics" ? <Analytics /> : tab === "leaderboard" ? <Leaderboard /> : <Alerts />}
        </View>
        <View accessibilityRole="tablist" style={{ flexDirection: "row", borderTopWidth: 1, borderColor: c.line, backgroundColor: c.bar }}>
          {TABS.map(([k, Icon]) => (
            <Pressable key={k} accessibilityRole="tab" accessibilityState={{ selected: tab === k }} onPress={() => { setTab(k); setMatchId(null); }}
              style={{ flex: 1, alignItems: "center", paddingVertical: 9, gap: 3 }}>
              <Icon size={20} color={tab === k ? c.primary : c.muted} />
              <Text numberOfLines={1} style={{ color: tab === k ? c.primary : c.muted, fontFamily: tab === k ? F.s : F.r, fontSize: 10 }}>{t(k)}</Text>
            </Pressable>
          ))}
        </View>
        <Modal visible={menu} transparent animationType="fade" onRequestClose={() => setMenu(false)}>
          <Pressable accessibilityLabel={t("close")} onPress={() => setMenu(false)} style={{ flex: 1, backgroundColor: "rgba(0,0,0,0.6)", justifyContent: "flex-end" }}>
            <View style={[s.card, { margin: 12, gap: 12, marginBottom: 32 }]}>
              <Text style={s.h2}>{name}</Text>
              <Button quiet title={t("signOut")} onPress={signOut} icon={<LogOut size={16} color={c.ink} />} />
              <Button title={t("close")} onPress={() => setMenu(false)} />
            </View>
          </Pressable>
        </Modal>
      </Ctx.Provider>
    );
  }
  return (
    <SafeAreaProvider>
      <SafeAreaView style={s.screen}>
        <StatusBar style="light" />
        {body}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
