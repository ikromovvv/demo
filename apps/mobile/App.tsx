import { Inter_400Regular, Inter_500Medium, Inter_600SemiBold, Inter_700Bold, Inter_800ExtraBold } from "@expo-google-fonts/inter";
import { JetBrainsMono_500Medium, JetBrainsMono_700Bold } from "@expo-google-fonts/jetbrains-mono";
import { useFonts } from "expo-font";
import { LinearGradient } from "expo-linear-gradient";
import { StatusBar } from "expo-status-bar";
import { BarChart3, Bell, Clapperboard, LayoutDashboard, Swords, Trophy } from "lucide-react-native";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ActivityIndicator, AppState, BackHandler, KeyboardAvoidingView, PanResponder, Platform, Pressable, Text, View } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { Api, ApiError, type Me } from "./src/api";
import { translate, type Key, type Lang } from "./src/i18n";
import { createLiveSession, createNotificationBadgeRefresh, liveOrigin, liveSocketUrl, subscribeLive } from "./src/live";
import { serverAddress } from "./src/logic";
import { nextLanguage, resolveLanguage, systemLanguage } from "./src/locale";
import { regionalFormats, regionalPreferences, systemTimeZone } from "./src/regional";
import { Nav, type Route } from "./src/nav";
import { More, Pro, Settings, Support, TicketPage } from "./src/screens/Account";
import { Alerts } from "./src/screens/Alerts";
import { Coach } from "./src/screens/Coach";
import { Friends, Team, Teams } from "./src/screens/Social";
import { Tournament, Tournaments } from "./src/screens/Tournaments";
import { Analytics } from "./src/screens/Analytics";
import { Dashboard } from "./src/screens/Dashboard";
import { Highlights } from "./src/screens/Highlights";
import { Leaderboard } from "./src/screens/Leaderboard";
import { Login } from "./src/screens/Login";
import { Match } from "./src/screens/Match";
import { Matches } from "./src/screens/Matches";
import { createSessionGuard, isSessionToken } from "./src/sessionGuard";
import { createSessionStore } from "./src/sessionStore";
import { drop, load, save } from "./src/store";
import { Button, c, Ctx, F, LogoMark, s } from "./src/ui";

// React Native supports headers on its third constructor argument. The Expo web type only exposes two.
const NativeWebSocket = WebSocket as unknown as new (
  url: string, protocols: string[], options: { headers: Record<string, string> },
) => WebSocket;

const DEFAULT_SERVER = process.env.EXPO_PUBLIC_API_URL ?? "";
const SERVER_PREFERENCE = "serverPreference";
const sessions = createSessionStore({ load, save, drop });
type Tab = "dashboard" | "matches" | "highlights" | "analytics" | "leaderboard";
const TABS = [["dashboard", LayoutDashboard], ["matches", Swords], ["highlights", Clapperboard], ["analytics", BarChart3], ["leaderboard", Trophy]] as const;

function Screen({ route, back, signOut }: { route: Route; back: () => void; signOut: () => void }) {
  switch (route.name) {
    case "match": return <Match id={route.id} back={back} />;
    case "alerts": return <Alerts />;
    case "more": return <More signOut={signOut} />;
    case "coach": return <Coach />;
    case "friends": return <Friends />;
    case "teams": return <Teams />;
    case "team": return <Team id={route.id} />;
    case "tournaments": return <Tournaments />;
    case "tournament": return <Tournament id={route.id} />;
    case "settings": return <Settings signOut={signOut} />;
    case "support": return <Support />;
    case "ticket": return <TicketPage id={route.id} />;
    case "pro": return <Pro />;
  }
}

