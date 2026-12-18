"use client";

import { Activity, ArrowRight, ArrowUpRight, Crosshair, Handshake, History, Trophy } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useAccount } from "@/components/AppShell";
import { call, getToken, type MatchListDto } from "@/lib/api";
import { mapLabel } from "@/lib/data";
import { useI18n } from "@/lib/i18n";
import { personalRecords, recordMetrics } from "@/lib/personal-records";
import { useRegionalFormats } from "@/lib/RegionalContext";

const copy = {
  en: { title: "Personal records", lead: "Your best single-match performances from analyzed replays.", kills: "Most kills", assists: "Most assists", rating: "Highest rating", kd: "Best K/D", history: "Recent personal results", more: "Load older matches", partial: "Records from the matches loaded so far.", empty: "No analyzed matches where you played yet.", other: "The analyzed replays don’t include a player line linked to your account.", load: "Loading records…", failed: "Could not load match records.", match: "My matches" },
  uz: { title: "Shaxsiy rekordlar", lead: "Tahlil qilingan demolardagi eng yaxshi match natijalaringiz.", kills: "Eng ko‘p kill", assists: "Eng ko‘p assist", rating: "Eng yuqori reyting", kd: "Eng yaxshi K/D", history: "Oxirgi shaxsiy natijalar", more: "Avvalgi matchlarni yuklash", partial: "Rekordlar hozirgacha yuklangan matchlar asosida.", empty: "Siz qatnashgan tahlil qilingan matchlar hali yo‘q.", other: "Tahlil qilingan demolarda akkauntingizga bog‘langan o‘yinchi statistikasi yo‘q.", load: "Rekordlar yuklanmoqda…", failed: "Match rekordlarini yuklab bo‘lmadi.", match: "Matchlarim" },
  ru: { title: "Личные рекорды", lead: "Ваши лучшие результаты в отдельных проанализированных матчах.", kills: "Больше всего убийств", assists: "Больше всего передач", rating: "Наивысший рейтинг", kd: "Лучший K/D", history: "Последние личные результаты", more: "Загрузить более ранние матчи", partial: "Рекорды по уже загруженным матчам.", empty: "Проанализированных матчей с вашим участием пока нет.", other: "В проанализированных демо нет статистики игрока, привязанной к вашему аккаунту.", load: "Загрузка рекордов…", failed: "Не удалось загрузить рекорды матчей.", match: "Мои матчи" },
};
const icons = { kills: Crosshair, assists: Handshake, rating: Trophy, kd: Activity };
const control = "inline-flex min-h-11 items-center justify-center gap-2 rounded-lg border border-line bg-bg/60 px-4 py-2 text-sm font-semibold hover:border-cyan/60 disabled:opacity-50";

export default function PersonalRecordsPage() {
  const { sessionEpoch } = useAccount();
  return <Records key={sessionEpoch} />;
}

