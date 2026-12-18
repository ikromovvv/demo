"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowLeft, CalendarDays, ChevronRight, Search, Trophy, Swords, Users } from "lucide-react";
import { call } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useRegionalFormats } from "@/lib/RegionalContext";

type Fixture = { state:string|null; id:string; a:string; b:string; sa:number|null; sb:number|null; at:string; stage:string; bo:number|null };
type EventInfo = {id:string; name:string; first:string; last:string; state:"results"|"live"|"upcoming";tier:string};
type Overview = EventInfo & {teams:number;count:number};
type EventDetail = EventInfo & {teams:string[];matches:Fixture[]};
type Response = {fetched:string | null;schedule_at?:string|null;partial:boolean;events?:Overview[];event?:EventDetail};
const pill = "min-h-10 rounded-full px-4 py-2 text-sm font-semibold text-muted transition-colors hover:text-ink aria-pressed:bg-[#424246] aria-pressed:text-white";
function useWords() {
  const {lang,t}=useI18n();
  const {date}=useRegionalFormats();
  const tr=(uz:string,ru:string,en:string)=>lang==="uz"?uz:lang==="ru"?ru:en;
  const days=(value:string)=>date(value,{day:"numeric",month:"short",year:"numeric"});
  return {tr,t,date,days};
}
function Emblem({name}:{name:string}) {
  const tag=name.split(/\s+/)[0].slice(0,4).toUpperCase();
  const palette=["#ffab7b","#88d9bc","#9fc8f0","#f4d986","#ff918e"];
  const color=palette[Array.from(name).reduce((n,c)=>n+c.charCodeAt(0),0)%palette.length];
  return <span aria-hidden className="grid size-12 shrink-0 place-items-center rounded-xl border text-xs font-black tracking-tight"
    style={{color,borderColor:color+"24",background:"linear-gradient(145deg,"+color+"1f,#101113)"}}>{tag}</span>;
}
function Directory({events,scheduleAt}:{events:Overview[];scheduleAt?:string|null}) {
  const {tr,t,days}=useWords();
  const [status,setStatus]=useState<Overview["state"]>("results");
  const [q,setQ]=useState("");
  const availability=tr("Manbada hozir faqat uchrashuv natijalari bor.","Источник пока предоставляет только результаты.","The feed currently provides match results only.");
  const filtered=events.filter(e=>e.state===status && e.name.toLowerCase().includes(q.trim().toLowerCase()));
  const tabs = {live:tr("Hozir davom etmoqda","В эфире","Live"),upcoming:tr("Tez orada","Скоро","Upcoming"),results:tr("Natijalar","Результаты","Results")};
  return <>
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div><h1 className="flex items-center gap-3 text-3xl font-extrabold tracking-tight"><Trophy className="text-primary"/>{t("nav.tournaments")}</h1>
      <p className="mt-2 text-sm text-muted">{tr("Professional CS2 turnirlari, jamoalar va uchrashuv natijalari","Турниры CS2, команды и результаты матчей","Professional CS2 events, teams and match results")}</p></div>
      <label className="relative w-full sm:w-80"><Search size={16} className="absolute left-3 top-3.5 text-muted"/>
      <input type="search" value={q} onChange={e=>setQ(e.target.value)} placeholder={tr("Turnirni qidirish","Найти турнир","Search events")} aria-label={t("nav.tournaments")} className="w-full py-2 pl-10 pr-3 text-sm"/></label>
    </header>
    <div className="flex flex-wrap items-center gap-3">
      <div className="flex w-fit max-w-full flex-wrap rounded-3xl bg-surface p-1">
        {(Object.keys(tabs) as Overview["state"][]).map(k=>{
          const enabled=events.some(event=>event.state===k) || Boolean(scheduleAt);
          return <button className={pill+" disabled:opacity-50"} key={k} disabled={!enabled}
            title={enabled?undefined:availability} aria-pressed={status===k} onClick={()=>setStatus(k)}>{tabs[k]}</button>;
        })}
      </div>
      {!scheduleAt && events.every(event=>event.state==="results")&&<p className="text-xs text-muted">{availability}</p>}
    </div>
    {!filtered.length && <div className="card py-10 text-center text-sm text-muted">
      <p>{q ? tr("Turnir topilmadi","Ничего не найдено","No matching events"):tr("Manbada bu holat uchun ma’lumot yo‘q.","В источнике нет данных для этой категории.","The feed has no data for this category.")}</p>
      <button onClick={()=>{setQ("");setStatus("results")}} className="mt-3 font-semibold text-primary">{tabs.results}</button>
    </div>}
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
      {filtered.map(e=><Link key={e.id} href={"/tournaments/pro/"+e.id} prefetch={false}
        className="group flex min-w-0 flex-col rounded-2xl border border-white/5 bg-surface transition-colors hover:border-primary/60 hover:bg-elevated">
        <div className="flex flex-1 items-center gap-3 p-4"><Emblem name={e.name}/><div className="min-w-0 flex-1">
          <h2 className="font-bold leading-tight">{e.name}</h2>
          <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-muted">
            {e.tier && <span className="font-bold text-primary">Tier {e.tier.toUpperCase()}</span>}
            <span className="inline-flex items-center gap-1.5"><Users size={13}/>{e.teams} {tr("jamoa","команд","teams")}</span>
            <span className="inline-flex items-center gap-1.5"><Swords size={13}/>{e.count} {tr("o‘yin","матчей","matches")}</span>
          </div></div><ChevronRight size={17} className="text-muted group-hover:text-primary"/></div>
        <div className="flex items-center gap-2 border-t border-line px-4 py-3 text-xs text-muted"><CalendarDays size={14}/>{days(e.first)}{days(e.first)!==days(e.last) && " – "+days(e.last)}</div>
      </Link>)}
    </div>
  </>;
}

