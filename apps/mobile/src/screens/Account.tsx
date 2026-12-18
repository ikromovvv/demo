import { SupportFilePicker, SupportFiles, useSupportFiles } from "../SupportAttachments";
import { submitSupportMessage, type SupportThread } from "../supportFiles";
import { MobilePush } from "../account/MobilePush";
import { AccountLanguage } from "../account/AccountLanguage";
import { AccountExport } from "../account/AccountExport";
import { AccountControls } from "../account/AccountControls";
import { RegionalPanel } from "../account/RegionalPanel";
import { StorageUsage } from "../account/StorageUsage";
import {
  billingDate, billingHistory, billingHistoryPage, billingQuotas, createBillingAction, createBillingSnapshots,
  newestBilling, operatorQueueTier, type BillingAction, type BillingSnapshot,
} from "../account/billingState";
import { formatStorageBytes } from "../account/storageMeters";
import { DevicePanel } from "../account/DevicePanel";
import { ConnectedAppsPanel } from "../account/ConnectedAppsPanel";
import { TelegramPanel } from "../IntegrationsPanel";
/* The "more" menu, settings, support tickets and the plan. */
import { BrainCircuit, Crown, LifeBuoy, LogOut, Settings as Gear, Trophy, Users, UsersRound } from "lucide-react-native";
import { useLayoutEffect, useMemo, useState } from "react";
import { Text, View } from "react-native";
import type { Profile, Session, Ticket } from "../api";
import type { Key } from "../i18n";
import { confirm, Field, Head, Item, Link, Toggle, useAction } from "../kit";
import { useNav, type Route } from "../nav";
import { Button, c, Page, Pills, s, Tag, useApp } from "../ui";

export function More({ signOut }: { signOut: () => void }) {
  const { t, me } = useApp();
  const { push } = useNav();
  const rows: [Key, Route, typeof Trophy][] = [
    ["coach", { name: "coach" }, BrainCircuit], ["friends", { name: "friends" }, Users], ["teams", { name: "teams" }, UsersRound], ["tournaments", { name: "tournaments" }, Trophy],
    ["settings", { name: "settings" }, Gear], ["support", { name: "support" }, LifeBuoy], ["pro", { name: "pro" }, Crown],
  ];
  return (
    <Page get={async () => true} deps={[]}>
      {() => (
        <>
          <Head title={me.faceit_nickname || me.username} />
          {rows.map(([label, route, Icon]) => <Item key={label} title={t(label)} icon={<Icon size={20} color={c.primary} />} onPress={() => push(route)} />)}
          <Button quiet title={t("signOut")} onPress={signOut} icon={<LogOut size={16} color={c.ink} />} />
        </>
      )}
    </Page>
  );
}

const PRIVACY = ["profile_visibility", "stats_visibility", "match_visibility", "highlight_visibility"] as const;

