import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Pressable, Text, TextInput, View, type TextInputProps } from "react-native";
import { ApiError } from "../api";
import { Button, c, Pills, s, useApp } from "../ui";
import { accountApi, deletionAllowed, webhookUrlAccepted, retireSecret, type ApiKey, type OneTimeSecret, type Webhook } from "./accountApi";
import { accountErrorLabel, accountStrings } from "./accountStrings";

function useAccount() {
  const { api, lang } = useApp();
  const client = useMemo(() => accountApi(api), [api]);
  return { client, words: accountStrings[lang] };
}

function useRead<T>(load: (signal: AbortSignal) => Promise<T>) {
  const [data, setData] = useState<T>();
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    load(controller.signal)
      .then((value) => { if (!controller.signal.aborted) setData(value); })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [load, attempt]);
  return { data, setData, failed, reload: () => setAttempt((n) => n + 1) };
}

type LockTabs = { lockTabs: (locked: boolean) => void };

function useAction(lockTabs: LockTabs["lockTabs"]) {
  const { lang } = useApp();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  async function run(action: () => Promise<void>) {
    if (pending.current) return;
    pending.current = true;
    lockTabs(true);
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (error) {
      setError(error instanceof ApiError ? accountErrorLabel(lang, error.status, error.code) : accountErrorLabel(lang));
    } finally {
      pending.current = false;
      lockTabs(false);
      setBusy(false);
    }
  }
  return { busy, error, clearError: () => setError(""), run };
}

function Field({ label, ...input }: { label: string } & TextInputProps) {
  return (
    <View style={{ gap: 4 }}>
      <Text style={s.muted}>{label}</Text>
      <TextInput style={s.input} placeholderTextColor={c.muted} accessibilityLabel={label} autoCapitalize="none" autoCorrect={false} {...input} />
    </View>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <View style={[s.card, { gap: 12 }]}><Text accessibilityRole="header" style={s.h2}>{title}</Text>{children}</View>;
}

function Failure({ message }: { message: string }) {
  return message ? <Text accessibilityRole="alert" style={s.error}>{message}</Text> : null;
}

function LoadNotice({ failed, retry }: { failed: boolean; retry: () => void }) {
  const { words } = useAccount();
  return failed ? <><Failure message={words.failed} /><Button title={words.retry} onPress={retry} quiet /></>
    : <Text accessibilityLiveRegion="polite" style={s.muted}>{words.loading}</Text>;
}

function Secret({ text, value, dismiss }: { text: string; value: string; dismiss: () => void }) {
  const { words } = useAccount();
  return (
    <View style={[s.card, { borderColor: c.warning }]}>
      <Text style={s.text}>{text}</Text>
      <Text selectable style={s.mono}>{value}</Text>
      <Button title={words.done} onPress={dismiss} quiet />
    </View>
  );
}

function TwoFactor({ lockTabs }: LockTabs) {
  const { client, words } = useAccount();
  const status = useRead(client.twoFactor);
  const action = useAction(lockTabs);
  const [secret, setSecret] = useState("");
  const [recovery, setRecovery] = useState<string[]>([]);
  const [disabling, setDisabling] = useState(false);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const data = status.data;

  const resetForm = () => {
    setSecret("");
    setDisabling(false);
    setCode("");
    setPassword("");
    action.clearError();
  };
  return (
    <Section title={words.security}>
      {!data && <LoadNotice failed={status.failed} retry={status.reload} />}
      {data && <>
        <Text style={s.bold}>{data.enabled ? words.enabled : words.disabled}</Text>
        {data.enabled && <Text style={s.muted}>{words.recoveryLeft} · {data.recovery_left}</Text>}
        {recovery.length > 0 && <Secret text={words.recovery} value={recovery.join("\n")} dismiss={() => setRecovery([])} />}
        {!data.enabled && !secret && <Button title={words.setup} disabled={action.busy} onPress={() => void action.run(async () => {
          setSecret((await client.setupTwoFactor()).secret);
        })} />}
        {!data.enabled && !!secret && <>
          <Text style={s.text}>{words.setupHelp}</Text>
          <Text selectable style={s.mono}>{secret}</Text>
          <Field label={words.setupCode} value={code} onChangeText={setCode} inputMode="numeric" autoComplete="one-time-code" maxLength={6} />
          <Button title={words.enable} disabled={action.busy || !/^\d{6}$/.test(code.trim())} onPress={() => void action.run(async () => {
            const { recovery_codes } = await client.enableTwoFactor(code);
            status.setData({ ...data, enabled: true, recovery_left: recovery_codes.length });
            setRecovery(recovery_codes);
            resetForm();
          })} />
          <Button title={words.cancel} disabled={action.busy} quiet onPress={resetForm} />
        </>}
        {data.enabled && !disabling && !recovery.length &&
          <Button title={words.disable} onPress={() => setDisabling(true)} quiet disabled={action.busy} />}
        {data.enabled && disabling && <>
          {data.has_password && <Field label={words.password} value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" />}
          <Field label={words.code} value={code} onChangeText={setCode} maxLength={32} />
          <Button title={words.disable} disabled={action.busy || !code.trim() || (data.has_password && !password)} onPress={() => void action.run(async () => {
            await client.disableTwoFactor(password, code);
            status.setData({ ...data, enabled: false, recovery_left: 0 });
            resetForm();
          })} />
          <Button title={words.cancel} disabled={action.busy} quiet onPress={resetForm} />
        </>}
        <Failure message={action.error} />
      </>}
    </Section>
  );
}

function Choices({ items, picked, setPicked }: { items: string[]; picked: string[]; setPicked: (items: string[]) => void }) {
  return <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 8 }}>
    {items.map((item) => {
      const checked = picked.includes(item);
      return <Pressable key={item} accessibilityRole="checkbox" accessibilityState={{ checked }}
        onPress={() => setPicked(checked ? picked.filter((p) => p !== item) : [...picked, item])}
        style={{ minHeight: 44, justifyContent: "center", borderRadius: 10, borderWidth: 1, borderColor: checked ? c.primary : c.line, paddingHorizontal: 12 }}>
        <Text style={s.mono}>{checked ? "✓ " : ""}{item}</Text>
      </Pressable>;
    })}
  </View>;
}

