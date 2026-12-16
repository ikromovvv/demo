"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { getCareerCoach, getToken, saveDrillProgress, type CareerCoach, type DrillProgress } from "@/lib/api";
import { useAccount } from "@/components/AppShell";
import { completedPlanDrills, confirmDrillProgress } from "@/lib/drillProgress";
import { CoachChat } from "@/components/CoachPanel";
import { useT } from "@/lib/i18n";

export default function CoachPage() {
  const { sessionEpoch } = useAccount();
  return <CoachContent key={sessionEpoch} />;
}

function CoachContent() {
  const t = useT();
  const [d, setD] = useState<CareerCoach | null>(null);
  const [anon, setAnon] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [completed, setCompleted] = useState<Set<string> | null>(null);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "failed">("idle");
  const [failedProgress, setFailedProgress] = useState<DrillProgress | null>(null);
  const pendingSave = useRef<AbortController | null>(null);
  const isCurrentSession = useRef<() => boolean>(() => false);

  useEffect(() => {
    const controller = new AbortController();
    setLoadFailed(false);
    try {
      const token = getToken();
      if (!token) {
        setAnon(true);
        return;
      }
      const isCurrent = () => {
        try { return !controller.signal.aborted && getToken() === token; }
        catch { return false; }
      };
      isCurrentSession.current = isCurrent;
      getCareerCoach(controller.signal).then((data) => {
        if (!isCurrent()) return;
        setCompleted(completedPlanDrills(data.plan, data.completed_drills));
        setD(data);
      }).catch((error: { status?: number }) => {
        if (!isCurrent()) return;
        if (error.status === 401 || error.status === 403) setAnon(true);
        else setLoadFailed(true);
      });
    } catch {
      setLoadFailed(true);
    }
    return () => controller.abort();
  }, [attempt]);

  useEffect(() => () => pendingSave.current?.abort(), []);

  async function saveProgress(progress: DrillProgress) {
    if (!completed || pendingSave.current || !isCurrentSession.current()) return;
    const controller = new AbortController();
    pendingSave.current = controller;
    setSaveState("saving");
    setFailedProgress(null);
    try {
      const confirmed = await saveDrillProgress(progress, controller.signal);
      if (controller.signal.aborted || !isCurrentSession.current()) return;
      setCompleted(confirmDrillProgress(completed, progress, confirmed));
      setSaveState("saved");
    } catch {
      if (controller.signal.aborted || !isCurrentSession.current()) return;
      setSaveState("failed");
      setFailedProgress(progress);
    } finally {
      pendingSave.current = null;
    }
  }

  if (anon) return <p className="card p-6 text-muted">{t("an.signin")}</p>;
  if (loadFailed) return (
    <div className="card space-y-2 p-6">
      <p role="alert">{t("coach.progress.loadFailed")}</p>
      <button type="button" className="min-h-11 rounded-lg border border-line px-3 text-sm"
        onClick={() => setAttempt((n) => n + 1)}>{t("coach.progress.retry")}</button>
    </div>
  );
  if (!d) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;
  const link = (ids: number[]) => ids.slice(0, 6).map((id, i) => <Link key={id} href={`/matches/${id}`} className="text-primary hover:underline">{i ? ", " : ""}#{id}</Link>);
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">{t("coach.title")}</h1>
        <p className="text-sm text-muted">{t("coach.note")}</p>
      </header>

      {!d.enough_data ? (
        <p className="card p-6 text-muted">{t("coach.needMore", { n: d.analysed })}</p>
      ) : (
        <>
          <section aria-labelledby="plan" className="card-glow p-5">
            <h2 id="plan" className="font-semibold">{t("coach.plan")}</h2>
            {d.plan.length ? (
              <>
                {completed && (
                  <p className="mt-1 text-xs text-muted">
                    {t("coach.progress.count", { n: completed.size, total: d.plan.length })}
                  </p>
                )}
                <ol className="mt-3 space-y-3">
                  {d.plan.map((p) => {
                    const name = t(`coach.${p.id}.t` as never);
                    return (
                      <li key={p.id} className="rounded-lg border border-line p-3">
                        <p className="font-semibold">{name} <span className="text-xs font-normal text-muted">· {t("coach.inMatches", { n: p.matches, of: p.of })}</span></p>
                        <p className="text-sm text-muted">{t(`coach.${p.id}.d` as never)}</p>
                        {completed && (
                          <label className="inline-flex min-h-11 items-center gap-2 text-sm">
                            <input type="checkbox" className="size-4 accent-primary" checked={completed.has(p.id)}
                              aria-label={t("coach.progress.checkbox", { name })} disabled={saveState === "saving"}
                              onChange={(event) => void saveProgress({ id: p.id, completed: event.target.checked })} />
                            {t("coach.progress.checkLabel")}
                          </label>
                        )}
                      </li>
                    );
                  })}
                </ol>
                <p role="status" className="mt-1 text-sm text-muted">
                  {saveState !== "idle" && t(`coach.progress.${saveState}`)}
                </p>
                {failedProgress && (
                  <button type="button" className="min-h-11 rounded-lg border border-line px-3 text-sm"
                    onClick={() => void saveProgress(failedProgress)}>{t("coach.progress.retry")}</button>
                )}
              </>
            ) : <p className="mt-2 text-sm text-muted">{t("coach.noPlan", { n: d.analysed })}</p>}
          </section>

          <CoachChat />

          {[{ key: "issues", title: t("coach.issues"), list: d.issues }, { key: "strengths", title: t("coach.strengths"), list: d.strengths }].map((g) => (
            <section key={g.key} aria-label={g.title} className="card p-5">
              <h2 className="font-semibold">{g.title}</h2>
              {g.list.length ? (
                <ul className="mt-2 divide-y divide-line">
                  {g.list.map((r) => (
                    <li key={r.id} className="py-2.5 text-sm">
                      <p className="font-semibold">{t(`coach.${r.id}.t` as never)} <span className="font-normal text-muted">· {t("coach.inMatches", { n: r.matches, of: r.of })}</span></p>
                      <p className="text-xs text-muted">{t("coach.examples")}: {link(r.match_ids)}</p>
                    </li>
                  ))}
                </ul>
              ) : <p className="mt-2 text-sm text-muted">{t("coach.none")}</p>}
            </section>
          ))}
        </>
      )}
    </div>
  );
}
