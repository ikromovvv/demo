"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { clutchAttempts, duelStats } from "@/lib/duelStats";
import { useAccount } from "./AppShell";
import { getMatch, getToken } from "@/lib/api";
import { prettyTeam, sampleMatch, SAMPLE_ME, sides } from "@/lib/data";
import { useI18n } from "@/lib/i18n";
import type { MatchView } from "@/lib/types";
import { HighlightList, RoundTimeline, SampleNotice, Scoreboard } from "./match";
import { ClipError, ClipsProvider, ClipVersions } from "./clips";
import { ActionCards, BestMoments, MatchHero } from "./matchpage";
import { MatchCoachPanel } from "./CoachPanel";
import { KillMap } from "./KillMap";
import { Replay2D } from "./Replay2D";
import { IntegrityBanner } from "./IntegrityBanner";
import { EconomyPanel } from "./EconomyPanel";
import { Replay3D } from "./Replay3D";

export function MatchDetail({ id }: { id: string }) {
  const {sessionEpoch} = useAccount();
  return <MatchScreen key={id+":"+sessionEpoch} id={id}/>;
}

function MatchScreen({id}:{id:string}) {
  const [m, setM] = useState<MatchView | null>(id === "sample" ? sampleMatch() : null);
  const [err, setErr] = useState<string | null>(null);
  const {t,lang} = useI18n();
  const [tab, setTab] = useState("highlights");
  const cursor = useRef<{round:number;tick:number}|null>(null);
  const chooseRound = (n:number)=>{cursor.current=null;setRound(n);};
  const [clutchFilter,setClutchFilter]=useState("");
  const [clutchPlayer,setClutchPlayer]=useState("");
  const [filterRound,setFilterRound] = useState(0);
  const [round,setRound] = useState<number>();
  const [player, setPlayer] = useState("");
  useEffect(()=>{
    const change = () => setTab(location.hash.slice(1) || "highlights");
    change();
    window.addEventListener("hashchange",change);
    return ()=>window.removeEventListener("hashchange",change);
  },[]);

  useEffect(() => {
    if (id === "sample") return;
    const token=getToken();
    let active=true;
    getMatch(id).then(data=>{if(active && token===getToken())setM(data);}).catch((e: Error) => {if(active)setErr(e.message);});
    return ()=>{active=false;};
  }, [id]);

  if (err) return <p role="alert" className="card p-6 text-error">{t("mp.loadErr")} {err}</p>;
  if (!m) return <p className="card p-6 text-muted" aria-live="polite">{t("mp.loading")}</p>;

  // "me" is only known for the sample or when the user's linked Steam ID is in the match.
  const known = m.players.find((p) => p.is_me)?.steamid ?? (m.isSample ? SAMPLE_ME : null);
  const me = known ?? m.teams[0]?.players[0] ?? m.players[0]?.steamid ?? ""; // reference player for ordering only
  const hasMe = known !== null;
  const { mine, theirs } = sides(m, me);
  const names = Object.fromEntries(m.players.map((p) => [p.steamid, p.name]));
  const minor = m.highlights.filter((h) => !["entry_frag", "round_winner"].includes(h.type));

  const txt = (uz:string,ru:string,en:string)=>lang==="uz"?uz:lang==="ru"?ru:en;
  const tabs = [
    ["highlights",t("ml.colMoments")],["score",t("ml.colScore")],["rounds",t("mp.roundsH")],
    ...(!m.isSample ? [["replay",t("rp.title")],["3d",t("r3.title")],["heatmap",txt("Frag xaritasi","Карта убийств","Kill map")]] : []),
    ["kills",txt("Fraglar","Убийства","Kills")],["duels",txt("Duellar","Дуэли","Duels")],
    ["opening",txt("Birinchi kill","Первые убийства","Opening kills")],["clutches",txt("Klatchlar","Клатчи","Clutches")],
    ...(!m.isSample ? [["economy",t("ec.title")],...(hasMe?[["coach",t("coach.title")]]:[])] : []),
  ];
  const selected = tabs.some(([key])=>key===tab)?tab:"highlights";
  const duel = duelStats(m.kills,mine,theirs);
  const events = (selected==="opening"?duel.opening:m.kills).filter(k=>(!filterRound || k.round===filterRound) && (!player || k.attacker===player || k.victim===player));
  const clutches = clutchAttempts(m.rounds,m.kills).filter(c=>(!clutchPlayer||clutchPlayer===c.id)&&
    (clutchFilter==="win"?c.won===true:clutchFilter==="loss"?c.won===false:c.enemies>=Number(clutchFilter)));
  const watch=(n:number,tick:number)=>{setRound(n);cursor.current={round:n,tick};location.hash="replay";};

  return (
    <ClipsProvider matchId={m.id} enabled={!m.isSample}>
    <div className="space-y-6">
      {m.isSample && <SampleNotice />}
      {!m.isSample && hasMe && <IntegrityBanner matchId={m.id} />}
      <MatchHero m={m} me={me} hasMe={hasMe} />
      <nav className="flex flex-wrap gap-1 rounded-2xl border border-line bg-surface p-2" aria-label={t("mp.result")}>
        {tabs.map(([key,label])=><a key={key} href={"#"+key} aria-current={selected===key?"page":undefined}
          className={`rounded-lg px-3 py-2.5 text-sm font-semibold transition-colors ${selected===key?"bg-primary text-white":"text-muted hover:bg-elevated hover:text-ink"}`}>{label}</a>)}
      </nav>
      {selected==="highlights" && <>
      <ActionCards m={m} me={hasMe ? me : ""} />
      <ClipError />
      <ClipVersions />
      <BestMoments m={m} me={hasMe ? me : ""} />
      {!hasMe && (
        <p className="text-sm text-muted">
          {t("mp.linkSteam")}
        </p>
      )}

      </>}
      {selected==="rounds" && <section aria-labelledby="rounds" className="card p-5">
        <h2 id="rounds" className="mb-3 font-semibold">{t("mp.roundsH")}</h2>
        <RoundTimeline match={m} me={me} />
      </section>}

      {selected==="economy" && <EconomyPanel matchId={m.id} />}

      {selected==="heatmap" && <KillMap match={m} me={me} watch={watch}/>}

      {selected==="3d" && <Replay3D cursor={cursor} initialRound={round} onRound={chooseRound} matchId={m.id} rounds={m.rounds.map((r) => r.number)} me={hasMe ? me : ""} />}

      {selected==="replay" && <Replay2D cursor={cursor} winners={m.rounds.map(r=>r.winner)} initialRound={round} onRound={chooseRound} matchId={m.id} rounds={m.rounds.map((r) => r.number)} me={hasMe ? me : ""} />}

      {selected==="coach" && <MatchCoachPanel matchId={m.id} />}

      {selected==="duels" && <section className="card overflow-auto p-4">
        <table className="w-full text-center text-sm">
          <caption className="pb-4 text-left text-muted">{prettyTeam(mine.name,t)} × {prettyTeam(theirs.name,t)} · K / D</caption>
          <thead><tr><th scope="col">VS</th>{theirs.players.map(id=><th scope="col" key={id} className="p-3 text-xs text-muted">{names[id]??id}</th>)}</tr></thead>
          <tbody>{mine.players.map(a=><tr key={a}><th scope="row" className={a===known?"text-cyan":""}>{names[a]??a}</th>
            {theirs.players.map(b=>{const k=duel.count(a,b),d=duel.count(b,a);return <td key={b} className="p-1">
              <div className={`rounded-lg p-3 font-mono font-bold ${k>d?"bg-success/15 text-success":k<d?"bg-error/15 text-error":"bg-elevated text-muted"}`}>{k}:{d}</div>
            </td>;})}</tr>)}</tbody>
        </table>
      </section>}
      {selected==="opening" && <div className="grid gap-4 md:grid-cols-2">
        {[mine,theirs].map((team,i)=>{
          const won=duel.opening.filter(k=>k.attacker&&team.players.includes(k.attacker)).length;
          return <section key={i} className="card p-5">
            <h2 className="mb-4 flex justify-between font-bold">{prettyTeam(team.name,t)} <span>{won} / {duel.opening.length} · {duel.opening.length?Math.round(won*100/duel.opening.length)+"%":"—"}</span></h2>
            {team.players.map(id=>{
              const a=duel.opening.filter(k=>k.attacker===id).length,b=duel.opening.filter(k=>k.victim===id).length;
              return <div key={id} className="mb-2 grid grid-cols-[minmax(0,1fr)_2fr_42px] items-center gap-3 text-sm">
                <span className="truncate">{names[id]}</span>
                <span className="flex h-2 overflow-hidden rounded-full bg-elevated"><span className="bg-success" style={{width:a*100/Math.max(1,a+b)+"%"}}/><span className="bg-error" style={{width:b*100/Math.max(1,a+b)+"%"}}/></span>
                <span className="text-right font-mono">{a}:{b}</span>
              </div>;
            })}</section>;
        })}</div>}
      {(selected==="kills"||selected==="opening") && <section className="card overflow-hidden">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4">
          <strong>{tabs.find(([id])=>id===selected)?.[1]} · {events.length}</strong>
          <select className="ml-auto rounded-lg bg-elevated p-2 text-sm" value={filterRound} aria-label={t("rp.round")} onChange={e=>setFilterRound(+e.target.value)}>
            <option value="0">{t("ml.all")}</option>{m.rounds.map(r=><option key={r.number} value={r.number}>R{r.number}</option>)}
          </select>
          <select className="max-w-full rounded-lg bg-elevated p-2 text-sm" value={player} aria-label={t("set.username")} onChange={e=>setPlayer(e.target.value)}>
            <option value="">{t("ml.all")}</option>{m.players.map(p=><option key={p.steamid} value={p.steamid}>{p.name}</option>)}
          </select>
        </header>
        <ol className="max-h-[60vh] divide-y divide-line overflow-y-auto">{events.map((k,i)=><li key={i} className="grid grid-cols-[36px_1fr_auto_1fr] items-center gap-2 px-3 py-3 text-xs sm:text-sm">
          <span className="font-mono text-muted">R{k.round}</span>
          <span className={`truncate text-right ${k.attacker===known?"text-cyan":""}`}>{k.attacker?names[k.attacker]??k.attacker:"—"}</span>
          <span className="rounded bg-elevated px-2 py-1 text-center font-mono text-xs">{k.weapon}{k.headshot?" · HS":""} →</span>
          <span className={`truncate ${k.victim===known?"text-error":""}`}>{names[k.victim]??k.victim}</span>
        </li>)}</ol>
      </section>}
      {selected==="clutches" && <section className="card p-5"><h2 className="mb-4 font-semibold">{txt("Klatchlar","Клатчи","Clutches")} · {clutches.length}</h2>
        <div className="mb-4 flex flex-wrap items-center gap-2">
          {[["",t("ml.all")],["win",txt("Yutilgan","Победы","Won")],["loss",txt("Yutqazilgan","Поражения","Lost")],["2","1v2+"],["3","1v3+"]].map(([value,label])=>
            <button className="min-h-10 rounded-full bg-elevated px-4 text-sm font-semibold aria-pressed:bg-primary/15 aria-pressed:text-primary" key={value} aria-pressed={value===clutchFilter} onClick={()=>setClutchFilter(value)}>{label}</button>)}
          <select aria-label={t("rp.player")} className="ml-auto" value={clutchPlayer} onChange={e=>setClutchPlayer(e.target.value)}>
            <option value="">{t("ml.all")}</option>{m.players.map(p=><option key={p.steamid} value={p.steamid}>{p.name}</option>)}
          </select>
        </div>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {clutches.map(c=><button key={c.id+":"+c.round} disabled={m.isSample} onClick={()=>watch(c.round,c.tick)}
            className="flex items-center gap-3 rounded-xl border border-line bg-bg/60 p-3 text-sm hover:border-primary">
            <span className="font-mono text-muted">R{c.round}</span><strong className="truncate">{names[c.id]}</strong>
            <span className="ml-auto font-mono">1v{c.enemies}</span>
            <span className={c.won===null?"text-muted":c.won?"text-success":"text-error"}>{c.won===null?"—":c.won?txt("G‘alaba","Победа","Win"):txt("Mag‘lubiyat","Поражение","Loss")}</span>
            {!m.isSample&&<span>▷</span>}
          </button>)}
        </div></section>}
      {selected==="score" && <div className="grid gap-6">
        {[
          { title: `${prettyTeam(mine.name, t)} · ${mine.score}`, list: m.players.filter((p) => mine.players.includes(p.steamid)) },
          { title: `${prettyTeam(theirs.name, t)} · ${theirs.score}`, list: m.players.filter((p) => !mine.players.includes(p.steamid)) },
        ].map((tm) => (
          <section key={tm.title} aria-label={tm.title} className="card min-w-0 p-2 pt-4">
            <h2 className="mb-2 px-3 font-semibold">{tm.title}</h2>
            <Scoreboard players={tm.list.map((p) => ({ ...p, is_me: hasMe && p.steamid === me }))} caption={t("mp.scoreboard", { team: tm.title })} />
          </section>
        ))}
      </div>}

      {selected==="highlights" && <details className="card p-5">
        <summary className="cursor-pointer font-semibold">{t("mp.events", { n: minor.length })}</summary>
        <p className="mb-2 mt-1 text-xs text-muted">{t("mp.eventsX")}</p>
        <HighlightList items={minor} names={names} tickrate={m.tickrate} />
      </details>}

      {m.warnings.length > 0 && (
        <ul className="space-y-1 text-xs text-muted">
          {m.warnings.map((w) => <li key={w} className="flex items-center gap-2"><AlertTriangle size={13} className="text-warning" aria-hidden="true" /> {t("mp.parserNote")} {w}</li>)}
        </ul>
      )}
      <p className="text-xs text-muted">
        {t("mp.footer")}
      </p>
    </div>
    </ClipsProvider>
  );
}