export function Settings({ signOut }: { signOut: () => void }) {
  const { api, t, setToken, regional } = useApp();
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [done, setDone] = useState("");
  const act = useAction();
  const get = async (signal: AbortSignal) => {
    const [profile, preferences, sessions] = await Promise.all([
      api.call<Profile>("/auth/me", undefined, "GET", signal),
      api.call<{ kinds: Record<string, boolean> }>("/auth/notifications/prefs", undefined, "GET", signal),
      api.call<{ results: Session[] }>("/auth/sessions", undefined, "GET", signal),
    ]);
    return { profile, kinds: preferences.kinds, sessions: sessions.results };
  };
  return (
    <Page get={get} deps={[api]}>
      {({ profile, kinds, sessions }, reload) => {
        const patch = (body: object) => act.run(() => api.call("/auth/me", body, "PATCH"), reload);
        return (
          <>
            <Head title={t("settings")} />
            <StorageUsage />
            <RegionalPanel />
            <TelegramPanel />
            {act.note}
            <View style={s.card}>
              <Text style={s.bold}>{t("privacy")}</Text>
              {PRIVACY.map((k) => (
                <View key={k} style={{ gap: 6 }}>
                  <Text style={s.muted}>{t(`p.${k}`)}</Text>
                  <Pills value={profile[k]} onChange={(v) => patch({ [k]: v })} items={["private", "friends", "public"].map((v) => ({ id: v, label: t(`v.${v}` as Key) }))} />
                </View>
              ))}
            </View>
            <View style={s.card}>
              <Text style={s.bold}>{t("notifications")}</Text>
              <AccountLanguage />
              <MobilePush />
              <Toggle label={t("emailOn")} value={profile.email_notifications} disabled={!profile.email_verified} onChange={(v) => patch({ email_notifications: v })} />
              <Toggle label={t("digest")} value={profile.weekly_digest} disabled={!profile.email_verified} onChange={(v) => patch({ weekly_digest: v })} />
              {!profile.email_verified && <Text style={s.muted}>{t("needVerify")}</Text>}
              {Object.entries(kinds).map(([k, on]) => <Toggle key={k} label={t(`k.${k}` as Key)} value={on} onChange={(v) => act.run(() => api.call("/auth/notifications/prefs", { kinds: { [k]: v } }, "PUT"), reload)} />)}
            </View>
            {profile.has_password && (
              <View style={s.card}>
                <Text style={s.bold}>{t("changePw")}</Text>
                <Field label={t("current")} value={current} onChangeText={setCurrent} secureTextEntry autoCapitalize="none" />
                <Field label={t("newPw")} value={password} onChangeText={setPassword} secureTextEntry autoCapitalize="none" />
                <Button title={t("changePw")} disabled={act.busy || !current || password.length < 8}
                  onPress={() => act.run(async () => { const r = await api.call<{ token: string }>("/auth/password/change", { current, password }); setToken(r.token); }, () => { setCurrent(""); setPassword(""); setDone(t("changed")); reload(); })} />
                {!!done && <Text style={s.muted}>{done}</Text>}
                {act.note}
              </View>
            )}
            <View style={s.card}>
              <Text style={s.bold}>{t("sessions")}</Text>
              {sessions.map((x) => (
                <View key={x.id} style={s.row}>
                  <View style={{ flex: 1 }}><Text style={s.text}>{x.browser} · {x.os}</Text><Text style={s.muted}>{x.ip ?? ""} {x.last_seen ? regional.date(x.last_seen) : ""}</Text></View>
                  {x.current ? <Tag label={t("thisDevice")} color={c.success} /> : <Link danger title={t("end")} onPress={() => act.run(() => api.call(`/auth/sessions/${x.id}`, undefined, "DELETE"), reload)} />}
                </View>
              ))}
            </View>
            <ConnectedAppsPanel refreshKey={profile} />
            <DevicePanel />
            <AccountExport />
            <AccountControls username={profile.username} hasPassword={profile.has_password} signOut={signOut} />
          </>
        );
      }}
    </Page>
  );
}

const STATUS = { open: c.warning, answered: c.success, closed: c.muted };

export function Support() {
  const { api, t, regional } = useApp();
  const { push } = useNav();
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const selection = useSupportFiles();
  const [category, setCategory] = useState("");
  const act = useAction();
  return (
    <Page get={() => api.call<{ results: Ticket[]; categories: { value: string; label: string }[] }>("/support/tickets")} deps={[api]}>
      {(d, reload) => {
        const chosen = category || d.categories[0]?.value || "";
        return (
          <>
            <Head title={t("support")} />
            {d.results.length === 0 && <Text style={s.muted}>{t("noTickets")}</Text>}
            {d.results.map((x) => <Item key={x.id} title={x.subject} sub={regional.date(x.updated_at)} right={<Tag label={t(`tk.${x.status}`)} color={STATUS[x.status]} />} onPress={() => push({ name: "ticket", id: x.id })} />)}
            <View style={s.card}>
              <Text style={s.bold}>{t("newTicket")}</Text>
              <Pills value={chosen} onChange={setCategory} items={d.categories.map((x) => ({ id: x.value, label: x.label }))} />
              <Field label={t("subject")} value={subject} onChangeText={setSubject} maxLength={120} />
              <Field label={t("message")} value={body} onChangeText={setBody} multiline style={{ minHeight: 100, textAlignVertical: "top" }} />
              <SupportFilePicker selection={selection} disabled={act.busy} />
              <Button title={t("send")} disabled={act.busy || selection.busy || !subject.trim() || !body.trim()} onPress={() => act.run(() => submitSupportMessage(api, { subject, category: chosen, body }, selection.files), () => { selection.clear(); setSubject(""); setBody(""); reload(); })} />
              {act.note}
            </View>
          </>
        );
      }}
    </Page>
  );
}

