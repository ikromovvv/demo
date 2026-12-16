"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Check, Clapperboard, Gauge, Monitor, Settings2, Smartphone, Sparkles, X, Zap } from "lucide-react";
import type { ClipOptions } from "@/lib/api";
import {
  clipCost, DEFAULT_OPTIONS, FPS_COST, PRIORITY_COST, QUALITY_COST, SLOWMO_COST, VICTIM_POV_COST, type ClipTarget,
} from "@/lib/clipOptions";
import { useT, type Key } from "@/lib/i18n";

const Coin = () => <span aria-hidden="true" className="inline-block h-3 w-3 rounded-full bg-warning ring-1 ring-warning/40" />;

function Price({ n }: { n: number }) {
  return n > 0 ? <span className="inline-flex items-center gap-1 text-xs font-bold text-warning">+{n} <Coin /></span> : null;
}

function Section({ icon: Icon, title, children }: { icon: typeof Monitor; title: string; children: ReactNode }) {
  return (
    <section className="space-y-2.5">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-ink/90">
        <Icon size={16} className="text-muted" aria-hidden="true" /> {title}
      </h3>
      {children}
    </section>
  );
}

function Choice({ selected, onClick, title, sub, extra, icon }: {
  selected: boolean; onClick: () => void; title: string; sub: string; extra?: ReactNode; icon?: ReactNode;
}) {
  return (
    <button type="button" role="radio" aria-checked={selected} onClick={onClick}
      className={`flex min-w-0 flex-1 flex-col gap-1 rounded-xl border p-3 text-left transition-colors ${selected ? "border-primary bg-primary/10" : "border-line bg-elevated hover:border-primary/50"}`}>
      <span className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 font-bold">{icon}{title}</span>
        <span className={`grid h-5 w-5 place-items-center rounded-full ${selected ? "bg-primary text-white" : "ring-1 ring-line"}`}>
          {selected && <Check size={12} aria-hidden="true" />}
        </span>
      </span>
      <span className="flex items-center justify-between gap-2 text-xs text-muted">
        <span className="truncate">{sub}</span>
        {extra}
      </span>
    </button>
  );
}

