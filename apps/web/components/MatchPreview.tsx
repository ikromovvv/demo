"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowUpRight, Clapperboard, Crosshair } from "lucide-react";
import { sampleMatch, SAMPLE_ME } from "@/lib/data";
import { useT } from "@/lib/i18n";

const sample = sampleMatch();
const rounds = sample.rounds.map((round) => {
  const events = sample.kills.filter((e) => e.round === round.number);
  const own = round.t_players.includes(SAMPLE_ME) ? round.t_players : round.ct_players;
  const kills = events.filter((e) => e.attacker === SAMPLE_ME && !own.includes(e.victim));
  return {
    number: round.number, kills: kills.length, headshots: kills.filter((e) => e.headshot).length,
    duration: Math.round((round.end_tick - round.start_tick) / sample.tickrate),
    won: (round.winner === "T" ? round.t_players : round.ct_players).includes(SAMPLE_ME),
  };
});
const best = rounds.reduce((a, b) => a.kills >= b.kills ? a : b);

export function MatchPreview() {
  const t = useT();
  const [selected, select] = useState(best);
  const played = rounds.slice(0, selected.number);
  const won = played.filter((r) => r.won).length;
  return (
    <section className="card-glow relative mx-auto w-full max-w-xl overflow-hidden p-3 shadow-[0_30px_90px_-30px_#5c32ba88] sm:p-4" aria-label={t("land.sample")}>
      <div className="mb-3 flex items-center justify-between px-1 text-xs font-semibold">
        <span className="flex items-center gap-2"><Clapperboard className="text-cyan" size={16}/>FACEIT · Dust II</span>
        <span className="font-mono text-[10px] tracking-widest text-muted">{t("ml.sample")}</span>
      </div>
      <div className="relative aspect-[1.92] overflow-hidden rounded-xl bg-[#23193c]">
        <svg className="absolute inset-0 h-full w-full" viewBox="0 0 600 312" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
          <defs>
            <linearGradient id="sky" x2="0" y2="1"><stop stopColor="#4e3ab1"/><stop offset=".52" stopColor="#fa8c88"/><stop offset="1" stopColor="#ffda8a"/></linearGradient>
            <linearGradient id="shade" x2="0" y2="1"><stop stopColor="#180f39" stopOpacity=".03"/><stop offset="1" stopColor="#070a19"/></linearGradient>
          </defs>
          <rect width="600" height="312" fill="url(#sky)"/>
          <circle cx="387" cy="140" r="62" fill="#ffdb92"/><circle cx="387" cy="140" r="78" fill="#ffc26c" opacity=".16"/>
          <path d="M0 195L135 109 216 157 260 145 290 167 324 154 360 175 478 136 600 165V312H0Z" fill="#af647d"/>
          <path fill="#744673" d="M109 221V153H204V119H219V102H222V119H248V196H273V155H296V133Q314 112 332 133V143H341V184H360V156H424V135H480V239Z"/>
          <path fill="#3f3159" d="M0 0H103V49H129V93H182V128H207V203H237V180H261V208H343V187H382V172H414V90H475V58H537V28H600V312H0Z"/>
          <path fill="#de826c" d="M103 49L129 65V93H103ZM182 128L207 144V208H182ZM414 90L442 104V202H414ZM475 58L501 78V218H475Z"/>
          <path fill="#251e43" d="M0 60L78 90V224H138V164H184V247H229V230H279V259H381V229H428V195H467V178H551V78L600 56V312H0Z"/>
          {[0,1,2,3].map((n) => <g key={n} fill="#f1a981"><rect x={113+15*n} y="110" width="7" height="19"/><rect x={452+15*n} y="123" width="6" height="16"/></g>)}
          <g stroke="#211d40" fill="none"><path strokeWidth="3" d="M142 102V38M121 50H165M487 88V16M474 26H501"/><path d="M0 12Q78 73 141 47Q297 159 486 26L600 13M141 48Q297 181 486 26"/></g>
          <g fill="#17172e"><path d="M518 250Q516 139 485 92Q532 137 534 243Z"/><path d="M488 102Q463 45 421 79Q461 71 481 99Q431 77 407 120Q455 97 478 106Q439 116 444 158Q460 121 488 110Q515 121 533 152Q530 115 500 104Q539 93 564 110Q539 75 499 93Q504 68 539 57Q497 45 488 102Z"/></g>
          <rect y="140" width="600" height="172" fill="url(#shade)"/>
        </svg>
        <div className="absolute inset-x-0 top-3 flex justify-center text-sm font-bold sm:top-5 sm:text-lg">
          <span className="rounded-l-md bg-cyan px-3 py-1 text-bg">{won}</span>
          <span className="bg-[#090e1e]/95 px-4 py-1 font-mono">R{selected.number}</span>
          <span className="rounded-r-md bg-[#b6a1ff] px-3 py-1 text-bg">{played.length-won}</span>
        </div>
        <div aria-live="polite" className="absolute inset-x-4 bottom-3 flex items-end justify-between sm:bottom-5">
          <div><div className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-cyan"><Crosshair size={14}/> Player1</div>
            <span className="text-3xl font-black tracking-tight sm:text-5xl">{selected.kills}K</span>
            <span className="ml-2 font-mono text-xs text-white/80">{selected.headshots} HS</span>
          </div>
          <span className="font-mono text-sm">{Math.floor(selected.duration / 60)}:{String(selected.duration % 60).padStart(2, "0")}</span>
        </div>
      </div>
      <div className="mt-4 flex items-center justify-between px-1 text-xs">
        <span className="font-semibold">{t("mp.roundsH")}</span>
        <Link href="/matches/sample" className="flex items-center gap-1 text-cyan hover:underline">{t("land.sample")} <ArrowUpRight size={14}/></Link>
      </div>
      <div className="mt-2 grid grid-cols-8 gap-1 sm:grid-cols-[repeat(16,minmax(0,1fr))]" role="group" aria-label={t("mp.roundsH")}>
        {rounds.map((r) => <button key={r.number} aria-label={`${t("clip.round")} ${r.number} · ${r.kills}K`} aria-pressed={r === selected}
          onClick={() => select(r)} className={`flex h-14 flex-col justify-end gap-1 rounded-md px-1 py-1 font-mono text-[11px] transition-colors ${selected === r ? "bg-primary text-white" : "text-muted hover:bg-elevated"}`}>
          <span className={`w-full rounded-sm ${selected === r ? "bg-white" : r.won ? "bg-cyan/70" : "bg-[#b6a1ff]/80"}`} style={{ height: 4 + r.kills * 6 }}/>
          <span className="w-full">{r.number}</span>
        </button>)}
      </div>
    </section>
  );
}