export function TicketPage({ id }: { id: number }) {
  const { api, t, regional } = useApp();
  const [body, setBody] = useState("");
  const selection = useSupportFiles();
  const act = useAction();
  return (
    <Page get={() => api.call<SupportThread>(`/support/tickets/${id}`)} deps={[api, id]}>
      {(d, reload) => (
        <>
          <Head title={d.subject} />
          <Tag label={t(`tk.${d.status}`)} color={STATUS[d.status]} />
          {d.messages.map((m) => (
            <View key={m.id} style={[s.card, m.from_staff && { borderColor: c.primary }]}>
              {m.from_staff && <Text style={[s.muted, { color: c.primary }]}>{t("team_")}</Text>}
              <SupportFiles id={id} files={m.attachments} />
              <Text style={s.text}>{m.body}</Text><Text style={s.muted}>{regional.dateTime(m.at)}</Text>
            </View>
          ))}
          <Field label={t("reply")} value={body} onChangeText={setBody} multiline />
          <SupportFilePicker selection={selection} disabled={act.busy} />
          <Button title={t("send")} disabled={act.busy || selection.busy || !body.trim()} onPress={() => act.run(() => submitSupportMessage(api, { body }, selection.files, id), () => { selection.clear(); setBody(""); reload(); })} />
          {d.status !== "closed" && <Button quiet title={t("closeTicket")} onPress={() => act.run(() => api.call(`/support/tickets/${id}`, { close: true }), reload)} />}
          {act.note}
        </>
      )}
    </Page>
  );
}

function BillingHistory({ history }: { history: unknown }) {
  const { t, regional } = useApp();
  const [requested, setRequested] = useState(1);
  const { page, pages, rows } = billingHistoryPage(billingHistory(history), requested);
  if (page !== requested) setRequested(page);
  return (
    <View style={s.card}>
      <Text accessibilityRole="header" style={s.bold}>{t("billing.history")}</Text>
      {rows.length === 0 && <Text style={s.muted}>{t("billing.noHistory")}</Text>}
      {rows.map(({ id, kind, days, date }) => (
        <View key={id} style={{ gap: 3, borderTopWidth: 1, borderTopColor: c.line, paddingTop: 8 }}>
          <Text style={s.text}>{t(`billing.${kind}`)}</Text>
          {date !== null && <Text style={s.muted}>{regional.dateTime(date)}</Text>}
          {days !== null && <Text style={s.muted}>{t("billing.days", { n: regional.number(days, { signDisplay: "always" }) })}</Text>}
        </View>
      ))}
      {pages > 1 && (
        <View style={[s.row, { flexWrap: "wrap", justifyContent: "space-between" }]}>
          <Button quiet compact title={t("m.prevPage")} onPress={() => setRequested(page - 1)} disabled={page === 1} />
          <Text style={s.muted} accessibilityLiveRegion="polite">{t("billing.page", { current: regional.number(page), total: regional.number(pages) })}</Text>
          <Button quiet compact title={t("m.nextPage")} onPress={() => setRequested(page + 1)} disabled={page === pages} />
        </View>
      )}
    </View>
  );
}

