import Constants, { ExecutionEnvironment } from "expo-constants";
import * as Crypto from "expo-crypto";
import * as WebBrowser from "expo-web-browser";
import { useEffect, useRef, useState } from "react";
import { Platform, ScrollView, Text, TextInput, View } from "react-native";
import { Api, ApiError } from "../api";
import type { Key, Lang } from "../i18n";
import { nextLanguage } from "../locale";
import { serverAddress } from "../logic";
import {
  exchangeSocialCode, loadSocialProviders, openSocialSignIn, socialBase,
  SOCIAL_PROVIDERS, type SocialHandoff, type SocialProvider,
} from "../socialAuth";
import { Button, c, Glow, LogoMark, s } from "../ui";

interface Props { t: (k: Key) => string; lang: Lang; setLang: (l: Lang) => void; server: string; onSignedIn: (base: string, token: string) => void }

const nativeSocial = (Platform.OS === "ios" || Platform.OS === "android")
  && Constants.executionEnvironment !== ExecutionEnvironment.StoreClient;
const browserFlow = {
  random: () => Crypto.getRandomBytesAsync(32),
  digest: (value: string) => Crypto.digestStringAsync(Crypto.CryptoDigestAlgorithm.SHA256, value, { encoding: Crypto.CryptoEncoding.BASE64 }),
  browser: async (url: string, callback: string) => {
    const result = await WebBrowser.openAuthSessionAsync(url, callback);
    return result.type === "success" ? result.url : null;
  },
};

export function Login({ t, lang, setLang, server, onSignedIn }: Props) {
  const [address, setAddress] = useState(server);
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [needOtp, setNeedOtp] = useState(false);
  const [error, setError] = useState("");
  const [socialError, setSocialError] = useState<Key | null>(null);
  const [discovery, setDiscovery] = useState<{ base: string; providers: SocialProvider[] } | null>(null);
  const [handoff, setHandoff] = useState<SocialHandoff | null>(null);
  const [busy, setBusy] = useState<"password" | "social" | null>(null);
  const active = useRef<AbortController | null>(null);
  const { base, error: addressError } = serverAddress(address);
  const socialServer = nativeSocial ? socialBase(address) : null;

  useEffect(() => () => active.current?.abort(), []);

  const run = async (method: "password" | "social", work: (signal: AbortSignal) => Promise<void>) => {
    if (active.current) return;
    const operation = new AbortController();
    active.current = operation;
    setBusy(method);
    setError("");
    setSocialError(null);
    try {
      await work(operation.signal);
    } catch (e) {
      if (operation.signal.aborted) return;
      if (method === "social") {
        setHandoff(null);
        setOtp("");
        setSocialError("socialFailed");
      } else if (e instanceof ApiError && e.code === "otp_required") {
        setNeedOtp(true);
      } else {
        setError(e instanceof ApiError ? e.message : t("offline"));
      }
    } finally {
      if (active.current === operation) {
        active.current = null;
        setBusy(null);
      }
    }
  };

  const cancelPending = () => {
    active.current?.abort();
    active.current = null;
    setBusy(null);
    setHandoff(null);
    setOtp("");
    setError("");
    setSocialError(null);
  };
  const submit = () => {
    if (addressError) return setError(t(addressError));
    void run("password", async (signal) => {
      const { token } = await new Api(base).login(user.trim(), password, otp.trim() || undefined);
      if (!signal.aborted) onSignedIn(base, token);
    });
  };
  const discover = () => {
    if (!socialServer) return;
    void run("social", async (signal) => {
      const providers = await loadSocialProviders(socialServer, signal);
      if (!signal.aborted) setDiscovery({ base: socialServer, providers });
    });
  };
  const exchange = async (pending: SocialHandoff, code: string, signal: AbortSignal) => {
    if (signal.aborted) return;
    const result = await exchangeSocialCode(pending, code, signal);
    if (signal.aborted) return;
    if ("token" in result) {
      onSignedIn(pending.base, result.token);
      return;
    }
    setHandoff(pending);
    setOtp("");
    if (result.otp === "otp_invalid") setSocialError("socialCodeInvalid");
  };
  const startSocial = (provider: SocialProvider) => {
    if (!socialServer || discovery?.base !== socialServer || !discovery.providers.includes(provider)) return;
    setNeedOtp(false);
    setOtp("");
    void run("social", async (signal) => {
      const pending = await openSocialSignIn(socialServer, provider, browserFlow, signal);
      if (pending) await exchange(pending, "", signal);
    });
  };
  const field = { style: s.input, placeholderTextColor: c.muted, autoCapitalize: "none" as const, autoCorrect: false };
  const providers = discovery?.base === socialServer ? discovery?.providers : undefined;
  return (
    <ScrollView contentContainerStyle={[s.pad, { flexGrow: 1, justifyContent: "center" }]} keyboardShouldPersistTaps="handled">
      <Glow>
      <View style={s.row}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}><LogoMark size={34} /><Text style={s.h1}>DemoLens</Text></View>
        <Button quiet title={nextLanguage(lang).toUpperCase()} onPress={() => setLang(nextLanguage(lang))} />
      </View>
      <Text style={s.muted}>{t("loginLead")}</Text>
      <TextInput {...field} accessibilityLabel={t("server")} placeholder={t("server")} value={address} onChangeText={(value) => {
        cancelPending();
        setNeedOtp(false);
        setDiscovery(null);
        setAddress(value);
      }} keyboardType="url" />
      {addressError === "httpsRequired" && <Text accessibilityRole="alert" style={s.error}>{t("httpsRequired")}</Text>}
      {handoff ? <>
        <TextInput {...field} accessibilityLabel={t("socialCode")} placeholder={t("socialCode")} value={otp} onChangeText={setOtp} autoComplete="one-time-code" />
        <Button title={t("signIn")} onPress={() => void run("social", (signal) => exchange(handoff, otp.trim(), signal))} disabled={!!busy || !otp.trim()} />
        <Button quiet title={t("back")} onPress={cancelPending} />
      </> : <>
        <TextInput {...field} accessibilityLabel={t("login")} placeholder={t("login")} value={user} onChangeText={setUser} textContentType="username" autoComplete="username" />
        <TextInput {...field} accessibilityLabel={t("password")} placeholder={t("password")} value={password} onChangeText={setPassword} secureTextEntry textContentType="password" autoComplete="current-password" />
        {needOtp && <TextInput {...field} accessibilityLabel={t("code")} placeholder={t("code")} value={otp} onChangeText={setOtp} autoComplete="one-time-code" />}
        <Button title={t("signIn")} onPress={submit} disabled={!!busy || !user || !password || addressError === "httpsRequired"} />
        {socialServer && (providers === undefined ? <Button quiet title={t("socialOptions")} onPress={discover} disabled={!!busy} /> :
          providers.length ? providers.map((name) => (
            <Button key={name} quiet title={t("socialWith").replace("{provider}", SOCIAL_PROVIDERS[name])} onPress={() => startSocial(name)} disabled={!!busy} />
          )) : <Text style={s.muted}>{t("socialUnavailable")}</Text>)}
      </>}
      {busy === "social" && <Text accessibilityLiveRegion="polite" style={s.muted}>{t("socialWorking")}</Text>}
      {!!error && <Text accessibilityRole="alert" style={s.error}>{error}</Text>}
      {socialError && <Text accessibilityRole="alert" style={s.error}>{t(socialError)}</Text>}
      </Glow>
    </ScrollView>
  );
}
