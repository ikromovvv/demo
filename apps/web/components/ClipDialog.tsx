"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Check, Clapperboard, Gauge, Monitor, Settings2, Smartphone, Sparkles, Square, X, Zap } from "lucide-react";
import { API_URL, getToken, quoteMontage, renderCapabilities, type ClipOptions, type MontageQuote, type MontageSource } from "@/lib/api";
import {
  HUD_COLORS, hudPaletteAvailable, availableUhdSurcharge, localizedHudAvailable, withHudLanguage, effectiveUhdSurcharge, withUhdSurcharge, clipCost, DEFAULT_OPTIONS, FPS_COST, PRIORITY_COST, QUALITY_COST, SLOWMO_COST, VICTIM_POV_COST, type ClipTarget, normalizeClipOptions, withHud, withTemplate,
} from "@/lib/clipOptions";
import { renderRequestErrorKey } from "@/lib/clipQueue";
import { BRAND_FIELDS, brandingAvailable, readBranding, withoutBranding, presetStorageKey } from "@/lib/montagePresets";
import { sourceRoundCount } from "@/lib/montageSources";
import { LANGS, useI18n, type Key, type Lang } from "@/lib/i18n";
import { useAccount } from "./AppShell";
import { LogoPicker, LogoPreview } from "./LogoPicker";
import { markAvailable } from "@/lib/logoMark";
import { MontagePresets } from "./MontagePresets";
import { MontagePicker } from "./MontagePicker";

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
    <button type="button" aria-pressed={selected} onClick={onClick}
      className={`flex min-w-0 flex-1 flex-col gap-1 rounded-xl border p-3 text-left transition-colors ${selected ? "border-primary bg-primary/10" : "border-line bg-elevated hover:border-primary/50"}`}>
      <span className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 font-bold">{icon}{title}</span>
        <span className={`grid h-5 w-5 place-items-center rounded-full ${selected ? "bg-primary text-white" : "ring-1 ring-line"}`}>
          {selected && <Check size={12} aria-hidden="true" />}
        </span>
      </span>
      <span className="flex items-center justify-between gap-2 text-xs text-muted">
        <span className="leading-snug">{sub}</span>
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

const QUALITIES: { id: keyof typeof QUALITY_COST; sub: Key }[] = [
  { id: "720p", sub: "dlg.q720" }, { id: "1080p", sub: "dlg.q1080" }, { id: "1440p", sub: "dlg.q1440" },
];

const STYLES: { id: ClipOptions["template"]; name: Key; description: Key; art: string }[] = [
  { id: "classic", name: "studio.classic", description: "studio.classicHint", art: "bg-gradient-to-br from-slate-600 to-slate-950 text-slate-200" },
  { id: "pulse", name: "studio.pulse", description: "studio.pulseHint", art: "bg-[repeating-linear-gradient(115deg,#08252e_0px,#08252e_12px,#155465_13px,#08252e_15px)] text-cyan" },
  { id: "cinema", name: "studio.cinema", description: "studio.cinemaHint", art: "bg-[radial-gradient(ellipse_at_center,#8b5237,#272139_65%,#12121c)] text-amber-200" },
  { id: "hype", name: "studio.hype", description: "studio.hypeHint", art: "bg-gradient-to-br from-[#5d1357] via-[#281133] to-[#061e29] text-fuchsia-200" },
  { id: "square", name: "studio.square", description: "studio.squareHint", art: "bg-gradient-to-br from-emerald-900 via-teal-950 to-slate-950 text-emerald-200" },
];

type ClipDialogProps = {
  preview?: boolean;
  target: ClipTarget;
  credits: number | null;
  onSubmit: (options: ClipOptions, montage?: { sources: MontageSource[]; quote: string }) => Promise<string | null>;
  onClose: () => void;
};

export function ClipDialog(props: ClipDialogProps) {
  const { id: accountId, sessionEpoch } = useAccount();
  const storageKey = !props.preview && props.target.kind === "montage" ? presetStorageKey(accountId, API_URL) : null;
  return <ClipStudio key={sessionEpoch} {...props} storageKey={storageKey} />;
}