function ConfirmRow({ warning, cancel, confirm, busy }: { warning: string; cancel: () => void; confirm: () => void; busy: boolean }) {
  const { words } = useAccount();
  return <>
    <Text style={s.error}>{warning}</Text>
    <Button title={words.confirm} onPress={confirm} disabled={busy} />
    <Button title={words.cancel} onPress={cancel} disabled={busy} quiet />
  </>;
}

function ApiKeys({ lockTabs }: LockTabs) {
  const { client, words } = useAccount();
  const keys = useRead(client.keys);
  const action = useAction(lockTabs);
  const [name, setName] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [secret, setSecret] = useState<OneTimeSecret | null>(null);
  const [confirm, setConfirm] = useState<number | null>(null);
  const data = keys.data;
  return (
    <Section title={words.keys}>
      {!data ? <LoadNotice failed={keys.failed} retry={keys.reload} /> : <>
        <Text style={s.muted}>{words.apiHelp}</Text>
        {secret && <Secret text={words.copySecret} value={secret.value} dismiss={() => setSecret(null)} />}
        <Field label={words.keyName} value={name} onChangeText={setName} maxLength={60} />
        <Choices items={data.scopes} picked={picked} setPicked={setPicked} />
        <Button title={words.createKey} disabled={action.busy || !!secret || !name.trim() || !picked.length}
          onPress={() => void action.run(async () => {
            const { secret: value, ...key } = await client.createKey(name, picked);
            keys.setData({ ...data, results: [key, ...data.results] });
            setSecret({ id: key.id, value });
            setName("");
            setPicked([]);
          })} />
        <Failure message={action.error} />
        {data.results.length === 0 && <Text style={s.muted}>{words.noKeys}</Text>}
        {data.results.map((key: ApiKey) => <View style={s.card} key={key.id}>
          <Text style={s.bold}>{key.name}</Text>
          <Text style={s.mono}>{key.prefix}… · {key.scopes.join(", ")}</Text>
          <Text style={s.muted}>{key.revoked ? words.revoked : key.suspended ? words.planSuspended : `${words.uses} · ${key.use_count}`}</Text>
          {!key.revoked && (confirm === key.id
            ? <ConfirmRow warning={words.revokeWarning} busy={action.busy} cancel={() => setConfirm(null)} confirm={() => void action.run(async () => {
              await client.revokeKey(key.id);
              setSecret((current) => retireSecret(current, key.id));
              keys.setData({ ...data, results: data.results.map((item) => item.id === key.id ? { ...item, revoked: true } : item) });
              keys.reload();
              setConfirm(null);
            })} />
            : <Button title={words.revoke} disabled={action.busy} onPress={() => setConfirm(key.id)} quiet />)}
        </View>)}
      </>}
    </Section>
  );
}

