"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { call, getHeatmap, type Heatmap } from "@/lib/api";
import { createPathBackdrop, tacticalFrame } from "@/lib/path-backdrop";
import { useI18n } from "@/lib/i18n";
import type { MatchView } from "@/lib/types";

type Point = { event:number; role:"attacker"|"victim"; x:number; y:number };
type Projection = { points:Point[]; step:number };
const colors = {attacker:"#35e69c",victim:"#ff6577"};

export function KillMap({match,me,watch}:{match:MatchView;me:string;watch:(round:number,tick:number)=>void}) {
  const {lang,t}=useI18n();
  const tr=(uz:string,ru:string,en:string)=>lang==="uz"?uz:lang==="ru"?ru:en;
  const [who,setWho]=useState(me);
  const [filter,setFilter]=useState(0);
  const [visible,setVisible]=useState({attacker:true,victim:true});
  const [data,setData]=useState<{heat:Heatmap; projection:Projection}>();
  const [error,setError]=useState(false);
  const [retry,setRetry]=useState(0);
  const [picked,setPicked]=useState<number>();
  const canvas=useRef<HTMLCanvasElement>(null);
  useEffect(()=>{
    const ctrl=new AbortController();
    setError(false);
    Promise.all([getHeatmap(match.id,"","all",ctrl.signal),call<Projection>("/matches/"+match.id+"/killmap",{signal:ctrl.signal})])
      .then(([heat,projection])=>{if(!ctrl.signal.aborted)setData({heat,projection});})
      .catch(()=>{if(!ctrl.signal.aborted)setError(true);});
    return ()=>ctrl.abort();
  },[match.id,retry]);
  const frame=useMemo(()=>data && tacticalFrame(data.heat.bounds,1280),[data]);
  useEffect(()=>{
    if(!data||!frame||!canvas.current)return;
    const base=createPathBackdrop(data.heat,frame.project,1280);
    if(base)canvas.current.getContext("2d")?.drawImage(base,0,0);
  },[data,frame]);
  const names=Object.fromEntries(match.players.map(p=>[p.steamid,p.name]));
  const rows=match.kills.flatMap((k,event)=>{
    if(filter && k.round!==filter)return [];
    const role=k.victim===who?"victim":k.attacker===who&&!match.teams.some(team=>team.players.includes(who)&&team.players.includes(k.victim))?"attacker":null;
    if(!role)return [];
    const point=data?.projection.points.find(p=>p.event===event&&p.role===role);
    return [{k,event,role,xy:point&&frame?.project(point.x,point.y)}] as const;
  });
  const active=rows.filter(r=>visible[r.role]);
  const title=tr("Frag va o‘lim xaritasi","Карта убийств и смертей","Kill and death map");
  const label=(r:typeof rows[number])=>"R"+r.k.round+" · "+(names[r.k.attacker??""]??"—")+" → "+names[r.k.victim]+" · "+r.k.weapon;
  const select="min-h-10 max-w-full rounded-xl border border-line bg-elevated px-3 text-sm";
  return <section className="card p-3 sm:p-5">
    <header className="mb-4 flex flex-wrap items-center gap-2">
      <h2 className="mr-auto text-lg font-bold">{title}</h2>
      <select className={select} aria-label={t("rp.player")} value={who} onChange={e=>{setWho(e.target.value);setPicked(undefined);}}>
        {match.players.map(p=><option key={p.steamid} value={p.steamid}>{p.name}</option>)}
      </select>
      <select className={select} aria-label={t("rp.round")} value={filter} onChange={e=>setFilter(+e.target.value)}>
        <option value="0">{t("ml.all")}</option>{match.rounds.map(r=><option key={r.number} value={r.number}>R{r.number}</option>)}
      </select>
      {(["attacker","victim"] as const).map(key=><button key={key} aria-pressed={visible[key]}
        className="min-h-10 rounded-xl border border-line bg-elevated px-3 text-sm font-semibold aria-[pressed=false]:opacity-60"
        style={{color:visible[key]?colors[key]:"#96a0b3"}}
        onClick={()=>setVisible(v=>({...v,[key]:!v[key]}))}>
        {key==="attacker"?tr("● Fraglar","● Убийства","● Kills"):tr("× O‘limlar","× Смерти","× Deaths")} · {rows.filter(r=>r.role===key).length}
      </button>)}
    </header>
    {error?<button className={select} onClick={()=>setRetry(v=>v+1)}>{t("r3.retry")}</button>:!data?<p>{t("mp.loading")}</p>:
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="relative mx-auto aspect-square w-full max-w-[690px] overflow-hidden rounded-2xl border border-line bg-bg">
        <canvas aria-label={title} ref={canvas} width={1280} height={1280} className="block w-full"/>
        {active.map(r=>r.xy&&<button key={r.event} title={label(r)} aria-label={label(r)}
          onFocus={()=>setPicked(r.event)} onPointerEnter={()=>setPicked(r.event)} onClick={()=>watch(r.k.round,r.k.tick)}
          className="absolute grid size-4 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border-2 border-bg text-xs font-black leading-none text-bg shadow-lg hover:scale-125 sm:size-5"
          style={{left:r.xy[0]/12.8+"%",top:r.xy[1]/12.8+"%",background:colors[r.role],...(picked===r.event?{outline:"2px solid white",zIndex:2}:{})}}>
          {r.role==="victim"?"×":""}</button>)}
      </div>
      <aside className="min-w-0">
        <p className="text-sm font-bold">{names[who]} · {active.filter(r=>r.xy).length} / {active.length}</p>
        <p className="my-2 text-xs text-muted">{tr("Nuqtani bosing — 2D takror ochiladi. Joylashuv demo namunalaridan taxminan olingan.","Нажмите точку для повтора. Координаты приблизительные.","Select a point for replay. Locations are sampled estimates.")}</p>
        <ol className="max-h-80 space-y-1 overflow-y-auto lg:max-h-[560px]">{active.map(r=>
          <li key={r.event}><button className="flex min-h-10 w-full items-center gap-2 rounded-lg bg-bg/60 px-3 text-left text-xs hover:bg-elevated aria-pressed:bg-elevated"
            aria-pressed={picked===r.event} onFocus={()=>setPicked(r.event)} onPointerEnter={()=>setPicked(r.event)} onClick={()=>watch(r.k.round,r.k.tick)}>
            <span className="font-mono" style={{color:colors[r.role]}}>R{r.k.round} {r.role==="attacker"?"●":"×"}</span>
            <span className="truncate">{names[r.role==="attacker"?r.k.victim:r.k.attacker??""]??"—"}</span>
            <span className="ml-auto text-muted">{r.k.weapon}{r.k.headshot?" · HS":""}</span> ▷
          </button></li>)}</ol>
      </aside>
    </div>}
  </section>;
}