function BillingPlanComparison({ plans }: { plans: unknown }) {
  const { t, regional } = useApp();
  const quotas = billingQuotas(plans);
  if (!quotas.length) return null;
  const formatLimit = (key: string, limit: number | null) => {
    if (limit === null) return "—";
    if (key === "storage_bytes") return formatStorageBytes(limit, regional.number);
    const number = regional.number(limit);
    return key === "ai_budget_x" ? `${number}×` : number;
  };
  return (
    <View style={s.card}>
      <Text accessibilityRole="header" style={s.bold}>{t("billing.compare")}</Text>
      {quotas.map(({ key, free, pro }) => (
        <View key={key} style={{ gap: 3, borderTopWidth: 1, borderTopColor: c.line, paddingTop: 8 }}>
          <Text style={s.text}>{t(`billing.${key}`)}</Text>
          <View style={[s.row, { flexWrap: "wrap" }]}>
            <Text style={s.muted}>{t("billing.free")} · {formatLimit(key, free)}</Text>
            <Text style={s.muted}>Pro · {formatLimit(key, pro)}</Text>
          </View>
        </View>
      ))}
    </View>
  );
}

function BillingPanel({ data, recordMutation }: {
  data: BillingSnapshot;
  recordMutation: ReturnType<typeof createBillingSnapshots>["recordMutation"];
}) {
  const { api, t, regional } = useApp();
  const token = api.token;
  const action = useMemo(() => createBillingAction(api, token), [api, token]);
  useLayoutEffect(() => () => action.cancel(), [action]);

  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [saved, setSaved] = useState<BillingSnapshot | null>(null);
  const current = newestBilling(data, saved);
  const subscription = current.subscription;
  const tier = operatorQueueTier(current.operator_queue_tier);
  const queueTier = tier === "free" ? t("billing.free")
    : tier === "pro" ? "Pro" : tier === "team" ? t("billing.queueTeam") : null;
  const periodEnd = billingDate(subscription?.period_end);

  function update(selection: BillingAction) {
    void action.run(selection, {
      start: () => { setBusy(true); setFailed(false); },
      success: (billing) => {
        setSaved(recordMutation(billing));
        if (selection.kind === "promo") setCode("");
        setBusy(false);
      },
      fail: () => { setBusy(false); setFailed(true); },
    });
  }

  return (
    <>
      <Head title={t("pro")} />
      <View style={s.card}>
        <Text style={s.muted}>{t("yourPlan")}</Text>
        <Text style={s.h1}>{current.plan === "free" ? t("billing.free") : "Pro"}</Text>
        {queueTier && <Text style={s.muted}>{t("billing.operatorQueueTier", { tier: queueTier })}</Text>}
        {subscription?.active && <>
          {periodEnd && <Text style={s.muted}>{t("until", { d: regional.date(periodEnd) })}</Text>}
          <Button quiet disabled={busy} title={t(subscription.cancel_at_period_end ? "resumeRenew" : "cancelRenew")}
            onPress={() => update({ kind: subscription.cancel_at_period_end ? "resume" : "cancel" })} />
        </>}
      </View>
      <BillingPlanComparison plans={current.plans} />
      <Field label={t("promo")} value={code} onChangeText={setCode} autoCapitalize="characters" editable={!busy} maxLength={32} />
      <Button title={t("redeem")} disabled={busy || code.trim().length < 3}
        onPress={() => update({ kind: "promo", code: code.trim() })} />
      {failed && <Text accessibilityRole="alert" style={s.error}>{t("billing.failed")}</Text>}
      <Text style={s.muted}>{t("noPay")}</Text>
      <BillingHistory history={current.history} />
    </>
  );
}

export function Pro() {
  const { api } = useApp();
  const token = api.token;
  const snapshots = useMemo(createBillingSnapshots, [api, token]);
  return (
    <Page get={(signal) => snapshots.read(() => api.call<unknown>("/billing", undefined, "GET", signal), signal)}
      deps={[api, snapshots]}>
      {(data) => <BillingPanel data={data} recordMutation={snapshots.recordMutation} />}
    </Page>
  );
}