function Records() {
  const { t, lang } = useI18n();
  const format = useRegionalFormats();
  const text = lang === "uz" || lang === "ru" ? copy[lang] : copy.en;
  const [rows, setRows] = useState<MatchListDto[]>([]);
  const [selection, setSelection] = useState({ page: 1, attempt: 0 });
  const [hasMore, setHasMore] = useState(false);
  const [status, setStatus] = useState<"loading" | "ready" | "error" | "signin">("loading");
  const { best, played } = useMemo(() => personalRecords(rows), [rows]);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setStatus("signin");
      return;
    }
    const controller = new AbortController();
    const page = selection.page;
    setStatus("loading");
    call<{ results: MatchListDto[]; next: string | null }>(page === 1 ? "/matches" : `/matches?page=${page}`, {
      signal: controller.signal, cache: "no-store", headers: { Authorization: `Token ${token}` },
    }).then((data) => {
      if (controller.signal.aborted || getToken() !== token) return;
      setRows((previous) => page === 1 ? data.results : [...previous, ...data.results]);
      setHasMore(Boolean(data.next));
      setStatus("ready");
    }).catch((error: { status?: number }) => {
      if (controller.signal.aborted || getToken() !== token) return;
      if (error.status === 401 || error.status === 403) {
        setRows([]);
        setStatus("signin");
      } else setStatus("error");
    });
    return () => controller.abort();
  }, [selection]);

  return (
    <div className="space-y-5 sm:space-y-6">
      <header className="card-glow relative isolate overflow-hidden p-5 sm:p-8">
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top_right,_#22d3ee26,_transparent_65%),radial-gradient(ellipse_at_bottom_left,_#855cff24,_transparent_70%)]" />
        <Trophy aria-hidden="true" size={164} strokeWidth={1} className="pointer-events-none absolute right-10 top-1/2 -z-10 hidden -translate-y-1/2 rotate-[-12deg] text-cyan/[0.08] sm:block" />
        <div className="flex items-start gap-4">
          <span className="grid size-12 shrink-0 place-items-center rounded-xl bg-cyan/10 text-cyan ring-1 ring-cyan/25 sm:size-14"><Trophy aria-hidden="true" size={24} /></span>
          <div className="min-w-0">
            <h1 className="text-2xl font-bold tracking-tight sm:text-4xl">{text.title}</h1>
            <p className="mt-2 max-w-lg text-sm leading-6 text-muted">{text.lead}</p>
          </div>
        </div>
      </header>

      {status === "signin" ? (
        <div className="card space-y-3 p-5"><p className="text-sm text-muted">{t("an.signin")}</p><Link className={control} href="/login">{t("login.title")}</Link></div>
      ) : (
        <>
          {played.length > 0 && <>
            <section aria-label={text.title} className="grid grid-cols-1 gap-3 min-[370px]:grid-cols-2 xl:grid-cols-4">
              {recordMetrics.map((metric) => {
                const record = best[metric];
                const Icon = icons[metric];
                const digits = metric === "rating" || metric === "kd" ? 2 : 0;
                return <article key={metric} className="card min-w-0 p-4 sm:p-5">
                  <span className="mb-3 grid size-9 place-items-center rounded-lg bg-primary/15 text-violet-200 ring-1 ring-primary/25"><Icon size={17} aria-hidden="true" /></span>
                  <h2 className="text-sm font-medium leading-snug text-muted">{text[metric]}</h2>
                  <p className="mt-2 font-mono text-3xl font-semibold tabular-nums">
                    {record ? format.number(record.value, { minimumFractionDigits: digits, maximumFractionDigits: digits }) : "—"}
                  </p>
                  {record && <Link href={`/matches/${record.match.id}`} prefetch={false}
                    className="mt-3 inline-flex min-h-9 max-w-full items-center gap-2 rounded text-sm font-semibold text-cyan hover:text-ink">
                    <span className="truncate">{mapLabel(record.match.map_name)}</span><ArrowUpRight aria-hidden="true" className="size-4 shrink-0" />
                  </Link>}
                </article>;
              })}
            </section>
            <section className="card overflow-hidden">
              <h2 className="flex items-center gap-2 border-b border-line p-4 text-base font-semibold sm:px-5">
                <History aria-hidden="true" className="size-5 text-cyan" />{text.history}
              </h2>
              <ul className="divide-y divide-line/75">
                {played.slice(0, 6).map((match) => (
                  <li key={match.id}>
                    <Link href={`/matches/${match.id}`} prefetch={false} className="grid min-h-14 grid-cols-[minmax(0,1fr)_auto_auto] items-center gap-3 px-4 py-3 hover:bg-elevated/60 sm:px-5">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold">{mapLabel(match.map_name)}</p>
                        {match.played_at && <p className="text-xs text-muted">{format.date(match.played_at, { dateStyle: "medium" })}</p>}
                      </div>
                      <p className="font-mono text-sm tabular-nums text-muted">
                        {[match.mine.kills, match.mine.deaths, match.mine.assists].map((value) => Number.isFinite(value) ? format.number(value) : "—").join("/")}
                      </p>
                      <ArrowRight aria-hidden="true" className="size-4 shrink-0 text-cyan" />
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          </>}
          {status === "loading" && <p role="status" className="card p-5 text-sm text-muted">{text.load}</p>}
          {status === "error" && <div role="alert" className="card flex flex-wrap items-center justify-between gap-3 p-5">
            <p className="text-sm text-muted">{text.failed}</p>
            <button type="button" className={control} onClick={() => setSelection((value) => ({ ...value, attempt: value.attempt + 1 }))}>{t("r3.retry")}</button>
          </div>}
          {status === "ready" && !played.length && <div className="card flex min-h-48 flex-col items-center justify-center gap-4 p-5 text-center sm:p-8">
            <Crosshair aria-hidden="true" className="size-7 text-cyan" />
            <p className="max-w-sm text-sm text-muted">{rows.length ? text.other : text.empty}</p>
            <Link href="/matches" className={control}>{text.match}<ArrowRight aria-hidden="true" className="size-4" /></Link>
          </div>}
          {hasMore && <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-muted">{text.partial}</p>
            <button type="button" className={control} disabled={status !== "ready"}
              onClick={() => { setStatus("loading"); setSelection({ page: selection.page + 1, attempt: 0 }); }}>{text.more}</button>
          </div>}
        </>
      )}
    </div>
  );
}
