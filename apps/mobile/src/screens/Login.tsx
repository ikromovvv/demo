import { useState } from "react";
import { ScrollView, Text, TextInput, View } from "react-native";
import { Api, ApiError } from "../api";
import type { Key, Lang } from "../i18n";
import { serverAddress } from "../logic";
import { Button, c, Glow, LogoMark, s } from "../ui";

interface Props { t: (k: Key) => string; lang: Lang; setLang: (l: Lang) => void; server: string; onSignedIn: (base: string, token: string) => void }

export function Login({ t, lang, setLang, server, onSignedIn }: Props) {
  const [address, setAddress] = useState(server);
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [needOtp, setNeedOtp] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { base, error: addressError } = serverAddress(address);
  const submit = async () => {
    if (addressError) return setError(t(addressError));
    setBusy(true);
    setError("");
    try {
      const r = await new Api(base).login(user.trim(), password, otp.trim() || undefined);
      onSignedIn(base, r.token);
    } catch (e) {
      setBusy(false);
      if (e instanceof ApiError && e.code === "otp_required") return setNeedOtp(true);
      setError(e instanceof ApiError ? e.message : t("offline"));
    }
  };
  const field = { style: s.input, placeholderTextColor: c.muted, autoCapitalize: "none" as const, autoCorrect: false };
  return (
    <ScrollView contentContainerStyle={[s.pad, { flexGrow: 1, justifyContent: "center" }]} keyboardShouldPersistTaps="handled">
      <Glow>
      <View style={s.row}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 10 }}><LogoMark size={34} /><Text style={s.h1}>DemoLens</Text></View>
        <Button quiet title={lang === "uz" ? "EN" : "UZ"} onPress={() => setLang(lang === "uz" ? "en" : "uz")} />
      </View>
      <Text style={s.muted}>{t("loginLead")}</Text>
      <TextInput {...field} accessibilityLabel={t("server")} placeholder={t("server")} value={address} onChangeText={(value) => { setAddress(value); setError(""); }} keyboardType="url" />
      {addressError === "httpsRequired" && <Text accessibilityRole="alert" style={s.error}>{t("httpsRequired")}</Text>}
      <TextInput {...field} accessibilityLabel={t("login")} placeholder={t("login")} value={user} onChangeText={setUser} textContentType="username" autoComplete="username" />
      <TextInput {...field} accessibilityLabel={t("password")} placeholder={t("password")} value={password} onChangeText={setPassword} secureTextEntry textContentType="password" autoComplete="current-password" />
      {needOtp && <TextInput {...field} accessibilityLabel={t("code")} placeholder={t("code")} value={otp} onChangeText={setOtp} autoComplete="one-time-code" />}
      {!!error && <Text accessibilityRole="alert" style={s.error}>{error}</Text>}
      <Button title={t("signIn")} onPress={submit} disabled={busy || !user || !password || addressError === "httpsRequired"} />
      </Glow>
    </ScrollView>
  );
}
