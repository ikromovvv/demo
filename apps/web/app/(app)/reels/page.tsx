"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Ban, ChevronLeft, ChevronRight, Clapperboard, Flag, Heart, Link2, Loader2, Lock, Send, Users } from "lucide-react";
import { useAccount } from "@/components/AppShell";
import { API_URL, blockUser, call, createTicket, getToken } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { mapLabel } from "@/lib/data";
import { playerProfilePath } from "@/lib/player-navigation";
import { useRegionalFormats } from "@/lib/RegionalContext";

type Audience = "public" | "friends";
type Reel = {
  id: string | null; author: string; author_id: number; map: string; kind: "moment" | "round" | "montage";
  mine: boolean; clip?: number; version?: string; audience?: Audience; hidden?: boolean;
  round: number; duration: number | null; likes: number; liked: boolean; published_at: string | null;
};
type Page = { results: Reel[]; more: boolean; audiences: Audience[] };

const pill = "inline-flex min-h-10 items-center justify-center gap-2 rounded-full bg-elevated px-4 py-2 text-sm font-semibold hover:text-primary disabled:opacity-40";
const action = pill + " aria-pressed:bg-primary/15 aria-pressed:text-primary";

function useCopy() {
  const { lang, t } = useI18n();
  const tr = (uz: string, ru: string, en: string) => lang === "uz" ? uz : lang === "ru" ? ru : en;
  return {
    t, tr,
    kinds: { moment: t("mp.moments"), round: t("clip.round"), montage: t("mont.title") },
    audience: { friends: t("priv.lvl.friends"), public: tr("Barcha foydalanuvchilar", "Все пользователи", "All signed-in users") },
  };
}

export default function ReelsPage() {
  const { sessionEpoch } = useAccount();
  return <Library key={sessionEpoch} />;
}

