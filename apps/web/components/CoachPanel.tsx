"use client";

import { useEffect, useId, useMemo, useState } from "react";
import { chatCoach, explainMatch, getMatchCoach, type ChatTurn, type Finding, type MatchCoach, type RoundCoachAnalysis } from "@/lib/api";
import { useI18n, useT } from "@/lib/i18n";
import { chooseCoachRound, coachEventTime, coachTimeFormat } from "@/lib/roundCoach";
import { useAccount } from "./AppShell";

/** Localized text for an AI failure: the server sends a machine code; fall back to its own message. */
export function aiError(e: unknown, t: ReturnType<typeof useT>): string {
  const code = (e as { code?: string }).code;
  return code && ["budget", "unavailable", "refused", "busy", "ai_unsafe"].includes(code) ? t(`ai.err.${code}` as never) : (e as Error).message;
}

export function AiNote({ matchId, canExplain }: { matchId: string; canExplain: boolean }) {
  const t = useT();
  const { lang } = useI18n();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [money, setMoney] = useState<{ spent_usd: number; budget_usd: number } | null>(null);
  const [shaky, setShaky] = useState<string[]>([]);
  if (!canExplain) return null;
  const run = () => {
    setBusy(true); setErr("");
    explainMatch(matchId, lang).then((r) => { setText(r.text); setMoney(r); setShaky(r.ungrounded ?? []); }).catch((e) => setErr(aiError(e, t))).finally(() => setBusy(false));
  };
  return (
    <div className="mt-3 border-t border-line pt-3">
      {!text && <button onClick={run} disabled={busy} className="rounded-lg border border-primary px-3 py-1.5 text-sm font-semibold text-primary hover:bg-primary/10 disabled:opacity-50">{busy ? t("ai.thinking") : t("ai.explain")}</button>}
      {err && <p role="alert" className="mt-2 text-sm text-error">{err}</p>}
      {text && (
        <div aria-live="polite">
          <p className="whitespace-pre-wrap text-sm">{text}</p>
          {shaky.length > 0 && <p role="note" className="mt-1.5 text-xs text-warning">{t("ai.shaky", { n: shaky.join(", ") })}</p>}
          <p className="mt-1.5 text-[11px] text-muted">{t("ai.label")}{money ? ` · ${t("ai.spent", { s: money.spent_usd.toFixed(3), b: money.budget_usd.toFixed(2) })}` : ""}</p>
        </div>
      )}
    </div>
  );
}

export function CoachChat() {
  const t = useT();
  const { lang } = useI18n();
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [money, setMoney] = useState<{ spent_usd: number; budget_usd: number } | null>(null);
  const send = () => {
    const q = msg.trim();
    if (!q || busy) return;
    setBusy(true); setErr(""); setMsg("");
    const history = turns;
    setTurns([...history, { role: "user", content: q }]);
    chatCoach(q, history, lang)
      .then((r) => { setTurns((h) => [...h, { role: "assistant", content: r.reply }]); setMoney(r); })
      .catch((e) => { setErr(aiError(e, t)); setTurns(history); setMsg(q); })
      .finally(() => setBusy(false));
  };
  return (
    <section aria-labelledby="chat" className="card p-5">
      <h2 id="chat" className="font-semibold">{t("ai.chatTitle")}</h2>
      <p className="mb-3 text-xs text-muted">{t("ai.chatNote")}</p>
      <ul className="space-y-2" aria-live="polite">
        {turns.map((m, i) => (
          <li key={i} className={`max-w-[85%] whitespace-pre-wrap rounded-xl px-3 py-2 text-sm ${m.role === "user" ? "ml-auto bg-primary/15" : "bg-elevated"}`}>{m.content}</li>
        ))}
        {busy && <li className="text-sm text-muted">{t("ai.thinking")}</li>}
      </ul>
      {err && <p role="alert" className="mt-2 text-sm text-error">{err}</p>}
      <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); send(); }}>
        <input value={msg} onChange={(e) => setMsg(e.target.value)} maxLength={600} aria-label={t("ai.ask")} placeholder={t("ai.ask")}
          className="min-w-0 flex-1 rounded-lg border border-line bg-surface px-3 py-2 text-sm focus:border-primary focus:outline-none" />
        <button disabled={busy || !msg.trim()} className="rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{t("ai.send")}</button>
      </form>
      {money && <p className="mt-1.5 text-[11px] text-muted">{t("ai.label")} · {t("ai.spent", { s: money.spent_usd.toFixed(3), b: money.budget_usd.toFixed(2) })}</p>}
    </section>
  );
}

