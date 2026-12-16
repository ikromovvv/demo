import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ActivityIndicator, BackHandler, Pressable, Text, View } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { Api, ApiError, type Me } from "./src/api";
import { translate, type Lang } from "./src/i18n";
import { Alerts } from "./src/screens/Alerts";
import { Analytics } from "./src/screens/Analytics";
import { Login } from "./src/screens/Login";
import { Match } from "./src/screens/Match";
import { Matches } from "./src/screens/Matches";
import { drop, load, save } from "./src/store";
import { Button, c, Ctx, s } from "./src/ui";

const DEFAULT_SERVER = process.env.EXPO_PUBLIC_API_URL ?? "";
type Tab = "matches" | "analytics" | "alerts";

export default function App() {
  const [ready, setReady] = useState(false);
  const [lang, setLangState] = useState<Lang>("uz");
  const [server, setServer] = useState(DEFAULT_SERVER);
  const [api, setApi] = useState<Api | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [offline, setOffline] = useState(false);
  const [tab, setTab] = useState<Tab>("matches");
  const [matchId, setMatchId] = useState<number | null>(null);
  const t = useMemo(() => translate(lang), [lang]);
  const setLang = (l: Lang) => { setLangState(l); void save("lang", l); };

  const forget = useCallback(() => { void drop("token"); setApi(null); setMe(null); setMatchId(null); setTab("matches"); setOffline(false); }, []);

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

  const signedIn = (base: string, token: string) => { setServer(base); void save("server", base); void save("token", token); start(base, token); };
  const signOut = () => { api?.logout().catch(() => {}); forget(); }; // forget locally even if the server cannot be told

  let body;
  if (!ready) body = <View style={s.center}><ActivityIndicator color={c.primary} /></View>;
  else if (!api) body = <Login t={t} lang={lang} setLang={setLang} server={server} onSignedIn={signedIn} />;
  else if (!me) {
    body = (
      <View style={s.center}>
        {offline ? <><Text style={s.error}>{t("offline")}</Text><Button title={t("retry")} onPress={() => start(api.base, api.token!)} /><Button quiet title={t("signOut")} onPress={signOut} /></>
          : <ActivityIndicator color={c.primary} />}
      </View>
    );
  } else {
    body = (
      <Ctx.Provider value={{ api, me, t }}>
        <View style={[s.row, { paddingHorizontal: 16, paddingVertical: 8 }]}>
          <Text style={s.title}>{me.username}</Text>
          <View style={{ flexDirection: "row", gap: 8 }}>
            <Button quiet title={lang === "uz" ? "EN" : "UZ"} onPress={() => setLang(lang === "uz" ? "en" : "uz")} />
            <Button quiet title={t("signOut")} onPress={signOut} />
          </View>
        </View>
        <View style={{ flex: 1 }}>
          {tab === "matches" && (matchId === null ? <Matches open={setMatchId} /> : <Match id={matchId} back={() => setMatchId(null)} />)}
          {tab === "analytics" && <Analytics />}
          {tab === "alerts" && <Alerts />}
        </View>
        <View accessibilityRole="tablist" style={{ flexDirection: "row", borderTopWidth: 1, borderColor: c.line }}>
          {(["matches", "analytics", "alerts"] as const).map((k) => (
            <Pressable key={k} accessibilityRole="tab" accessibilityState={{ selected: tab === k }} onPress={() => { setTab(k); setMatchId(null); }}
              style={{ flex: 1, alignItems: "center", paddingVertical: 14 }}>
              <Text style={{ color: tab === k ? c.primary : c.muted, fontWeight: "700" }}>{t(k)}</Text>
            </Pressable>
          ))}
        </View>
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
