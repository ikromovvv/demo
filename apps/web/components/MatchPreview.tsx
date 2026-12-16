"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowUpRight, Clapperboard, Crosshair, Play, Pause } from "lucide-react";
import { sampleMatch, SAMPLE_ME } from "@/lib/data";
import { previewFrame, previewRounds } from "@/lib/round-preview";
import { useT } from "@/lib/i18n";

const sample = sampleMatch();
const rounds = previewRounds(sample, SAMPLE_ME);
const best = rounds.reduce((a, b) => a.events.length >= b.events.length ? a : b);
const speed = 4;
function clock(ticks: number) {
  const seconds = Math.floor(ticks / sample.tickrate);
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

export function MatchPreview() {
  const t = useT();
  const [selected, select] = useState(best);
  const [elapsed, seek] = useState(best.duration);
  const [playing, play] = useState(false);
  const frame = previewFrame(selected, elapsed);
  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    const timer = window.setInterval(() => {
      const now = performance.now();
      const ticks = (now - last) * speed * sample.tickrate / 1000;
      last = now;
      seek((prev) => Math.min(selected.duration, prev + ticks));
    }, 50);
    return () => window.clearInterval(timer);
  }, [playing, selected]);
  useEffect(() => {
    if (elapsed >= selected.duration) play(false);
  }, [elapsed, selected]);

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
          <span className="rounded-l-md bg-cyan px-3 py-1 text-bg">{frame.score.wins}</span>
          <span className="bg-[#090e1e]/95 px-4 py-1 font-mono">R{selected.number}</span>
          <span className="rounded-r-md bg-[#b6a1ff] px-3 py-1 text-bg">{frame.score.losses}</span>
        </div>
        <div aria-live={playing ? "off" : "polite"} className="absolute inset-x-4 bottom-3 flex items-end justify-between sm:bottom-5">
          <div><div className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-cyan"><Crosshair size={14}/> Player1</div>
            <span className="text-3xl font-black tracking-tight sm:text-5xl">{frame.kills}K</span>
            <span className="ml-2 font-mono text-xs text-white/80">{frame.headshots} HS</span>
          </div>
          <span className="rounded-md bg-black/50 px-2 py-1 font-mono text-xs">{clock(elapsed)} / {clock(selected.duration)}</span>
        </div>
      </div>
      <div className="mt-3 flex items-center gap-3">
        <button type="button" aria-label={playing ? t("rp.pause") : t("rp.play")}
          onClick={() => {
            if (elapsed >= selected.duration) seek(0);
            play(!playing);
          }}
          className="grid size-10 shrink-0 place-items-center rounded-full bg-cyan text-bg hover:brightness-110">
          {playing ? <Pause size={17} fill="currentColor"/> : <Play size={17} fill="currentColor"/>}
        </button>
        <div className="min-w-0 flex-1">
          <div className="flex justify-between text-xs font-medium">
            <span>{t("land.timeline")}</span>
            <span className="font-mono text-muted">{speed}×</span>
          </div>
          <div className="relative flex h-6 items-center">
            <input type="range" min={0} max={selected.duration} value={Math.floor(elapsed)}
              aria-label={t("rp.seek")} aria-valuetext={clock(elapsed)}
              onChange={(e) => { play(false); seek(e.target.valueAsNumber); }}
              className="h-6 w-full cursor-pointer accent-cyan" />
            <div className="pointer-events-none absolute inset-x-2 bottom-0">
              {selected.events.map((event, index) => <i key={index} className="absolute bottom-0 h-1.5 w-0.5 bg-cyan"
                style={{ left: ((event.tick - selected.start) / selected.duration) * 100 + "%" }} />)}
            </div>
          </div>
        </div>
      </div>
      <div className="mt-4 flex items-center justify-between px-1 text-xs">
        <span className="font-semibold">{t("mp.roundsH")}</span>
        <Link href="/matches/sample" className="flex items-center gap-1 text-cyan hover:underline">{t("land.sample")} <ArrowUpRight size={14}/></Link>
      </div>
      <div className="mt-2 grid grid-cols-8 gap-1 sm:grid-cols-[repeat(16,minmax(0,1fr))]" role="group" aria-label={t("mp.roundsH")}>
        {rounds.map((r) => <button key={r.number} aria-label={`${t("clip.round")} ${r.number} · ${r.events.length}K`} aria-pressed={r === selected}
          onClick={() => { play(false); select(r); seek(r.duration); }} className={`flex h-14 flex-col justify-end gap-1 rounded-md px-1 py-1 font-mono text-[11px] transition-colors ${selected === r ? "bg-deep text-white" : "text-muted hover:bg-elevated"}`}>
          <span className={`w-full rounded-sm ${selected === r ? "bg-white" : r.won ? "bg-cyan/70" : "bg-[#b6a1ff]/80"}`} style={{ height: 4 + r.events.length * 6 }}/>
          <span className="w-full">{r.number}</span>
        </button>)}
      </div>
    </section>
  );
}