export function FindingCard({ f }: { f: Finding }) {
  const t = useT();
  const issue = f.kind === "issue";
  return (
    <li className={`rounded-xl border p-3 ${issue ? "border-warning/40 bg-warning/5" : "border-success/40 bg-success/5"}`}>
      <div className="flex flex-wrap items-center gap-2">
        <span aria-hidden="true">{issue ? "⚠" : "✓"}</span>
        <h3 className="font-semibold">{t(`coach.${f.id}.t` as never)}</h3>
        <span className="rounded bg-elevated px-1.5 py-0.5 text-[10px] font-semibold uppercase text-muted">{t(`coach.conf.${f.confidence}` as never)}</span>
      </div>
      <p className="mt-1 text-sm text-muted">{t(`coach.${f.id}.x` as never, f.params as never)}</p>
      {f.rounds.length > 0 && <p className="mt-1 text-xs text-muted">{t("coach.rounds")}: {f.rounds.map((r) => `R${r}`).join(", ")}</p>}
      {issue && <p className="mt-1.5 text-sm"><span className="font-semibold">{t("coach.drill")}:</span> {t(`coach.${f.id}.d` as never)}</p>}
    </li>
  );
}

function RoundCoach({ rounds }: { rounds: RoundCoachAnalysis[] }) {
  const t = useT();
  const { lang } = useI18n();
  const heading = useId();
  const selector = useId();
  const [selected, setSelected] = useState<number | null>(null);
  const number = useMemo(() => coachTimeFormat(lang), [lang]);
  const current = chooseCoachRound(rounds, selected);
  if (!current) return null;

  return (
    <section aria-labelledby={heading} className="mt-4 border-t border-line pt-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id={heading} className="text-sm font-semibold">{t("coach.round.title")}</h3>
        <label htmlFor={selector} className="sr-only">{t("coach.round.choose")}</label>
        <select id={selector} value={current.round} onChange={(event) => setSelected(Number(event.target.value))}
          className="min-h-10 rounded-lg border border-line bg-surface px-3 text-sm">
          {rounds.map(({ round }) => <option key={round} value={round}>{t("coach.round.label", { n: round })}</option>)}
        </select>
      </div>
      <p aria-live="polite" className="mt-2 text-sm">{t(`coach.round.review.${current.review}`)}</p>
      {current.events.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-2" aria-label={t("coach.round.events")}>
          {current.events.map((event, index) => {
            const time = coachEventTime(event, number);
            return <li key={`${current.round}-${index}`} className="flex flex-wrap items-baseline gap-x-2 rounded-lg bg-elevated px-3 py-2 text-sm">
              <span>{t(`coach.round.event.${event.kind}`)}</span>
              <span className="font-mono text-xs text-muted">{t(time.key, { n: time.n })}</span>
            </li>;
          })}
        </ul>
      )}
    </section>
  );
}

export function MatchCoachPanel({ matchId }: { matchId: string }) {
  const { sessionEpoch } = useAccount();
  return <MatchCoachContent key={`${sessionEpoch}:${matchId}`} matchId={matchId} />;
}

function MatchCoachContent({ matchId }: { matchId: string }) {
  const t = useT();
  const [d, setD] = useState<MatchCoach | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    getMatchCoach(matchId, controller.signal).then((data) => {
      if (!controller.signal.aborted) setD(data);
    }).catch(() => {}); // The match can lack a linked player or available coach data.
    return () => controller.abort();
  }, [matchId]);
  if (!d) return null;
  return (
    <section aria-labelledby="mc" className="card p-5">
      <h2 id="mc" className="font-semibold">{t("coach.matchTitle")}</h2>
      <p className="mb-3 text-xs text-muted">{t("coach.note")}</p>
      {d.findings.length ? (
        <ul className="grid gap-2 md:grid-cols-2">{d.findings.map((f) => <FindingCard key={f.id} f={f} />)}</ul>
      ) : <p className="text-sm text-muted">{t("coach.nothing")}</p>}
      {!d.has_utility && <p className="mt-2 text-xs text-muted">{t("coach.noUtil")}</p>}
      <AiNote matchId={matchId} canExplain={d.findings.length > 0} />
      {d.round_analysis && <RoundCoach rounds={d.round_analysis} />}
    </section>
  );
}
