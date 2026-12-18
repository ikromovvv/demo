"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Box, Radar, ArrowUpRight } from "lucide-react";
import { useAccount } from "@/components/AppShell";
import { MapBackdrop } from "@/components/matchpage";
import { mapLabel } from "@/lib/data";
import { getToken, listMatches, type MatchListDto } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { useRegionalFormats } from "@/lib/RegionalContext";

export default function Replays(){
  const {sessionEpoch}=useAccount();
  return <Library key={sessionEpoch}/>;
}
function Library(){
  const t=useT();
  const format=useRegionalFormats();
  const [page,setPage]=useState(1);
  const [attempt,retry]=useState(0);
  const [more,setMore]=useState(false);
  const [matches,setMatches]=useState<MatchListDto[]>([]);
  const [status,setStatus]=useState("loading");
  useEffect(()=>{
    const token=getToken();
    if(!token){setStatus("guest");return;}
    let active=true;
    setStatus("loading");
    listMatches(page).then(data=>{
      if(!active || token!==getToken()) return;
      const rows=data.results.filter(m=>["analyzed","ready"].includes(m.demo.status));
      setMatches(prev=>[...new Map([...prev,...rows].map(m=>[m.id,m])).values()]);
      setMore(!!data.next);
      setStatus("ready");
    }).catch(e=>{if(active && token===getToken())setStatus(e.status===401?"guest":"error");});
    return ()=>{active=false;};
  },[page,attempt]);
  return <div className="space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h1 className="text-2xl font-bold">2D / 3D Replay</h1>
      <Link className="flex items-center gap-2 text-sm text-cyan" href="/matches">{t("ml.yours")} <ArrowUpRight size={16}/></Link>
    </div>
    {status==="guest"?<Link href="/login?next=/replays" className="text-cyan">{t("set.needLogin")}</Link>:
    <div className="grid gap-4 md:grid-cols-2">{matches.map(m=>
      <article key={m.id} className="card overflow-hidden">
        <header className="relative isolate overflow-hidden p-6">
          <MapBackdrop map={m.map_name} className="-z-10"/>
          <p className="text-xs font-semibold text-white/80">{format.date(m.played_at??m.created_at)} · #{m.id}</p>
          <div className="mt-8 flex flex-wrap items-baseline justify-between gap-2"><h2 className="text-3xl font-black">{mapLabel(m.map_name)}</h2><strong className="font-mono text-xl">{m.teams.map(team=>team.score).join(" : ")}</strong></div>
          <p className="text-sm text-white/80">{t("ml.rounds",{n:m.rounds_played})}</p>
        </header>
        <div className="grid grid-cols-2 gap-3 p-4">
          <Link href={`/matches/${m.id}#replay`} className="btn-primary flex min-h-11 items-center justify-center gap-2 rounded-xl text-sm font-semibold"><Radar size={18}/>{t("rp.title")}</Link>
          <Link href={`/matches/${m.id}#3d`} className="flex min-h-11 items-center justify-center gap-2 rounded-xl bg-elevated text-sm font-semibold hover:bg-line"><Box size={18}/>{t("r3.title")}</Link>
        </div>
      </article>)}</div>}
    {status==="loading" && <p role="status">{t("mont.multiLoading")}</p>}
    {status==="error" && <button onClick={()=>retry(n=>n+1)}>{t("ml.retry")}</button>}
    {status==="ready" && !matches.length && <p className="card p-5">{t("mont.multiNone")}</p>}
    {status==="ready" && more && <button onClick={()=>setPage(n=>n+1)} className="text-cyan">{t("mont.multiMore")}</button>}
  </div>;
}