function Toggle({ on, onChange, label, hint, price, disabled, soon }: {
  on: boolean; onChange?: (v: boolean) => void; label: string; hint?: string; price?: number; disabled?: boolean; soon?: string;
}) {
  return (
    <div className={`flex items-center gap-3 py-2.5 ${disabled ? "opacity-50" : ""}`}>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium">{label}</p>
        {hint && <p className="text-xs text-muted">{hint}</p>}
      </div>
      {soon && <span className="rounded-full bg-warning/15 px-2 py-0.5 text-[10px] font-bold uppercase text-warning">{soon}</span>}
      {!!price && <Price n={price} />}
      <button type="button" role="switch" aria-checked={on} aria-label={label} disabled={disabled}
        onClick={() => onChange?.(!on)}
        className={`relative h-6 w-11 shrink-0 rounded-full transition-colors ${on ? "bg-success" : "bg-line"} disabled:cursor-not-allowed`}>
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white transition-all ${on ? "left-[22px]" : "left-0.5"}`} />
      </button>
    </div>
  );
}

const QUALITIES: { id: ClipOptions["quality"]; sub: Key }[] = [
  { id: "720p", sub: "dlg.q720" }, { id: "1080p", sub: "dlg.q1080" }, { id: "1440p", sub: "dlg.q1440" },
];

export function ClipDialog({ target, credits, onSubmit, onClose }: {
  target: ClipTarget;
  credits: number | null;
  onSubmit: (options: ClipOptions) => Promise<string | null>;
  onClose: () => void;
}) {
  const t = useT();
  const [o, setO] = useState<ClipOptions>(DEFAULT_OPTIONS);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const set = <K extends keyof ClipOptions>(k: K, v: ClipOptions[K]) => setO((p) => ({ ...p, [k]: v }));

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const cost = useMemo(() => clipCost(target.kind, o), [target.kind, o]);
  const short = credits !== null && cost > credits;
  const subtitle = target.kind === "montage"
    ? (target.allKills ? t("mont.all") : `${t("mont.title")} · ${target.rounds.map((r) => `R${r}`).join(", ")}`)
    : `${t("clip.round")} ${target.round}`;
  const vertical = o.format === "9:16";

  async function start() {
    setBusy(true);
    setErr(await onSubmit(o));
    setBusy(false);
  }

  return (
    <div role="dialog" aria-modal="true" aria-label={t("dlg.title")} onClick={onClose}
      className="fixed inset-0 z-50 grid place-items-center bg-black/75 p-4 backdrop-blur-sm">
      <div onClick={(e) => e.stopPropagation()}
        className="flex max-h-[92vh] w-full max-w-lg flex-col overflow-hidden rounded-2xl border border-line bg-surface shadow-2xl">
        <header className="flex items-center gap-3 border-b border-line px-5 py-4">
          <Clapperboard size={22} className="text-primary" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <h2 className="text-lg font-bold leading-tight">{t("dlg.title")}</h2>
            <p className="truncate text-xs text-muted">{subtitle} · {o.quality} · {o.fps} FPS · {o.format}</p>
          </div>
          <button type="button" onClick={onClose} aria-label={t("clip.close")} className="grid h-8 w-8 place-items-center rounded-lg hover:bg-elevated">
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <div className="flex-1 space-y-6 overflow-y-auto px-5 py-5">
          <Section icon={Monitor} title={t("dlg.quality")}>
            <div role="radiogroup" aria-label={t("dlg.quality")} className="flex gap-2">
              {QUALITIES.map(({ id, sub }) => (
                <Choice key={id} selected={o.quality === id} onClick={() => set("quality", id)} title={id === "1440p" ? "2K" : id}
                  sub={t(sub)} extra={<Price n={QUALITY_COST[id]} />} />
              ))}
            </div>
          </Section>

          <Section icon={Gauge} title={t("dlg.fps")}>
            <div role="radiogroup" aria-label={t("dlg.fps")} className="flex gap-2">
              <Choice selected={o.fps === 60} onClick={() => set("fps", 60)} title="60 FPS" sub={t("dlg.f60")} />
              <Choice selected={o.fps === 120} onClick={() => set("fps", 120)} title="120 FPS" sub={t("dlg.f120")} extra={<Price n={FPS_COST[120]} />} />
            </div>
          </Section>

          <Section icon={Smartphone} title={t("dlg.format")}>
            <div role="radiogroup" aria-label={t("dlg.format")} className="flex gap-2">
              <Choice selected={o.format === "16:9"} onClick={() => set("format", "16:9")} title="16:9" sub={t("dlg.h169")}
                icon={<Monitor size={14} aria-hidden="true" />} />
              <Choice selected={o.format === "4:3"} onClick={() => set("format", "4:3")} title="4:3" sub={t("dlg.h43")}
                icon={<Monitor size={14} aria-hidden="true" />} />
              <Choice selected={vertical} onClick={() => set("format", "9:16")} title="9:16" sub={t("dlg.h916")}
                icon={<Smartphone size={14} aria-hidden="true" />} />
            </div>
          </Section>

          <Section icon={Settings2} title={t("dlg.settings")}>
            <div className="divide-y divide-line rounded-xl border border-line bg-elevated/50 px-3">
              <Toggle on={o.hud} onChange={(v) => set("hud", v)} label={t("dlg.hud")} hint={t("dlg.hudX")} />
              <Toggle on={o.xray} onChange={(v) => set("xray", v)} label={t("dlg.xray")} hint={t("dlg.xrayX")} />
              <Toggle on={false} disabled soon={t("dlg.soon")} label={t("dlg.keys")} />
              <Toggle on={false} disabled soon={t("dlg.soon")} label={t("dlg.voice")} />
            </div>
          </Section>

          <Section icon={Sparkles} title={t("dlg.extras")}>
            <div className="divide-y divide-line rounded-xl border border-line bg-elevated/50 px-3">
              <Toggle on={o.slowmo} onChange={(v) => set("slowmo", v)} label={t("dlg.slowmo")} hint={t("dlg.slowmoX")} price={SLOWMO_COST} />
              <Toggle on={o.victim_pov} onChange={(v) => set("victim_pov", v)} label={t("dlg.opp")} hint={t("dlg.oppX")} price={VICTIM_POV_COST} />
              <Toggle on={false} disabled soon={t("dlg.soon")} label={t("dlg.tg")} />
            </div>
          </Section>
        </div>

        <footer className="space-y-3 border-t border-line bg-surface px-5 py-4">
          <div>
            <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-muted"><Zap size={13} aria-hidden="true" /> {t("dlg.speed")}</p>
            <div role="radiogroup" aria-label={t("dlg.speed")} className="grid grid-cols-3 gap-1 rounded-xl bg-elevated p-1">
              {([["fast", "dlg.fast", PRIORITY_COST.fast], ["standard", "dlg.std", 0], ["economy", "dlg.eco", 0]] as const).map(([id, label, price]) => (
                <button key={id} type="button" role="radio" aria-checked={o.priority === id} onClick={() => set("priority", id)}
                  className={`flex flex-col items-center rounded-lg py-1.5 text-sm font-semibold transition-colors ${o.priority === id ? "bg-line text-ink" : "text-muted hover:text-ink"}`}>
                  {t(label)}
                  <span className="text-[11px] font-normal">{id === "economy" ? t("dlg.ecoX") : price ? <Price n={price} /> : " "}</span>
                </button>
              ))}
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="min-w-0 flex-1 text-sm">
              <p className="flex items-center gap-1.5">
                <span className="text-muted">{t("dlg.cost")}:</span>
                <b className="inline-flex items-center gap-1">{cost ? <>{cost} <Coin /></> : t("dlg.free")}</b>
              </p>
              {credits !== null && (
                <p className={`text-xs ${short ? "text-error" : "text-muted"}`}>
                  {short ? t("dlg.noCredits") : t("dlg.balance")}: {credits}
                </p>
              )}
            </div>
            <button type="button" onClick={start} disabled={busy || short}
              className="rounded-xl bg-primary px-5 py-2.5 text-sm font-bold text-white shadow-lg shadow-primary/30 transition-opacity hover:bg-primary/90 disabled:opacity-50">
              {t("dlg.start")}
            </button>
          </div>
          {err && <p role="alert" className="text-sm text-error">{err}</p>}
        </footer>
      </div>
    </div>
  );
}
