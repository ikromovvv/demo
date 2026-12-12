"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { getCareerCoach, getToken, type CareerCoach } from "@/lib/api";
import { CoachChat } from "@/components/CoachPanel";
import { useT } from "@/lib/i18n";

export default function CoachPage() {
  const t = useT();
  const [d, setD] = useState<CareerCoach | null>(null);
  const [anon, setAnon] = useState(false);
  useEffect(() => {
    if (!getToken()) return setAnon(true);
    getCareerCoach().then(setD).catch(() => setAnon(true));
  }, []);
  if (anon) return <p className="card p-6 text-muted">{t("an.signin")}</p>;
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
              <ol className="mt-3 space-y-3">
                {d.plan.map((p, i) => (
                  <li key={p.id} className="flex gap-3">
                    <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-primary text-sm font-bold text-white">{i + 1}</span>
                    <div>
                      <p className="font-semibold">{t(`coach.${p.id}.t` as never)} <span className="text-xs font-normal text-muted">· {t("coach.inMatches", { n: p.matches, of: p.of })}</span></p>
                      <p className="text-sm text-muted">{t(`coach.${p.id}.d` as never)}</p>
                    </div>
                  </li>
                ))}
              </ol>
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
