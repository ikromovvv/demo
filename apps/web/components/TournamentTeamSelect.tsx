"use client";

import { useEffect, useState } from "react";
import { listTeams, type TeamRow } from "@/lib/api";
import { useT } from "@/lib/i18n";

export function TournamentTeamSelect({ value, onChange, disabled }: {
  value: number | undefined; onChange: (team: number | undefined) => void; disabled?: boolean;
}) {
  const t = useT();
  const [teams, setTeams] = useState<TeamRow[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    listTeams(controller.signal).then(({ results }) => {
      if (controller.signal.aborted) return;
      setTeams(results.filter((team) => team.role === "owner"));
      setState("ready");
    }).catch(() => {
      if (!controller.signal.aborted) setState("error");
    });
    return () => controller.abort();
  }, [attempt]);

  return (
    <div className="space-y-1">
      <label className="block text-sm">
        {t("tn.chooseTeam")}
        <select value={value ?? ""} required disabled={disabled || state !== "ready" || !teams.length}
          onChange={(event) => onChange(event.target.value ? Number(event.target.value) : undefined)}
          className="mt-1 block min-h-11 w-full rounded-lg border border-line bg-surface px-3">
          <option value="">{t("tn.teamPlaceholder")}</option>
          {teams.map(({ id, name }) => <option key={id} value={id}>{name} (#{id})</option>)}
        </select>
      </label>
      {state === "loading" && <p role="status" className="text-xs text-muted">{t("mp.loading")}</p>}
      {state === "error" && <button type="button" disabled={disabled} onClick={() => {
        setState("loading");
        setAttempt((n) => n + 1);
      }} className="min-h-11 text-sm text-primary">{t("tn.retryTeams")}</button>}
      {state === "ready" && !teams.length && <p className="text-xs text-muted">{t("tn.noOwnedTeams")}</p>}
    </div>
  );
}