function Details({event:e}:{event:EventDetail}) {
  const {tr,t,days,date}=useWords();
  const [team,setTeam]=useState("");
  const [full,setFull]=useState(false);
  const [stage,setStage]=useState("");
  const playoff=(s:string)=>/final|playoff|place|quarter|round of (16|32|64)/i.test(s);
  const group=(m:Fixture)=>playoff(m.stage)?"Playoffs":m.stage;
  const stages=[...new Set(e.matches.map(group))];
  const filtered=e.matches.filter(m=>(!team||m.a===team||m.b===team)&&(!stage||group(m)===stage));
  const columns=[...new Set(filtered.map(m=>m.stage))];
  const board=stage==="Playoffs";
  return <>
    <Link href="/tournaments" className="inline-flex items-center gap-1.5 text-sm font-semibold text-primary"><ArrowLeft size={16}/>{t("nav.tournaments")}</Link>
    <header className="relative isolate overflow-hidden rounded-3xl border border-line bg-[linear-gradient(110deg,#202124_25%,#432617)] p-5 sm:p-8">
      <Trophy aria-hidden className="absolute -right-5 -top-6 -z-10 size-56 -rotate-12 text-primary/10"/>
      <p className="text-xs font-bold uppercase tracking-widest text-primary">CS2 {e.tier && " · Tier "+e.tier}</p>
      <h1 className="mt-2 max-w-4xl text-3xl font-black tracking-tight sm:text-5xl">{e.name}</h1>
      <p className="mt-5 text-sm font-semibold">{days(e.first)} – {days(e.last)} · {e.teams.length} {tr("jamoa","команд","teams")} · {e.matches.length} {tr("o‘yin","матчей","matches")}</p>
    </header>
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold">{t("nav.teams")}</h2>
        {team&&<button className="text-sm text-primary" onClick={()=>setTeam("")}>{team} ×</button>}
        {e.teams.length>16&&<button className="text-sm font-semibold text-primary" onClick={()=>setFull(!full)}>{full?tr("Yig‘ish","Свернуть","Collapse"):t("ml.all")+" ("+e.teams.length+")"}</button>}
      </div>
      <div className="grid grid-cols-3 gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-4 lg:grid-cols-6 xl:grid-cols-8">
        {e.teams.slice(0,full?undefined:16).map(n=><button key={n} className="flex min-w-0 flex-col items-center gap-2 bg-surface p-3 text-xs font-semibold hover:bg-elevated aria-pressed:bg-[#41281e]" aria-pressed={team===n} onClick={()=>{setTeam(team===n?"":n);setStage("");}}>
          <Emblem name={n}/><span className="max-w-full break-words">{n}</span></button>)}
      </div>
    </div>
    <div className="flex flex-wrap gap-1">{["",...stages].map(s=><button className={pill+" bg-surface"} key={s} aria-pressed={stage===s} onClick={()=>setStage(s)}>{s||t("ml.all")}</button>)}</div>
    {!filtered.length && <p className="text-muted">{tr("Bu bosqichda o‘yin topilmadi","Нет матчей в этой стадии","No matches in this stage")}</p>}
    <div className={board?"flex gap-5 overflow-x-auto pb-4":"grid items-start gap-4 md:grid-cols-2 xl:grid-cols-3"}>
      {columns.map(col=><section key={col} className={board?"flex w-72 shrink-0 flex-col":"min-w-0"}>
        <h3 className="border-b border-primary/40 pb-2 text-sm font-bold uppercase tracking-wide text-primary">{col}</h3>
        <div className="mt-3 flex flex-1 flex-col justify-around gap-2">
        {filtered.filter(m=>m.stage===col).map(m=><article className="card overflow-hidden" key={m.id}>
          {([ [m.a,m.sa,m.sb],[m.b,m.sb,m.sa] ] as const).map(([name,score,opp])=>{
            const won=["completed","finished"].includes(m.state ?? "") && score!=null && opp!=null && score>opp;
            return <div key={name} className="flex items-center justify-between gap-2 border-b border-line pl-4 text-sm">
              <span className={won?"font-bold":"text-muted"}>{name}</span><strong className={"grid size-10 place-items-center font-mono "+(won?"bg-primary/15 text-primary":"bg-elevated")}>{score??"–"}</strong></div>;
          })}
          <div className="flex flex-wrap justify-between gap-1 px-4 py-2 text-xs text-muted">
            <time dateTime={m.at}>{date(m.at)}</time>
            <span>{["live", "ongoing", "in_progress"].includes(m.state ?? "") && <strong className="mr-2 text-success">{tr("Jonli","В эфире","Live")}</strong>}
              {m.bo ? "BO" + m.bo : ""}</span>
          </div>
        </article>)}</div>
      </section>)}
    </div>
  </>;
}
export function ProEvents({id}:{id?:string}) {
  const [data,setData]=useState<Response>();
  const [failed,setFailed]=useState(false);
  const [retry,setRetry]=useState(0);
  const {tr,t,date}=useWords();
  useEffect(()=>{
    const ctrl=new AbortController();
    setData(undefined);setFailed(false);
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function refresh() {
      try {
        if (!document.hidden || !timer) {
          const result = await call<Response>("/pro/events" + (id ? "/" + encodeURIComponent(id) : ""), { signal: ctrl.signal });
          if (!ctrl.signal.aborted) { setData(result); setFailed(false); }
        }
      } catch {
        if (!ctrl.signal.aborted) setFailed(true);
      } finally {
        if (!ctrl.signal.aborted && !id) timer = setTimeout(refresh, 120000);
      }
    }
    void refresh();
    return () => { ctrl.abort(); clearTimeout(timer); };
  },[id,retry]);
  if(failed)return <div role="alert" className="card p-6">{t("mp.loadErr")} <button className={pill} onClick={()=>setRetry(x=>x+1)}>{t("r3.retry")}</button><Link href="/tournaments">{t("nav.tournaments")}</Link></div>;
  if(!data)return <div role="status" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3"><p className="col-span-full">{tr("Turnirlar yuklanmoqda…","Загрузка турниров…","Loading tournaments…")}</p>{Array.from({length:9},(_,i)=><div className="h-32 animate-pulse rounded-2xl bg-surface" key={i}/>)}</div>;
  return <div className="space-y-6">
    {data.partial&&<p role="status" className="text-sm text-warning">{tr("Ayrim ma’lumotlar yangilanmadi.","Часть данных не обновилась.","Some feeds could not be refreshed.")} · {data.fetched ? date(data.fetched) : "—"}</p>}
    <button type="button" className="inline-flex min-h-10 items-center rounded-xl border border-line px-3 text-sm"
      onClick={()=>setRetry(x=>x+1)}>{tr("Yangilash","Обновить","Refresh")}</button>
    {data.event?<Details event={data.event}/>:<Directory events={data.events??[]} scheduleAt={data.schedule_at}/>}
    <footer className="pb-3 text-xs leading-5 text-muted">{tr("Sanalar va jamoalar faqat mavjud o‘yinlar bo‘yicha. Taqvim to‘liq emas.","Даты и команды по доступным матчам. Календарь неполный.","Dates and teams reflect available matches only. Coverage is partial.")} · <a className="underline" href="https://citoapi.com/cs2-dataset/">Cito API</a> · <a className="underline" href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></footer>
  </div>;
}