function ClipStudio({ target, credits, onSubmit, onClose, preview = false, storageKey }: ClipDialogProps & { storageKey: string | null }) {
  const { t, lang } = useI18n();
  const [draft, setO] = useState<ClipOptions>(() => {
    const options = normalizeClipOptions(withUhdSurcharge({ ...DEFAULT_OPTIONS, ...target.initialOptions }, null));
    return options.broadcast_hud ? withHud(options, "broadcast") : options;
  });
  const [token] = useState(getToken);
  const [uhdSurcharge, setUhdSurcharge] = useState<number | null>(null);
  const [localizedHud, setLocalizedHud] = useState(false);
  const effectiveSurcharge = effectiveUhdSurcharge(draft.quality, uhdSurcharge);
  const [canBrand, setCanBrand] = useState(false);
  const branding = useMemo(() => readBranding(draft), [draft]);
  const [canMark, setCanMark] = useState(false);
  const [markPending, setMarkPending] = useState(false);
  const [pickerVersion, resetPicker] = useState(0);
  const hasBranding = !!draft.logo_mark || BRAND_FIELDS.some((key) => !!draft[key]);
  const brandBlocked = markPending || (!!draft.logo_mark && !canMark) || !branding || (!canBrand && Object.keys(branding).length > 0);
  const o = useMemo(() => withHudLanguage(withUhdSurcharge({
    ...withoutBranding(draft), ...branding,
  }, effectiveSurcharge), draft.hud_lang), [draft, effectiveSurcharge, branding]);
  const [paletteAvailable, setPaletteAvailable] = useState(false);
  const palette = o.hud_palette ?? "default";
  const colors = HUD_COLORS[palette] ?? HUD_COLORS.default;
  const hudBlocked = (!!o.hud_lang && !localizedHud) || (!!o.hud_palette && !paletteAvailable);
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [sources, setSources] = useState<MontageSource[]>([]);
  const [quoted, setQuoted] = useState<{ options: ClipOptions; sources: MontageSource[]; value: MontageQuote } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const set = <K extends keyof ClipOptions>(k: K, v: ClipOptions[K]) => setO((p) => ({ ...p, [k]: v }));

  useEffect(() => {
    const node = dialog.current;
    node?.showModal();
    return () => node?.close();
  }, []);

  useEffect(() => {
    if (preview || !token) return;
    const controller = new AbortController();
    renderCapabilities(token, controller.signal).catch(() => null).then((response) => {
      if (controller.signal.aborted || getToken() !== token) return;
      setUhdSurcharge(availableUhdSurcharge(response));
      setCanMark(markAvailable(response));
      setCanBrand(brandingAvailable(response));
      setPaletteAvailable(hudPaletteAvailable(response));
      setLocalizedHud(localizedHudAvailable(response));
    });
    return () => controller.abort();
  }, [preview, token]);

  const quote = quoted?.options === o && quoted.sources === sources ? quoted.value : null;
  const estimatedCost = useMemo(() => clipCost(target.kind, o), [target.kind, o]);
  const cost = target.crossMatch ? quote?.credit_cost : estimatedCost;
  const short = credits !== null && cost !== undefined && cost > credits;
  const subtitle = target.kind === "montage"
    ? (target.allKills ? t("mont.all") : `${t("mont.title")} · ${target.rounds.map((r) => `R${r}`).join(", ")}`)
    : `${t("clip.round")} ${target.round}`;
  const vertical = o.format === "9:16";

  async function start() {
    if (busy || brandBlocked || hudBlocked || !token || getToken() !== token) return;
    setBusy(true);
    setErr(null);
    try {
      if (target.crossMatch && !quote) {
        const value = await quoteMontage({ kind: "montage", steamid: target.steamid, options: o, sources });
        setQuoted({ options: o, sources, value });
      } else {
        const error = await onSubmit(o, quote ? { sources, quote: quote.quote } : undefined);
        setErr(error);
        if (error) setQuoted(null);
      }
    } catch (error) {
      const failure = error as Error & { code?: string };
      const key = renderRequestErrorKey(failure);
      setErr(key ? t(key)
        : failure.code === "demo_expired" ? t("mont.multiExpired") : failure.message);
      setQuoted(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog ref={dialog} aria-labelledby="clip-studio-title" onCancel={(event) => { event.preventDefault(); if (!busy) onClose(); }}
      onClick={(event) => { if (event.target === event.currentTarget && !busy) onClose(); }}
      className="fixed inset-0 m-auto max-h-[94dvh] w-[calc(100%-1rem)] max-w-3xl overflow-hidden rounded-2xl border border-line bg-surface p-0 text-ink shadow-2xl backdrop:bg-black/80 backdrop:backdrop-blur-sm">
      <div className="flex max-h-[94dvh] flex-col">
        <header className="flex items-center gap-3 border-b border-line px-5 py-4">
          <Clapperboard size={22} className="text-primary" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <h2 id="clip-studio-title" className="text-lg font-bold leading-tight">{t(target.crossMatch ? "mont.multi" : target.kind === "montage" ? "mont.studio" : "dlg.title")}</h2>
            <p className="text-xs text-muted">{target.kind === "montage" && !target.allKills
              ? t("studio.roundCount", { n: target.crossMatch ? sourceRoundCount(sources) : target.rounds.length }) : subtitle} · {o.quality} · {o.fps} FPS · {o.format === "4:3-stretched" ? t("dlg.stretch43") : o.format}</p>
          </div>
          <button type="button" onClick={onClose} disabled={busy} aria-label={t("clip.close")} className="grid h-8 w-8 place-items-center rounded-lg hover:bg-elevated">
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        {/* The box that scrolls is a div: a fieldset does not reliably scroll as a flex item, its content painted over the footer. */}
        <div className="min-h-0 flex-1 overflow-y-auto">
        <fieldset disabled={busy} className="min-w-0 space-y-6 px-4 py-4 sm:px-5 sm:py-5">
          {target.crossMatch && <MontagePicker steamid={target.steamid} sources={sources} onChange={(next) => {
            setSources(next);
            setErr(null);
          }} />}
          {!target.crossMatch && target.kind === "montage" && !target.allKills && (
            <ul className="flex flex-wrap gap-1.5" aria-label={t("mont.pick")}>
              {target.rounds.map((round) => <li key={round} className="rounded bg-elevated px-2 py-1 font-mono text-xs text-muted">R{round}</li>)}
            </ul>
          )}
          {storageKey && <MontagePresets key={storageKey} storageKey={storageKey} options={draft} disableSave={markPending || !branding} onApply={(options) => {
            resetPicker((n) => n + 1);
            setMarkPending(false);
            setO(withUhdSurcharge(options, uhdSurcharge));
            setQuoted(null);
            setErr(null);
          }} />}
          <Section icon={Clapperboard} title={t("studio.style")}>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5" role="group" aria-label={t("studio.style")}>
              {STYLES.map(({ id, name, description, art }) => (
                <button type="button" key={id} aria-pressed={o.template === id} onClick={() => setO((options) => withTemplate(options, id))}
                  className={`flex flex-col overflow-hidden rounded-xl border text-left ${o.template === id ? "border-cyan bg-cyan/10" : "border-line bg-elevated hover:border-cyan/50"}`}>
                  <span aria-hidden="true" className={`relative block h-14 w-full overflow-hidden border-b border-white/10 ${art}`}>
                    {id === "hype" && <span className="absolute left-auto right-3 top-1/2 grid h-11 w-7 -translate-y-1/2 rotate-12 place-items-center rounded-md border border-fuchsia-200/70 bg-black/45 font-mono text-[8px] shadow-[0_0_13px_#dd36be]">9:16</span>}
                    {id === "square" && <span className="absolute right-3 top-1/2 grid size-10 -translate-y-1/2 place-items-center rounded-md border border-emerald-200/60 bg-black/45 font-mono text-[9px]">1:1</span>}
                    <span className="absolute bottom-2 left-3 flex gap-1">
                      {[0, 1, 2, 3, 4].map((i) => <span key={i} className={`h-1 rounded-full bg-current ${id === "pulse" ? "w-2" : "w-5"} ${i % 2 ? "opacity-40" : "opacity-80"}`} />)}
                    </span>
                  </span>
                  <span className="block p-2.5">
                    <span className="flex items-center justify-between gap-2 text-sm font-bold">{t(name)}{o.template === id && <Check size={15} aria-hidden="true" />}</span>
                    <span className="mt-0.5 block text-xs text-muted">{t(description)}</span>
                  </span>
                </button>
              ))}
            </div>
          </Section>

          <div className="rounded-xl border border-line bg-elevated/50 px-3">
            <Toggle on={o.beat} onChange={(value) => set("beat", value)} label={t("studio.beat")} hint={t("studio.beatHint")} />
          </div>

          <Section icon={Sparkles} title={t("studio.fx")}>
            <div className="grid gap-x-5 rounded-xl border border-line bg-elevated/50 px-3 sm:grid-cols-2">
              <Toggle on={o.shake} onChange={(value) => set("shake", value)} label={t("studio.shake")} />
              <Toggle on={o.freeze} onChange={(value) => set("freeze", value)} label={t("studio.freeze")} />
            </div>
          </Section>
          <Section icon={Monitor} title={t("studio.overlay")}>
            <div className="grid gap-3 rounded-xl border border-line bg-elevated/50 p-3 sm:grid-cols-2 sm:items-center">
              <div className="space-y-2">
                <label htmlFor="clip-hud" className="sr-only">{t("studio.overlay")}</label>
                <select id="clip-hud" value={o.broadcast_hud ? "broadcast" : o.hud ? "game" : "none"}
                  onChange={(event) => {
                    const mode = event.target.value;
                    if (mode === "broadcast" || mode === "game" || mode === "none") setO((options) => withHud(options, mode));
                  }}
                  className="w-full rounded-lg border border-line bg-surface p-2 text-sm">
                  <option value="game">{t("dlg.hud")}</option>
                  <option value="broadcast">{t("studio.broadcast")}</option>
                  <option value="none">{t("studio.clean")}</option>
                </select>
                <p className="text-xs text-muted">{t(o.broadcast_hud ? "studio.broadcastHint" : o.hud ? "dlg.hudX" : "studio.cleanHint")}</p>
                {o.broadcast_hud && <label className="block space-y-1 text-xs text-muted">
                  <span>{t("hud.language")}</span>
                  <select className="block w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
                    value={o.hud_lang ?? "en"} onChange={(event) => set("hud_lang", event.target.value as Lang)}>
                    {(Object.keys(LANGS) as Lang[]).map((id) => (
                      <option key={id} lang={id} value={id} disabled={id !== "en" && !localizedHud}>{LANGS[id]}</option>
                    ))}
                  </select>
                  {!localizedHud && !preview && <span className="block">{t("hud.agent")}</span>}
                </label>}
                {o.broadcast_hud && <fieldset className="space-y-2 text-xs">
                  <legend className="text-muted">{t("hud.palette")}</legend>
                  <div className="flex flex-wrap gap-1.5">
                    {(["default", "mint", "sunset"] as const).map((id) => (
                      <button type="button" key={id} aria-pressed={id === palette}
                        disabled={id !== "default" && !paletteAvailable && !preview}
                        onClick={() => set("hud_palette", id === "default" ? undefined : id)}
                        className="flex min-h-10 items-center gap-1.5 rounded-lg border border-line px-2 aria-pressed:border-cyan aria-pressed:bg-cyan/10 disabled:opacity-60">
                        <span aria-hidden="true" className="flex overflow-hidden rounded-full">
                          {HUD_COLORS[id].map((color) => <span key={color} className="h-3 w-1.5" style={{ backgroundColor: color }} />)}
                        </span>
                        {t(`hud.${id}`)}
                      </button>
                    ))}
                  </div>
                  {!paletteAvailable && !preview && <p role="status" className="text-muted">{t("hud.paletteAgent")}</p>}
                </fieldset>}
              </div>
              <div className="space-y-1">
                <div aria-hidden="true" className="relative h-24 overflow-hidden rounded-lg bg-gradient-to-br from-[#25344e] via-[#151e31] to-[#34444b]">
                  <span className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 font-mono text-sm text-white/60">+</span>
                  {o.broadcast_hud && <>
                    <span className="absolute inset-x-3 top-2 flex justify-center gap-2 rounded bg-black/80 px-2 py-1 font-mono text-[10px] font-bold text-white"><span style={{ color: colors[0] }}>T1 · 8</span><span>0:42</span><span style={{ color: colors[1] }}>7 · T2</span></span>
                    <span className="absolute inset-x-3 bottom-2 rounded bg-black/75 p-1 text-center font-mono text-[10px]">Player1 · K/D/A 12 / 6 / 3</span>
                  </>}
                  {o.hud && <span className="absolute inset-x-3 bottom-2 flex justify-between font-mono text-[10px] text-white"><span>100 HP</span><span>24 / 90</span></span>}
                </div>
                <p className="text-center text-[11px] text-muted">{t("studio.example")}</p>
              </div>
            </div>
          </Section>

          <Section icon={Clapperboard} title={t("brand.title")}>
            <div className="grid gap-3 sm:grid-cols-[1fr_1fr_8rem]">
              {BRAND_FIELDS.map((key) => {
                const value = draft[key] ?? "";
                const invalid = !readBranding({ [key]: value });
                return <label key={key} className="min-w-0 space-y-1 text-xs">
                  <span className="flex justify-between gap-1">
                    {t(`brand.${key}`)}
                    <span className="text-muted">{Array.from(value.trim().normalize("NFC")).length}/{key === "logo_text" ? 4 : 32}</span>
                  </span>
                  <input type="text" autoComplete="off" value={value} maxLength={128}
                    disabled={(key === "logo_text" && !!draft.logo_mark) || (!preview && !canBrand && !hasBranding)}
                    aria-invalid={invalid} aria-describedby="brand-help"
                    className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-base aria-invalid:border-red-400 disabled:opacity-50"
                    onChange={(event) => set(key, event.target.value)} />
                </label>;
              })}
            </div>
            <LogoPicker key={pickerVersion} value={draft.logo_mark} available={preview || canMark}
              onPending={setMarkPending} onChange={(mark) => setO((current) => ({
                ...current, logo_mark: mark, logo_text: mark ? undefined : current.logo_text,
              }))} />
            {branding && Object.keys(branding).length > 0 && (
              <div aria-hidden="true" className="grid grid-cols-2 gap-2">
                {(["intro_text", "outro_text"] as const).map((key) => (
                  <div key={key} className="relative flex min-h-28 min-w-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#25344e] via-[#151e31] to-[#34444b] px-2 py-8">
                    <span className="absolute left-2 top-2 text-[10px] text-white/70">{t(`brand.${key}`)}</span>
                    {branding[key] && <bdi className="max-w-full break-all rounded-md border border-slate-600 bg-[#0c1422] px-2 py-1.5 text-center text-xs font-bold text-white">
                      <span className="mx-auto mb-1 block h-0.5 w-5 bg-cyan" />{branding[key]}
                    </bdi>}
                    {branding.logo_mark && <span className="absolute bottom-2 right-2 h-5 w-5"><LogoPreview value={branding.logo_mark} /></span>}
                    {branding.logo_text && <span className="absolute bottom-2 left-2 rounded bg-[#0c1422] px-2 py-1 text-[10px] font-bold text-white">{branding.logo_text}</span>}
                  </div>
                ))}
              </div>
            )}
            <p id="brand-help" role="status" className="text-xs text-muted">
              {t(!branding ? "brand.invalid" : !canBrand && !preview ? "brand.agent" : "brand.hint")}
            </p>
            {hasBranding && <button type="button" className="text-xs font-semibold text-cyan"
              onClick={() => {
                setMarkPending(false);
                resetPicker((n) => n + 1);
                setO((previous) => withoutBranding(previous));
              }}>{t("brand.clear")}</button>}
          </Section>

          <details className="space-y-5 rounded-xl border border-line p-3">
            <summary className="cursor-pointer text-sm font-semibold">{t("studio.advanced")}</summary>
            <Section icon={Monitor} title={t("dlg.quality")}>
              <div role="group" aria-label={t("dlg.quality")} className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {QUALITIES.map(({ id, sub }) => (
                  <Choice key={id} selected={o.quality === id} onClick={() => set("quality", id)} title={id === "1440p" ? "2K" : id}
                    sub={t(sub)} extra={<Price n={QUALITY_COST[id]} />} />
                ))}
                {uhdSurcharge !== null && <Choice selected={o.quality === "2160p"} onClick={() => set("quality", "2160p")}
                  title="4K" sub="2160p" extra={<Price n={uhdSurcharge} />} />}
              </div>
            </Section>

            <Section icon={Gauge} title={t("dlg.fps")}>
              <div role="group" aria-label={t("dlg.fps")} className="flex gap-2">
                <Choice selected={o.fps === 60} onClick={() => set("fps", 60)} title="60 FPS" sub={t("dlg.f60")} />
                <Choice selected={o.fps === 120} onClick={() => set("fps", 120)} title="120 FPS" sub={t("dlg.f120")} extra={<Price n={FPS_COST[120]} />} />
              </div>
            </Section>

            <Section icon={Smartphone} title={t("dlg.format")}>
              {o.template === "hype" || o.template === "square" ? (
                <p className="text-sm text-muted">{t(o.template === "hype" ? "studio.hypeVertical" : "studio.squareLocked")}</p>
              ) : (
              <div role="group" aria-label={t("dlg.format")} className="grid gap-2 sm:grid-cols-2">
                <Choice selected={o.format === "16:9"} onClick={() => set("format", "16:9")} title="16:9" sub={t("dlg.h169")}
                  icon={<Monitor size={14} aria-hidden="true" />} />
                <Choice selected={o.format === "4:3"} onClick={() => set("format", "4:3")} title="4:3" sub={t("dlg.h43")}
                  icon={<Monitor size={14} aria-hidden="true" />} />
                <Choice selected={o.format === "4:3-stretched"} onClick={() => set("format", "4:3-stretched")}
                  title={t("dlg.stretch43")} sub={t("dlg.h43stretched")} />
                <Choice selected={vertical} onClick={() => set("format", "9:16")} title="9:16" sub={t("dlg.h916")}
                  icon={<Smartphone size={14} aria-hidden="true" />} />
                <Choice selected={o.format === "1:1"} onClick={() => set("format", "1:1")} title="1:1" sub={t("dlg.h11")}
                  icon={<Square size={14} aria-hidden="true" />} />
              </div>
              )}
            </Section>

            <Section icon={Settings2} title={t("dlg.settings")}>
              <div className="divide-y divide-line rounded-xl border border-line bg-elevated/50 px-3">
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
          </details>
        </fieldset>
        </div>

        {preview ? (
          <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-4">
            <p className="max-w-sm text-sm text-muted">{t("studio.preview")}</p>
            <Link href="/matches" className="btn-primary rounded-xl px-4 py-2.5 text-sm font-semibold">{t("land.upload")}</Link>
          </footer>
        ) : <footer className="space-y-3 border-t border-line bg-surface px-5 py-4">
          <div>
            <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-muted"><Zap size={13} aria-hidden="true" /> {t("dlg.speed")}</p>
            <div role="group" aria-label={t("dlg.speed")} className="grid grid-cols-3 gap-1 rounded-xl bg-elevated p-1">
              {([["fast", "dlg.fast", PRIORITY_COST.fast], ["standard", "dlg.std", 0], ["economy", "dlg.eco", 0]] as const).map(([id, label, price]) => (
                <button key={id} type="button" aria-pressed={o.priority === id} disabled={busy} onClick={() => set("priority", id)}
                  className={`flex flex-col items-center rounded-lg py-1.5 text-sm font-semibold transition-colors ${o.priority === id ? "bg-line text-ink" : "text-muted hover:text-ink"}`}>
                  {t(label)}
                  <span className="text-[11px] font-normal">{id === "economy" ? t("dlg.ecoX") : price ? <Price n={price} /> : " "}</span>
                </button>
              ))}
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="min-w-0 flex-1 text-sm">
              <div aria-live="polite">
                {cost !== undefined && <p className="flex items-center gap-1.5">
                  <span className="text-muted">{t("dlg.cost")}:</span>
                  <b className="inline-flex items-center gap-1">{cost ? <>{cost} <Coin /></> : t("dlg.free")}</b>
                </p>}
                {quote && <p className="text-xs text-muted">{t("mont.multiDuration", {
                  s: new Intl.NumberFormat(lang, { maximumFractionDigits: 2 }).format(quote.duration_s),
                })}</p>}
              </div>
              {credits !== null && (
                <p className={`text-xs ${short ? "text-error" : "text-muted"}`}>
                  {short ? t("dlg.noCredits") : t("dlg.balance")}: {credits}
                </p>
              )}
            </div>
            <button type="button" onClick={start} disabled={busy || brandBlocked || hudBlocked || short || (!!target.crossMatch && sources.length < 2)}
              className="rounded-xl bg-primary px-5 py-2.5 text-sm font-bold text-white shadow-lg shadow-primary/30 transition-opacity hover:bg-primary/90 disabled:opacity-50">
              {t(busy && target.crossMatch ? "mont.multiWorking" : target.crossMatch
                ? quote ? "mont.multiConfirm" : "mont.multiQuote"
                : "dlg.start")}
            </button>
          </div>
          {err && <p role="alert" className="text-sm text-error">{err}</p>}
        </footer>}
      </div>
    </dialog>
  );
}