export default function App() {
  const [fonts, fontError] = useFonts({ Inter_400Regular, Inter_500Medium, Inter_600SemiBold, Inter_700Bold, Inter_800ExtraBold, JetBrainsMono_500Medium, JetBrainsMono_700Bold });
  const [unread, setUnread] = useState(0);
  const [ready, setReady] = useState(false);
  const [lang, setLangState] = useState(systemLanguage);
  const manualLanguage = useRef(false);
  const languageWrite = useRef(Promise.resolve());
  const [server, setServer] = useState(DEFAULT_SERVER);
  const [guard] = useState(() => createSessionGuard<Api>());
  const [session, setSession] = useState<{ api: Api; token: string } | null>(null);
  const api = session?.api;
  const token = session?.token ?? null;
  const [me, setMe] = useState<Me | null>(null);
  const [storeWarning, setStoreWarning] = useState<Key | null>(null);
  const storeOperation = useRef(0);
  const [offline, setOffline] = useState(false);
  const [tab, setTab] = useState<Tab>("dashboard");
  const [stack, setStack] = useState<Route[]>([]); // screens opened on top of the current tab
  const t = useMemo(() => translate(lang), [lang]);
  const setLang = (language: Lang) => {
    manualLanguage.current = true;
    setLangState(language);
    languageWrite.current = languageWrite.current.then(() => save("lang", language)).catch(() => {});
  };

  const forget = useCallback((client: Api, credential: string | null) => {
    if (!guard.isCurrent(client, credential)) return;
    guard.replace(null);
    setSession(null);
    setMe(null);
    setStack([]);
    setTab("dashboard");
    setOffline(false);
    setUnread(0);
    setStoreWarning(null);
    const operation = ++storeOperation.current;
    void sessions.clear().catch(() => {
      if (operation === storeOperation.current) setStoreWarning("sessionClearFailed");
    });
  }, [guard]);

  const start = useCallback((base: string, credential: string) => {
    const next = new Api(base, credential);
    next.onExpired = () => forget(next, next.token);
    guard.replace(next);
    setMe(null);
    setUnread(0);
    setOffline(false);
    setSession({ api: next, token: credential });
    return next;
  }, [forget, guard]);

  useEffect(() => {
    let cancelled = false;
    const preference = load(SERVER_PREFERENCE).then((value) => value ?? load("server"));
    void Promise.allSettled([sessions.restore(), preference, load("lang")]).then(([saved, address, language]) => {
      if (cancelled) return;
      if (!manualLanguage.current && language.status === "fulfilled") {
        setLangState((system) => resolveLanguage(language.value, system));
      }
      if (address.status === "fulfilled" && address.value && serverAddress(address.value).base) setServer(address.value);
      if (saved.status === "rejected") setStoreWarning("sessionRestoreFailed");
      else if (saved.value) {
        setServer(saved.value.base);
        start(saved.value.base, saved.value.token);
      }
      setReady(true);
    });
    return () => { cancelled = true; ++storeOperation.current; guard.replace(null); };
  }, [guard, start]);

  const [profileAttempt, setProfileAttempt] = useState(0);
  const needsProfile = !me;
  useEffect(() => {
    if (!api || !token || !needsProfile) return;
    let cancelled = false;
    setOffline(false);
    api.me().then((profile) => {
      if (!cancelled && guard.isCurrent(api, token)) setMe(profile);
    }).catch((e) => {
      if (!cancelled && guard.isCurrent(api, token) && !(e instanceof ApiError && e.status === 401)) setOffline(true);
    });
    return () => { cancelled = true; };
  }, [api, guard, needsProfile, profileAttempt, token]);

  const [detectedTimeZone, setDetectedTimeZone] = useState(systemTimeZone);
  useEffect(() => {
    const subscription = AppState.addEventListener("change", (state) => {
      if (state === "active") setDetectedTimeZone(systemTimeZone());
    });
    return () => subscription.remove();
  }, []);
  const regional = useMemo(() => regionalFormats(lang, me ?? {}, detectedTimeZone), [lang, me, detectedTimeZone]);
  const setRegionalProfile = (profile: Me, credential: string | null) => {
    if (!api || !api.isCurrentToken(credential) || !guard.isCurrent(api, credential) || me?.id !== profile.id) return false;
    setMe((previous) => api.isCurrentToken(credential) && guard.isCurrent(api, credential) && previous?.id === profile.id
      ? { ...previous, ...regionalPreferences(profile) }
      : previous);
    return true;
  };

  const nav = useMemo(() => ({ push: (r: Route) => setStack((x) => [...x, r]), back: () => setStack((x) => x.slice(0, -1)) }), []);
  const top = stack[stack.length - 1];

  useEffect(() => { // Android back button: close the open screen before leaving the app
    const sub = BackHandler.addEventListener("hardwareBackPress", () => (stack.length ? (nav.back(), true) : false));
    return () => sub.remove();
  }, [stack, nav]);

  // Swiping right from the left edge goes back, as elsewhere on a phone. Only the edge, so sideways lists keep working.
  const swipe = useMemo(() => PanResponder.create({
    onMoveShouldSetPanResponderCapture: (e, g) => stack.length > 0 && e.nativeEvent.pageX - g.dx < 40 && g.dx > 12 && g.dx > 2 * Math.abs(g.dy),
    onPanResponderTerminationRequest: () => false,
    onPanResponderRelease: (_, g) => { if (g.dx > 70 || g.vx > 0.5) nav.back(); },
  }), [stack.length, nav]);

  const persistSession = (client: Api, credential: string) => {
    setStoreWarning(null);
    const operation = ++storeOperation.current;
    void sessions.write(client.base, credential).catch(() => {
      if (operation === storeOperation.current && guard.isCurrent(client, credential)) setStoreWarning("sessionSaveFailed");
    });
  };
  const signedIn = (base: string, credential: unknown) => {
    if (guard.hasSession()) return;
    if (!isSessionToken(credential)) throw new ApiError(t("sessionInvalid"), 0);
    setServer(base);
    void save(SERVER_PREFERENCE, base).catch(() => {});
    persistSession(start(base, credential), credential);
  };
  const signOut = () => {
    if (!api || !guard.isCurrent(api, token)) return;
    void api.logout().catch(() => {});
    forget(api, token);
  };
  const setToken = (credential: unknown) => {
    if (!api || !guard.isCurrent(api, token)) return;
    if (!isSessionToken(credential)) throw new ApiError(t("sessionInvalid"), 0);
    api.token = credential;
    setSession({ api, token: credential });
    persistSession(api, credential);
  };

  useEffect(() => {
    if (!api || !token || needsProfile) return;
    const native = Platform.OS !== "web";
    const origin = native ? liveOrigin(api.base, process.env.EXPO_PUBLIC_FRONTEND_ORIGIN) : null;
    if (native && !origin) return;
    const url = liveSocketUrl(api.base);
    const live = createLiveSession(api, token, {
      connect: () => origin ? new NativeWebSocket(url, [], { headers: { Origin: origin } }) : new WebSocket(url),
      isCurrent: () => guard.isCurrent(api, token),
    });
    const appState = AppState.addEventListener("change", (state) => live.setForeground(state === "active"));
    live.setForeground(AppState.currentState === "active");
    return () => { appState.remove(); live.dispose(); };
  }, [api, guard, needsProfile, token]);

  useEffect(() => {
    if (!api || !token || needsProfile) return;
    let cancelled = false;
    let foreground = AppState.currentState === "active";
    const badge = createNotificationBadgeRefresh(
      api,
      () => !cancelled && foreground && guard.isCurrent(api, token),
      setUnread,
    );
    const { refresh } = badge;
    const unsubscribe = subscribeLive(api, "notifications", refresh);
    let poll = foreground ? setInterval(refresh, 60_000) : undefined;
    const appState = AppState.addEventListener("change", (state) => {
      const visible = state === "active";
      if (foreground === visible) return;
      foreground = visible;
      if (visible) {
        poll = setInterval(refresh, 60_000);
        refresh();
      } else {
        clearInterval(poll);
        badge.reset();
      }
    });
    refresh();
    return () => {
      cancelled = true;
      unsubscribe();
      appState.remove();
      clearInterval(poll);
      badge.reset();
    };
  }, [api, guard, needsProfile, tab, stack, token]);

  let body;
  if (!ready || (!fonts && !fontError)) body = <View style={s.center}><ActivityIndicator color={c.primary} /></View>;
  else if (!api) body = <Login t={t} lang={lang} setLang={setLang} server={server} onSignedIn={signedIn} />;
  else if (!me) {
    body = (
      <View style={s.center}>
        {offline ? <><Text style={s.error}>{t("offline")}</Text><Button title={t("retry")} onPress={() => {
          if (guard.isCurrent(api, token)) setProfileAttempt((attempt) => attempt + 1);
        }} /><Button quiet title={t("signOut")} onPress={signOut} /></>
          : <ActivityIndicator color={c.primary} />}
      </View>
    );
  } else {
    const name = me.faceit_nickname || me.username;
    body = (
      <Ctx.Provider value={{ api, me, t, lang, regional, setRegionalProfile, setToken, openMatch: (id) => nav.push({ name: "match", id }) }}>
      <Nav.Provider value={nav}>
        <View style={[s.row, { paddingHorizontal: 16, paddingVertical: 10, borderBottomWidth: 1, borderColor: c.line }]}>
          <Pressable accessibilityRole="button" accessibilityLabel="DemoLens" onPress={() => { setTab("dashboard"); setStack([]); }} style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
            <LogoMark size={28} /><Text style={{ color: c.ink, fontFamily: F.b, fontSize: 18 }}>DemoLens</Text>
          </Pressable>
          <View style={{ flexDirection: "row", alignItems: "center", gap: 12 }}>
            <Pressable accessibilityRole="button" onPress={() => setLang(nextLanguage(lang))} style={{ borderWidth: 1, borderColor: c.line, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 6 }}>
              <Text style={{ color: c.muted, fontFamily: F.s, fontSize: 12 }}>{nextLanguage(lang).toUpperCase()}</Text>
            </Pressable>
            <Pressable accessibilityRole="button" accessibilityLabel={t("alerts")} onPress={() => setStack([{ name: "alerts" }])} hitSlop={8}>
              <Bell size={22} color={top?.name === "alerts" ? c.primary : c.ink} />
              {unread > 0 && <View style={{ position: "absolute", right: -5, top: -5, backgroundColor: c.error, borderRadius: 8, minWidth: 16, alignItems: "center" }}><Text style={{ color: "#fff", fontFamily: F.b, fontSize: 10 }}>{unread > 9 ? "9+" : unread}</Text></View>}
            </Pressable>
            <Pressable accessibilityRole="button" accessibilityLabel={name} onPress={() => setStack([{ name: "more" }])}>
              <LinearGradient colors={[c.cyan, c.primary]} style={{ width: 34, height: 34, borderRadius: 17, alignItems: "center", justifyContent: "center" }}>
                <Text style={{ color: c.bg, fontFamily: F.b, fontSize: 12 }}>{name.slice(0, 2).toUpperCase()}</Text>
              </LinearGradient>
            </Pressable>
          </View>
        </View>
        <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined} {...swipe.panHandlers}>
          {top ? <Screen key={`${top.name}-${"id" in top ? top.id : ""}`} route={top} back={nav.back} signOut={signOut} />
            : tab === "dashboard" ? <Dashboard /> : tab === "matches" ? <Matches /> : tab === "highlights" ? <Highlights />
            : tab === "analytics" ? <Analytics /> : <Leaderboard />}
        </KeyboardAvoidingView>
        <View accessibilityRole="tablist" style={{ flexDirection: "row", borderTopWidth: 1, borderColor: c.line, backgroundColor: c.bar }}>
          {TABS.map(([k, Icon]) => (
            <Pressable key={k} accessibilityRole="tab" accessibilityState={{ selected: tab === k }} onPress={() => { setTab(k); setStack([]); }}
              style={{ flex: 1, alignItems: "center", paddingVertical: 9, gap: 3 }}>
              <Icon size={20} color={tab === k ? c.primary : c.muted} />
              <Text numberOfLines={1} style={{ color: tab === k ? c.primary : c.muted, fontFamily: tab === k ? F.s : F.r, fontSize: 10 }}>{t(k)}</Text>
            </Pressable>
          ))}
        </View>
      </Nav.Provider>
      </Ctx.Provider>
    );
  }
  return (
    <SafeAreaProvider>
      <SafeAreaView style={s.screen}>
        <StatusBar style="light" />
        {storeWarning && <Text accessibilityRole="alert" style={[s.error, { padding: 12 }]}>{t(storeWarning)}</Text>}
        {body}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
