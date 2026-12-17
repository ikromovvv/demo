"use client";

import { useState, type FormEvent } from "react";
import type { FixtureScore, TFixture } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { canReportScore, parseFixtureScore } from "@/lib/tournamentScores";

export function TournamentScore({ fixture, running, owner, busy, submit }: {
  fixture: TFixture; running: boolean; owner: boolean; busy: boolean;
  submit: (score: FixtureScore, resolve?: boolean) => void;
}) {
  const t = useT();
  const [a, setA] = useState(fixture.score_a?.toString() ?? "");
  const [b, setB] = useState(fixture.score_b?.toString() ?? "");
  const score = parseFixtureScore(a, b);
  const status = fixture.score_status;
  if (!status || fixture.bye || !fixture.a || !fixture.b) return null;
  const active = running && fixture.winner === null;
  const reports = active && canReportScore(fixture);
  const resolves = active && owner;
  const matchesReport = score?.score_a === fixture.score_a && score?.score_b === fixture.score_b;

  function submitReport(event: FormEvent) {
    event.preventDefault();
    if (!busy && reports && score) submit(score);
  }

  return (
    <div className="space-y-2 px-2 pb-1">
      {status !== "none" && (
        <div className="text-xs text-muted" aria-live="polite">
          {t(`tn.score.${status}`)}
          {fixture.score_a != null && fixture.score_b != null && <span className="ml-1 font-mono">{fixture.score_a}–{fixture.score_b}</span>}
          {status === "disputed" && fixture.counter_a != null && fixture.counter_b != null && (
            <span className="ml-1 font-mono">/ {fixture.counter_a}–{fixture.counter_b}</span>
          )}
        </div>
      )}
      {(reports || resolves) && (
        <form className="space-y-2" onSubmit={submitReport}>
          <div className="grid grid-cols-2 gap-2">
            {[{ side: "A", name: fixture.a.name, value: a, set: setA }, { side: "B", name: fixture.b.name, value: b, set: setB }].map(({ side, name, value, set }) => (
              <label key={side} className="min-w-0 text-xs">
                <span className="block [overflow-wrap:anywhere]">{side} · {name}</span>
                <input aria-label={t("tn.scoreFor", { name, side })} type="text" inputMode="numeric" maxLength={2} pattern="[0-9]{1,2}"
                  value={value} onChange={(event) => set(event.target.value)} required disabled={busy}
                  className="mt-1 min-h-10 w-full rounded border border-line bg-surface px-2 text-sm" />
              </label>
            ))}
          </div>
          {!score && a && b && <p className="text-xs text-muted">{t("tn.invalidScore")}</p>}
          {reports && <button type="submit" disabled={busy || !score}
            className="min-h-10 w-full rounded bg-primary px-2 text-xs font-semibold text-white disabled:opacity-50">
            {t(status === "pending" ? matchesReport ? "tn.confirmScore" : "tn.disputeScore" : "tn.reportScore")}
          </button>}
          {resolves && <button type="button" disabled={busy || !score}
            onClick={() => score && window.confirm(t("tn.confirmResolve", { a, b })) && submit(score, true)}
            className="min-h-10 w-full rounded border border-line px-2 text-xs disabled:opacity-50">{t("tn.resolveScore")}</button>}
        </form>
      )}
    </div>
  );
}