function Webhooks({ lockTabs }: LockTabs) {
  const { client, words } = useAccount();
  const hooks = useRead(client.webhooks);
  const action = useAction(lockTabs);
  const [url, setUrl] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [secret, setSecret] = useState<OneTimeSecret | null>(null);
  const [confirm, setConfirm] = useState<number | null>(null);
  const [test, setTest] = useState<{ id: number; ok: boolean; status: number | null }>();
  const data = hooks.data;
  return (
    <Section title={words.hooks}>
      {!data ? <LoadNotice failed={hooks.failed} retry={hooks.reload} /> : <>
        <Text style={s.muted}>{words.hookHelp}</Text>
        {secret && <Secret text={words.copySecret} value={secret.value} dismiss={() => setSecret(null)} />}
        <Field label={words.url} value={url} onChangeText={setUrl} inputMode="url" maxLength={300} placeholder="https://…" />
        <Choices items={data.events} picked={picked} setPicked={setPicked} />
        <Button title={words.createHook} disabled={action.busy || !!secret || !webhookUrlAccepted(url) || !picked.length}
          onPress={() => void action.run(async () => {
            const { secret: value, ...hook } = await client.createWebhook(url, picked);
            hooks.setData({ ...data, results: [hook, ...data.results] });
            setSecret({ id: hook.id, value });
            setUrl("");
            setPicked([]);
          })} />
        <Failure message={action.error} />
        {data.results.length === 0 && <Text style={s.muted}>{words.noHooks}</Text>}
        {data.results.map((hook: Webhook) => <View style={s.card} key={hook.id}>
          <Text style={s.bold}>{hook.url}</Text>
          <Text style={s.mono}>{hook.events.join(", ")}</Text>
          <Text style={s.muted}>{hook.suspended ? words.planSuspended : hook.active ? words.hookActive : words.hookInactive}</Text>
          {!hook.suspended && !hook.active && <Button title={words.hookEnable} disabled={action.busy} quiet onPress={() => void action.run(async () => {
            const enabled = await client.enableWebhook(hook.id);
            hooks.setData({ ...data, results: data.results.map((item) => item.id === hook.id ? enabled : item) });
          })} />}
          <Button title={words.hookTest} disabled={action.busy || !!hook.suspended} quiet onPress={() => void action.run(async () => {
            setTest(undefined);
            const result = await client.testWebhook(hook.id);
            setTest({ id: hook.id, ok: result.ok, status: result.status_code });
          })} />
          {test?.id === hook.id && <Text accessibilityLiveRegion="polite" style={test.ok ? s.text : s.error}>
            {test.ok ? words.hookTestOk : words.hookTestFailed}{test.status === null ? "" : ` · HTTP ${test.status}`}
          </Text>}
          {confirm === hook.id
            ? <ConfirmRow warning={words.hookWarning} busy={action.busy} cancel={() => setConfirm(null)} confirm={() => void action.run(async () => {
              await client.deleteWebhook(hook.id);
              setSecret((current) => retireSecret(current, hook.id));
              hooks.setData({ ...data, results: data.results.filter((item) => item.id !== hook.id) });
              hooks.reload();
              setConfirm(null);
            })} />
            : <Button title={words.deleteHook} disabled={action.busy} quiet onPress={() => setConfirm(hook.id)} />}
        </View>)}
      </>}
    </Section>
  );
}

type Props = { username: string; hasPassword: boolean; signOut: () => void };

function DeleteAccount({ username, hasPassword, signOut, lockTabs }: Props & LockTabs) {
  const { client, words } = useAccount();
  const action = useAction(lockTabs);
  const [review, setReview] = useState(false);
  const [typed, setTyped] = useState("");
  const [password, setPassword] = useState("");
  return <Section title={words.deletion}>
    <Text style={s.error}>{words.deleteWarning}</Text>
    {review ? <>
      <Text selectable style={s.mono}>{username}</Text>
      <Field label={words.typeUser} value={typed} onChangeText={setTyped} />
      {hasPassword && <Field label={words.password} value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" />}
      <Failure message={action.error} />
      <Button title={words.deleteFinal} disabled={action.busy || !deletionAllowed(username, typed, password, hasPassword)}
        onPress={() => void action.run(async () => { await client.deleteAccount(typed, password); setPassword(""); signOut(); })} />
      <Button title={words.cancel} disabled={action.busy} quiet onPress={() => {
        setReview(false); setTyped(""); setPassword(""); action.clearError();
      }} />
    </> : <Button title={words.deleteStart} quiet onPress={() => setReview(true)} />}
  </Section>;
}

export function AccountControls(props: Props) {
  const { words } = useAccount();
  const [tab, setTab] = useState<"security" | "keys" | "hooks" | "deletion">("security");
  const [locked, setLocked] = useState(false);
  const tabs = ["security", "keys", "hooks", "deletion"] as const;
  return <View style={{ gap: 10 }}>
    <Pills value={tab} onChange={(next) => { if (!locked) setTab(next); }} items={tabs.map((id) => ({ id, label: words[id] }))} />
    {tab === "security" && <TwoFactor lockTabs={setLocked} />}
    {tab === "keys" && <ApiKeys lockTabs={setLocked} />}
    {tab === "hooks" && <Webhooks lockTabs={setLocked} />}
    {tab === "deletion" && <DeleteAccount {...props} lockTabs={setLocked} />}
  </View>;
}
