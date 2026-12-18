import { useLayoutEffect, useMemo, useState } from "react";
import { Pressable, Text, View } from "react-native";
import { createAlertReadAction, notificationMatch, type AlertRead } from "../alertActions";
import type { Notif } from "../api";
import { notifKey } from "../i18n";
import { refreshNotifications } from "../live";
import { Button, c, Page, s, Tag, useApp } from "../ui";

const LIVE = ["notifications"] as const;

type NotificationList = { results: Notif[]; unread: number };
type Selection = { payload: AlertRead; match: number | null };

function AlertList({ data }: { data: NotificationList }) {
  const { api, t, openMatch, regional } = useApp();
  const token = api.token;
  const action = useMemo(() => createAlertReadAction(
    api.readNotifications,
    (signal) => api.isCurrentToken(token, signal),
  ), [api, token]);
  useLayoutEffect(() => () => action.cancel(), [action]);

  const [pending, setPending] = useState<Selection | null>(null);
  const [failed, setFailed] = useState<Selection | null>(null);
  const [confirmed, setConfirmed] = useState<{ ids: ReadonlySet<number>; source: NotificationList; unread: number } | null>(null);

  function mark(selection: Selection) {
    void action.run(selection.payload, {
      start: () => {
        setPending(selection);
        setFailed(null);
      },
      success: (unread) => {
        const payload = selection.payload;
        setConfirmed((previous) => ({
          ids: new Set(data.results.filter(({ id }) =>
            "all" in payload || payload.read.includes(id) || previous?.ids.has(id)).map(({ id }) => id)),
          source: data,
          unread,
        }));
        setPending(null);
        refreshNotifications(api, token);
        if (selection.match !== null) openMatch(selection.match);
      },
      fail: () => {
        setPending(null);
        setFailed(selection);
      },
    });
  }

  const unread = confirmed?.source === data ? confirmed.unread : data.unread;
  return (
    <>
      <View style={s.row}>
        <Text style={s.h1} accessibilityRole="header">{t("alerts")}</Text>
        {unread > 0 && <Button quiet title={t("readAll")} disabled={!!pending} onPress={() => mark({ payload: { all: true }, match: null })} />}
      </View>
      {failed && <View style={s.card}>
        <Text accessibilityRole="alert" style={s.error}>{t("alerts.readFailed")}</Text>
        <Button quiet title={t("retry")} onPress={() => mark(failed)} />
      </View>}
      {data.results.length === 0 && <Text style={s.muted}>{t("noAlerts")}</Text>}
      {data.results.map((n) => {
        const match = notificationMatch(n.url);
        const read = n.read || confirmed?.ids.has(n.id);
        const title = t(notifKey(n.kind));
        const date = regional.dateTime(n.created_at);
        const content = <>
          <View style={[s.row, { flexWrap: "wrap" }]}>
            <Text style={s.text}>{title}</Text>
            {!read && <Tag label={t("alerts.unread")} color={c.primary} />}
          </View>
          <Text style={s.muted}>{date}</Text>
        </>;
        if (read && match === null) return <View style={s.card} key={n.id}>{content}</View>;
        const busy = !!pending && ("all" in pending.payload || pending.payload.read.includes(n.id));
        return (
          <Pressable key={n.id}
            accessibilityRole="button"
            accessibilityLabel={read ? `${title}, ${date}` : `${title}, ${date}, ${t("alerts.unread")}`}
            accessibilityHint={read ? t("open") : t("alerts.markRead")}
            accessibilityState={{ disabled: !!pending, busy }}
            disabled={!!pending}
            onPress={() => {
              if (!api.isCurrentToken(token)) return;
              if (!read) mark({ payload: { read: [n.id] }, match });
              else if (match !== null) openMatch(match);
            }}
            style={({ pressed }) => [s.card, !read && { borderColor: c.primary }, (pressed || busy) && { opacity: 0.65 }]}>
            {content}
          </Pressable>
        );
      })}
    </>
  );
}

export function Alerts() {
  const { api } = useApp();
  return (
    <Page get={api.notifications} deps={[api]} live={LIVE} every={() => 60_000}>
      {(data) => <AlertList data={data} />}
    </Page>
  );
}