function Library() {
  const { t, tr, kinds } = useCopy();
  const [token, setToken] = useState<string | null>();
  const [post, setPost] = useState("");
  const [scope, setScope] = useState("mine");
  const [kind, setKind] = useState("");
  const [page, setPage] = useState(1);
  const [index, setIndex] = useState(0);
  const [feed, setFeed] = useState<Page>();
  const [failed, setFailed] = useState(false);
  const [revision, reload] = useState(0);
  const tabs = [
    ["mine", t("tn.mine")], ["latest", tr("Yangi", "Новое", "Latest")],
    ["friends", t("nav.friends")], ["week", tr("Shu hafta", "Эта неделя", "This week")],
  ];
  useEffect(() => {
    setToken(getToken());
    setPost(new URLSearchParams(window.location.search).get("post") ?? "");
  }, []);
  useEffect(() => {
    if (!token || token !== getToken()) return;
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && token === getToken();
    setFailed(false);
    const params = new URLSearchParams(post ? { post } : { scope, kind, page: String(page) });
    call<Page>("/reels?" + params, { signal: controller.signal, cache: "no-store", headers: { Authorization: "Token " + token } })
      .then(data => {
        if (!current()) return;
        setFeed(data);
        setIndex(i => Math.max(0, Math.min(i, data.results.length - 1)));
      }).catch(err => {
        if (!current()) return;
        if (err.status === 401) setToken(null);
        else setFailed(true);
      });
    return () => controller.abort();
  }, [token, scope, kind, page, post, revision]);

  function change(next: string, filter: string) {
    if (post) window.history.replaceState(null, "", "/reels");
    setPost("");
    setScope(next);
    setKind(filter);
    setPage(1);
    setIndex(0);
    setFeed(undefined);
    reload(n => n + 1);
  }
  function move(by: number) {
    if (!feed) return;
    const target = index + by;
    if (target >= 0 && target < feed.results.length) setIndex(target);
    else if (target < 0 ? page > 1 : feed.more) {
      setFeed(undefined);
      setIndex(target < 0 ? Number.MAX_SAFE_INTEGER : 0);
      setPage(n => n + by);
    }
  }
  const item = feed?.results[index];
  return <div className="mx-auto max-w-6xl space-y-5">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="flex items-center gap-3 text-3xl font-extrabold"><Clapperboard className="text-primary" />Reels</h1>
      <Link href="/montage" className={pill}>{t("mont.studio")}</Link>
    </header>
    <nav aria-label="Reels" className="flex flex-wrap gap-2">
      {tabs.map(([key, title]) => <button key={key} className={action} aria-pressed={!post && scope === key}
        onClick={() => change(key, kind)}>{title}</button>)}
      <select className={pill + " ml-auto max-w-full"} value={kind} aria-label={t("ad.filter")} onChange={e => change(scope, e.target.value)}>
        <option value="">{t("ml.all")}</option>
        {Object.entries(kinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select>
    </nav>
    {!post && scope === "week" && <p className="text-sm text-muted">{tr("Dushanbadan beri o‘ynalgan matchlar · Toshkent vaqti", "Матчи с понедельника по времени Ташкента", "Matches played since Monday in Tashkent")} · ♥</p>}
    {token === null ? <Link className={pill} href={"/login?next=" + encodeURIComponent(post ? "/reels?post=" + encodeURIComponent(post) : "/reels")}>{t("dash.signIn")}</Link>
      : failed ? <button className={pill} onClick={() => reload(n => n + 1)}>{t("fr.loadFailed")} · {t("ml.retry")}</button>
      : !feed || !token ? <p role="status">{t("mp.loading")}</p>
      : !item ? <div className="card grid min-h-60 place-content-center justify-items-center gap-4 p-5 text-center">
        <Clapperboard className="text-primary" size={32} />
        <p>{tr("Ko‘rish mumkin bo‘lgan video yo‘q.", "Нет доступных видео.", "No videos available here.")}</p>
        {page > 1 ? <button className={pill} onClick={() => move(-1)}>{t("lb.prev")}</button> :
          !post && scope === "mine" ? <Link href="/montage" className={pill}>{t("mont.studio")}</Link> :
          <button className={pill} onClick={() => change("mine", "")}>{t("tn.mine")}</button>}
      </div> :
      <div className="space-y-4">
        <Player key={item.id ?? item.clip} item={item} token={token} audiences={feed.audiences}
          refresh={() => { setFeed(undefined); reload(n => n + 1); }}
          updated={next => setFeed({ ...feed, results: feed.results.map(r => r === item ? next : r) })} />
        {!post && <div className="flex flex-wrap justify-center gap-2">
          <button className={pill} disabled={!index && page === 1} onClick={() => move(-1)}><ChevronLeft size={17}/>{t("lb.prev")}</button>
          <button className={pill} disabled={index === feed.results.length - 1 && !feed.more} onClick={() => move(1)}>{t("lb.next")}<ChevronRight size={17}/></button>
        </div>}
      </div>}
  </div>;
}

function Player({ item, token, audiences, refresh, updated }: {
  item: Reel; token: string; audiences: Audience[]; refresh: () => void; updated: (next: Reel) => void;
}) {
  const { t, tr, kinds, audience } = useCopy();
  const format = useRegionalFormats();
  const [src, setSrc] = useState("");
  const [failed, setFailed] = useState(false);
  const [attempt, retry] = useState(0);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [reporting, setReporting] = useState(false);
  const active = useRef(false);
  const path = item.mine ? "/reels/clips/" + item.clip + "/video?version=" + item.version : "/reels/" + item.id + "/video";
  useEffect(() => {
    if (getToken() !== token) return;
    active.current = true;
    const controller = new AbortController();
    let url = "";
    // Video tags cannot attach our authorization header. Keep only the current clip in memory.
    fetch(API_URL + path, { headers: { Authorization: "Token " + token }, signal: controller.signal, cache: "no-store" })
      .then(response => {
        if (!response.ok) throw new Error();
        return response.blob();
      }).then(blob => {
        if (controller.signal.aborted || token !== getToken()) return;
        url = URL.createObjectURL(blob);
        setSrc(url);
      }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => {
      active.current = false;
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [token, path, attempt]);

  async function run(request: () => Promise<unknown>, done: () => void) {
    if (busy || token !== getToken()) return;
    setMessage("");
    setBusy(true);
    try {
      await request();
      if (active.current && token === getToken()) done();
    } catch {
      if (active.current && token === getToken()) setMessage(t("lb.unavailable"));
    } finally {
      if (active.current) setBusy(false);
    }
  }
  const base = "/reels/" + item.id;
  const profile = playerProfilePath(item.author);
  const withdraw = tr("Nashrni qaytarib olish", "Снять с публикации", "Withdraw post");
  const report = tr("Shikoyat", "Пожаловаться", "Report");
  const publish = tr("Nashr qilish", "Опубликовать", "Publish");
  return <article className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
    <div className="grid min-h-64 place-items-center overflow-hidden rounded-[22px] bg-black">
      {failed ? <button className={pill} onClick={() => { setSrc(""); setFailed(false); retry(n => n + 1); }}>{t("studio.playbackError")} · {t("ml.retry")}</button>
        : src ? <video autoPlay muted playsInline loop controls src={src} onError={() => setFailed(true)}
            className="max-h-[66dvh] w-full object-contain" aria-label={item.author + " · " + mapLabel(item.map)} />
        : <Loader2 className="animate-spin text-primary" aria-label={t("mp.loading")} />}
    </div>
    <aside className="space-y-4 rounded-[22px] bg-surface p-5">
      <div className="flex items-center gap-3">
        <span className="grid size-11 shrink-0 place-items-center rounded-full bg-primary/15 text-xl font-bold uppercase text-primary">{Array.from(item.author)[0]}</span>
        <div className="min-w-0 break-words font-bold">{profile ? <Link href={profile} className="hover:text-primary">{item.author}</Link> : item.author}</div>
      </div>
      <div className="border-y border-line py-4">
        <h2 className="text-xl font-bold">{mapLabel(item.map)}</h2>
        <p className="text-sm text-muted">{kinds[item.kind]}{item.round > 0 && " · R" + item.round}{item.duration != null && " · " + format.number(item.duration, { style: "unit", unit: "second", maximumFractionDigits: 1 })}</p>
        {item.published_at && <p className="mt-1 text-xs text-muted">{format.date(item.published_at)}</p>}
      </div>
      {item.id ? <div className="flex flex-wrap items-center gap-2">
        <button disabled={busy || item.mine} className={action} aria-pressed={item.liked}
          onClick={() => run(() => call(base + "/like", { method: item.liked ? "DELETE" : "PUT" }),
            () => updated({ ...item, liked: !item.liked, likes: item.likes + (item.liked ? -1 : 1) }))}>
          <Heart size={17} fill={item.liked ? "currentColor" : "none"}/>{format.number(item.likes)}
        </button>
        {!item.hidden && <button className={pill} disabled={busy} onClick={() => run(
          () => navigator.clipboard.writeText(location.origin + "/reels?post=" + item.id), () => setMessage(t("mp.copied")))}>
          <Link2 size={16}/>{t("mp.share")}</button>}
      </div> : <p className="flex items-center gap-2 text-sm text-muted"><Lock size={14}/>{t("priv.lvl.private")}</p>}
      {item.mine && item.id && <>
        <p className="text-sm text-muted">{item.hidden ? t("priv.lvl.private") : audience[item.audience!]}</p>
        <button disabled={busy} className={pill} onClick={() => {
          if (confirm(withdraw + "?")) void run(() => call(base, { method: "DELETE" }), refresh);
        }}>{withdraw}</button>
      </>}
      {item.mine && !item.id && (!audiences.length ?
        <Link href="/settings#privacy" className="block text-sm text-primary underline">
          {tr("Nashr qilish uchun profil va kliplar maxfiyligini sozlang", "Для публикации настройте видимость профиля и клипов", "Set profile and clip visibility to publish")}
        </Link> :
        <form className="space-y-3" onSubmit={event => {
          event.preventDefault();
          const choice = new FormData(event.currentTarget).get("audience");
          void run(() => call("/reels/clips/" + item.clip + "/publish", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ audience: choice, consent: true, version: item.version }),
          }), refresh);
        }}>
          <label className="flex items-center gap-2"><Users size={17} />
            <select className="min-w-0 grow rounded-xl bg-elevated p-2 text-sm" name="audience" aria-label={t("priv.highlights")}>
              {audiences.map(a => <option key={a} value={a}>{audience[a]}</option>)}
            </select>
          </label>
          <label className="flex items-start gap-2 text-sm"><input required type="checkbox" className="mt-1 accent-primary"/>
            {tr("Bu videoni tanlangan auditoriyaga ko‘rsatishga roziman.", "Разрешаю показать это видео выбранной аудитории.", "I agree to share this video with the selected audience.")}
          </label>
          <button className={pill + " btn-primary text-white"} disabled={busy || !src || failed}><Send size={16}/>{publish}</button>
        </form>)}
      {!item.mine && <div className="flex flex-wrap gap-3 text-sm text-muted">
        <button className="inline-flex items-center gap-1" disabled={busy} onClick={() => setReporting(!reporting)}><Flag size={15}/>{report}</button>
        <button className="inline-flex items-center gap-1" disabled={busy} onClick={() => {
          if (confirm(t("fr.block") + " " + item.author + "?")) void run(() => blockUser({ user_id: item.author_id }), refresh);
        }}><Ban size={15}/>{t("fr.block")}</button>
      </div>}
      {reporting && <form className="space-y-2" onSubmit={e => {
        e.preventDefault();
        const reason = String(new FormData(e.currentTarget).get("reason")).trim();
        if (reason) void run(() => createTicket("Reel " + item.id, "clips", reason), () => { setReporting(false); setMessage(t("nav.support") + " ✓"); });
      }}>
        <textarea className="w-full rounded-lg bg-bg p-2" name="reason" aria-label={report} required maxLength={2000} />
        <button disabled={busy} className={pill}>{t("sp.send")}</button>
      </form>}
      {message && <p role="status" className="text-sm text-primary">{message}</p>}
    </aside>
  </article>;
}
