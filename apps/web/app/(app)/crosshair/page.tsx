"use client";

import { Check, Clipboard, Crosshair as Target, Maximize, RotateCcw, Save, Shuffle, Trash2, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type CSSProperties } from "react";
import { TrainingScene, scenes } from "@/components/TrainingScene";
import { useAccount } from "@/components/AppShell";
import {
  consoleCommands, crosshairStorageKey, crosshairStyles, defaultCrosshair, parseCrosshairCommands, ranges, readSavedCrosshairs, swatches,
  type Crosshair, type RangeKey, type SavedCrosshair,
} from "@/lib/crosshair-editor";
import { useI18n } from "@/lib/i18n";
import studio from "./studio.module.css";

const text = {
  en: { title: "Crosshair editor", lead: "Tune your CS2 crosshair and preview it at rest before applying your settings.", preview: "Preview", zoom: "Zoom", background: "Background", dark: "Dark", grid: "Grid", light: "Light", settings: "Crosshair settings", style: "Style", length: "Length", thickness: "Thickness", gap: "Gap", alpha: "Opacity", color: "Color", dot: "Center dot", outline: "Outline", tShape: "T-shape", recoil: "Follow recoil", reset: "Reset", random: "Randomize", presets: "Saved presets", name: "Preset name", save: "Save", saved: "Saved in this browser.", blocked: "Could not save in this browser.", limit: "Save up to 12 presets.", signIn: "Sign in to save presets on this browser.", remove: "Remove", command: "CS2 console commands", copy: "Copy commands", copied: "Copied", copyFailed: "Select and copy the commands from the text box.", paste: "Paste console commands", apply: "Apply", invalid: "Check the commands and use values supported by this editor." },
  uz: { title: "Nishon muharriri", lead: "CS2 nishonini sozlang va qo‘llashdan oldin tinch holatda ko‘ring.", preview: "Ko‘rib chiqish", zoom: "Masshtab", background: "Fon", dark: "Qorong‘i", grid: "To‘r", light: "Yorug‘", settings: "Nishon sozlamalari", style: "Uslub", length: "Uzunlik", thickness: "Qalinlik", gap: "Oraliq", alpha: "Shaffoflik", color: "Rang", dot: "Markaziy nuqta", outline: "Kontur", tShape: "T shakli", recoil: "Qaytishni kuzatish", reset: "Qayta tiklash", random: "Tasodifiy", presets: "Saqlangan variantlar", name: "Variant nomi", save: "Saqlash", saved: "Shu brauzerda saqlandi.", blocked: "Brauzerda saqlab bo‘lmadi.", limit: "12 tagacha variantni saqlash mumkin.", signIn: "Variantlarni saqlash uchun akkauntingizga kiring.", remove: "O‘chirish", command: "CS2 konsol buyruqlari", copy: "Buyruqlarni nusxalash", copied: "Nusxalandi", copyFailed: "Buyruqlarni matn maydonidan nusxalang.", paste: "Konsol buyruqlarini kiriting", apply: "Qo‘llash", invalid: "Buyruqlar va qiymatlar muharrirda ishlashini tekshiring." },
  ru: { title: "Редактор прицела", lead: "Настройте прицел CS2 и проверьте его в покое перед применением.", preview: "Предпросмотр", zoom: "Масштаб", background: "Фон", dark: "Тёмный", grid: "Сетка", light: "Светлый", settings: "Настройки прицела", style: "Стиль", length: "Длина", thickness: "Толщина", gap: "Зазор", alpha: "Непрозрачность", color: "Цвет", dot: "Точка в центре", outline: "Обводка", tShape: "Т-образный", recoil: "Следовать за отдачей", reset: "Сбросить", random: "Случайный", presets: "Сохранённые варианты", name: "Название варианта", save: "Сохранить", saved: "Сохранено в этом браузере.", blocked: "Не удалось сохранить в браузере.", limit: "Можно сохранить до 12 вариантов.", signIn: "Войдите, чтобы сохранять варианты в этом браузере.", remove: "Удалить", command: "Консольные команды CS2", copy: "Скопировать команды", copied: "Скопировано", copyFailed: "Выделите и скопируйте команды из поля.", paste: "Вставьте консольные команды", apply: "Применить", invalid: "Проверьте команды и допустимые для редактора значения." },
};
const extra = {
  en: { styles: ["Dynamic cross", "Dynamic circle", "Classic cross", "Static circle", "Static cross", "Shot feedback", "Dot only", "Dynamic corners", "Static square", "Static corners"], range: "Range", full: "Fullscreen preview", close: "Close preview", size: "Dimensions", toggles: "Crosshair behavior", none: "Off", half: "Half", solid: "Full", outlineColor: "Outline color" },
  uz: { styles: ["Dinamik xoch", "Dinamik doira", "Klassik xoch", "Statik doira", "Statik xoch", "O‘qqa javob", "Faqat nuqta", "Dinamik burchaklar", "Statik kvadrat", "Statik burchaklar"], range: "Maydon", full: "To‘liq ekran", close: "Ko‘rinishni yopish", size: "O‘lchamlar", toggles: "Nishon harakati", none: "O‘chiq", half: "Yarim", solid: "To‘liq", outlineColor: "Kontur rangi" },
  ru: { styles: ["Динамический крест", "Динамический круг", "Классический крест", "Статический круг", "Статический крест", "Реакция на выстрел", "Только точка", "Динамические углы", "Статический квадрат", "Статические углы"], range: "Полигон", full: "Полноэкранный просмотр", close: "Закрыть просмотр", size: "Размеры", toggles: "Поведение прицела", none: "Выкл.", half: "Половина", solid: "Полная", outlineColor: "Цвет обводки" },
};
const control = `${studio.control} inline-flex min-h-10 items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold disabled:opacity-50`;
const input = `${studio.input} min-h-10 w-full min-w-0 rounded-lg px-3 py-2 text-sm`;
const backgrounds = [...scenes, "range", "grid", "dark", "light"] as const;
const outlineSwatches = ["#000000", "#ffffff", "#bd70ef", "#ff5b78", "#e9ae47", "#249394"] as const;

export default function CrosshairPage() {
  const { id, sessionEpoch } = useAccount();
  return <Editor key={`${id}:${sessionEpoch}`} accountId={id} />;
}

function Editor({ accountId }: { accountId: number | null }) {
  const { lang } = useI18n();
  const language = lang === "uz" || lang === "ru" ? lang : "en";
  const t = { ...text[language], ...extra[language] };
  const [settings, setSettings] = useState(defaultCrosshair);
  const [zoom, setZoom] = useState(4);
  const [background, setBackground] = useState<typeof backgrounds[number]>("Dust II");
  const [saved, setSaved] = useState<SavedCrosshair[]>([]);
  const [name, setName] = useState("");
  const [pasted, setPasted] = useState("");
  const [note, setNote] = useState("");
  const [copyNote, setCopyNote] = useState("");
  const [importError, setImportError] = useState(false);
  const fullscreen = useRef<HTMLDialogElement>(null);
  const commands = consoleCommands(settings);

  useEffect(() => {
    if (accountId === null) return;
    try { setSaved(readSavedCrosshairs(window.localStorage.getItem(crosshairStorageKey(accountId)))); } catch {}
  }, [accountId]);

  function patch<K extends keyof Crosshair>(key: K, value: Crosshair[K]) {
    setSettings((previous) => ({ ...previous, [key]: value }));
    setCopyNote("");
  }
  function apply(next: Crosshair) {
    setSettings(next);
    setCopyNote("");
  }
  function persist(next: SavedCrosshair[]) {
    if (accountId === null) return;
    try {
      window.localStorage.setItem(crosshairStorageKey(accountId), JSON.stringify(next));
      setSaved(next);
      setNote(t.saved);
    } catch { setNote(t.blocked); }
  }
  function randomize() {
    const pick = (max: number) => Math.floor(Math.random() * max);
    apply({ ...defaultCrosshair, style: crosshairStyles[pick(crosshairStyles.length)], color: swatches[pick(swatches.length)],
      length: 4 + pick(12), gap: 2 + pick(9), thickness: 1 + pick(4), dot: pick(2) === 1 });
  }

  const zoomControl = <div aria-label={t.zoom} role="group" className="flex flex-wrap gap-1.5">
    {[1, 2, 4, 8].map((number) => <button type="button" key={number} aria-pressed={zoom === number} onClick={() => setZoom(number)}
      className={`${control} min-h-9 px-2.5 text-xs`}>{number}×</button>)}
  </div>;
  const backgroundControl = <div aria-label={t.background} role="group" className="grid w-full grid-cols-5 gap-1.5">
    {backgrounds.map((value) => <button type="button" key={value} aria-pressed={background === value} onClick={() => setBackground(value)}
      className="group min-w-0 rounded-lg p-0.5 text-[11px] text-muted transition-colors hover:text-ink aria-pressed:text-primary">
      <span aria-hidden className={`${studio[value]??""} relative mb-1 block aspect-[1.9] overflow-hidden rounded-lg border-2 transition-colors ${background===value?"border-primary":"border-transparent group-hover:border-white/40"}`}>
        <TrainingScene name={value}/>
      </span>
      <span className="block truncate">{value==="range"||value==="dark"||value==="grid"||value==="light"?t[value]:value}</span>
    </button>)}
  </div>;

  return (
    <div className={`${studio.studio} mx-auto max-w-[1500px] space-y-5 sm:space-y-6`}>
      <header className={`${studio.header} p-5 sm:p-7`}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex min-w-0 items-start gap-4">
            <span className={`${studio.mark} grid size-11 shrink-0 place-items-center rounded-xl sm:size-14`}><Target aria-hidden="true" className="size-6" /></span>
            <div className="min-w-0">
              <h1 className="text-2xl font-bold tracking-tight sm:text-4xl">{t.title}</h1>
              <p className={`${studio.muted} mt-2 max-w-xl text-sm leading-6`}>{t.lead}</p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={control} onClick={randomize}><Shuffle aria-hidden="true" size={16} />{t.random}</button>
            <button type="button" className={control} onClick={() => apply(defaultCrosshair)}><RotateCcw aria-hidden="true" size={16} />{t.reset}</button>
          </div>
        </div>
      </header>

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-4">
        <section className={`${studio.panel} min-w-0 overflow-hidden`}>
          <div className={`${studio.separator} flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3`}>
            <h2 className="font-semibold">{t.preview}</h2>
            <button type="button" className={control} onClick={() => fullscreen.current?.showModal()} aria-label={t.full}>
              <Maximize size={15} aria-hidden="true" />{t.full}
            </button>
          </div>
          <Viewport value={settings} zoom={zoom} background={background} label={t.preview} />
          <div className={`${studio.separator} flex flex-wrap items-center justify-between gap-3 border-t p-3 sm:px-4`}>
            {backgroundControl}{zoomControl}
          </div>
        </section>

        <section className={`${studio.panel} min-w-0 space-y-3 p-4 sm:p-5`}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-semibold">{t.command}</h2>
            <button type="button" className={`${control} ${studio.primary}`} onClick={async () => {
              try { await navigator.clipboard.writeText(commands); setCopyNote(t.copied); } catch { setCopyNote(t.copyFailed); }
            }}>{copyNote === t.copied ? <Check size={16} aria-hidden="true" /> : <Clipboard size={16} aria-hidden="true" />}{t.copy}</button>
          </div>
          <textarea readOnly aria-label={t.command} value={commands} rows={3} className={`${input} resize-y font-mono text-xs`} onFocus={(event) => event.target.select()} />
          {copyNote && <p role="status" className={`${studio.muted} text-sm`}>{copyNote}</p>}
          <form className="flex flex-col gap-2 sm:flex-row" onSubmit={(event) => {
            event.preventDefault();
            const next = parseCrosshairCommands(pasted, settings);
            setImportError(!next);
            if (next) { apply(next); setPasted(""); }
          }}>
            <input aria-label={t.paste} placeholder={t.paste} value={pasted} maxLength={2048} onChange={(event) => { setPasted(event.target.value); setImportError(false); }} className={input} />
            <button disabled={!pasted.trim()} className={control}>{t.apply}</button>
          </form>
          {importError && <p role="alert" className={`${studio.error} text-sm`}>{t.invalid}</p>}
        </section>

        <section className={`${studio.panel} min-w-0 space-y-3 p-4 sm:p-5`}>
          <h2 className="font-semibold">{t.presets}</h2>
          {accountId === null ? <p className={`${studio.muted} text-sm`}>{t.signIn}</p> : (
            <form className="flex flex-col gap-2 sm:flex-row" onSubmit={(event) => {
              event.preventDefault();
              const typed = name.trim();
              if (!typed) return;
              const previous = saved.filter((preset) => preset.name !== typed);
              if (previous.length >= 12) { setNote(t.limit); return; }
              persist([{ name: typed, settings }, ...previous]);
            }}>
              <input aria-label={t.name} placeholder={t.name} value={name} maxLength={32} onChange={(event) => setName(event.target.value)} className={input} />
              <button disabled={!name.trim()} className={control}><Save aria-hidden="true" size={16} />{t.save}</button>
            </form>
          )}
          {note && <p role="status" className={`${studio.muted} text-sm`}>{note}</p>}
          {saved.length > 0 && <ul className="space-y-1">{saved.map((preset) => <li key={preset.name} className={`${studio.separator} flex min-w-0 items-center justify-between gap-2 border-t py-1`}>
            <button type="button" className={`${control} min-w-0 grow justify-start border-0 bg-transparent text-left`} onClick={() => { apply(preset.settings); setName(preset.name); }}>
              <span aria-hidden="true" className="size-3 shrink-0 rounded-full" style={{ backgroundColor: preset.settings.color }} />
              <span className="[overflow-wrap:anywhere]">{preset.name}</span>
            </button>
            <button type="button" aria-label={`${t.remove} ${preset.name}`} className={`${control} size-10 shrink-0 p-0`} onClick={() => persist(saved.filter((item) => item.name !== preset.name))}><Trash2 aria-hidden="true" size={16} /></button>
          </li>)}</ul>}
        </section>
        </div>

        <section aria-label={t.settings} className="min-w-0 space-y-4">
          <fieldset className={`${studio.panel} min-w-0 p-4 sm:p-5`}>
            <legend className="px-2 text-sm font-semibold">{t.style}</legend>
            <div className="grid grid-cols-2 gap-2 min-[390px]:grid-cols-3 sm:grid-cols-5 lg:grid-cols-3 min-[1520px]:grid-cols-5">
              {crosshairStyles.map((style) => (
                <button type="button" key={style} aria-pressed={settings.style === style} onClick={() => patch("style", style)}
                  className={`${control} ${studio.tile} min-h-20 min-w-0 flex-col gap-1.5 px-1 py-2 text-center text-xs leading-tight [overflow-wrap:anywhere]`}>
                  <StyleIcon style={style} />{t.styles[style]}
                </button>
              ))}
            </div>
          </fieldset>
          <fieldset className={`${studio.panel} min-w-0 space-y-3 p-4 sm:p-5`}>
            <legend className="px-2 text-sm font-semibold">{t.color}</legend>
            <ColorControl label={t.color} colors={swatches} value={settings.color} change={(value) => patch("color", value)} />
          </fieldset>
          <fieldset className={`${studio.panel} min-w-0 space-y-3 p-4 sm:p-5`}>
            <legend className="px-2 text-sm font-semibold">{t.outline}</legend>
            <div className="grid grid-cols-3 gap-2">
              {([0, 2, 1] as const).map((value) => <button type="button" key={value} aria-pressed={settings.outline === value} onClick={() => patch("outline", value)} className={control}>
                {value === 0 ? t.none : value === 2 ? t.half : t.solid}
              </button>)}
            </div>
            <ColorControl label={t.outlineColor} colors={outlineSwatches} value={settings.outlineColor} change={(value) => patch("outlineColor", value)} />
          </fieldset>
          <fieldset className={`${studio.panel} min-w-0 p-4 sm:p-5`}>
            <legend className="px-2 text-sm font-semibold">{t.size}</legend>
            {(Object.keys(ranges) as RangeKey[]).map((key, index) => {
              const [min, max] = ranges[key];
              const progress = (settings[key] - min) / (max - min) * 100;
              return <label className={`${index ? `mt-2 border-t pt-3 ${studio.separator}` : ""} block space-y-1 text-sm`} key={key}>
                <span className="flex justify-between gap-2"><span>{t[key]}</span><span className={`${studio.muted} font-mono text-xs tabular-nums`}>{settings[key]}{key === "alpha" ? "" : " px"}</span></span>
                <input type="range" className={`${studio.slider} h-7`} min={min} max={max} value={settings[key]}
                  style={{ "--studio-progress": `${progress}%` } as CSSProperties} onChange={(event) => patch(key, Number(event.target.value))} />
              </label>;
            })}
          </fieldset>
          <fieldset className={`${studio.panel} min-w-0 p-4 sm:px-5`}>
            <legend className="px-2 text-sm font-semibold">{t.toggles}</legend>
            {(["dot", "tShape", "recoil"] as const).map((key, index) => <label key={key} className={`${studio.toggle} ${index ? `border-t ${studio.separator}` : ""} flex min-h-11 min-w-0 cursor-pointer items-center justify-between gap-2 text-sm`}>
              <span className="[overflow-wrap:anywhere]">{t[key]}</span>
              <input type="checkbox" className="shrink-0" checked={settings[key]} onChange={(event) => patch(key, event.target.checked)} />
            </label>)}
          </fieldset>
        </section>
      </div>
      <dialog ref={fullscreen} aria-label={t.full} className={studio.fullscreen}>
        <header className={`${studio.separator} flex flex-wrap items-center justify-between gap-3 border-b p-4 sm:px-6`}>
          <h2 className="font-semibold">{t.preview}</h2>
          <button type="button" className={control} onClick={() => fullscreen.current?.close()}><X size={16} aria-hidden="true" />{t.close}</button>
        </header>
        <Viewport value={settings} zoom={zoom} background={background} label={t.preview} immersive />
        <div className={`${studio.separator} flex flex-wrap items-center justify-between gap-3 border-t p-4 sm:px-6`}>{backgroundControl}{zoomControl}</div>
      </dialog>
    </div>
  );
}

function Viewport({ value, zoom, background, label, immersive }: {
  value: Crosshair; zoom: number; background: typeof backgrounds[number]; label: string; immersive?: boolean;
}) {
  const clipId = useId();
  return <div className={`${studio.viewport} ${studio[background]??""} relative min-h-[240px] overflow-hidden ${immersive ? "grow" : "sm:min-h-[310px]"}`}>
    <TrainingScene key={background} name={background}/>
    <span aria-hidden="true" className={`${studio.rangeMark} pointer-events-none absolute inset-4 rounded-xl border`} />
    <svg viewBox="-240 -155 480 310" role="img" aria-label={label} className={`${studio.stage} inset-0 h-full w-full`}>
      <defs><clipPath id={clipId}><polygon points="-120,-120 120,-120 -120,120" /></clipPath></defs>
      <g transform={`scale(${zoom})`} opacity={value.alpha / 255}>
        {value.outline !== 0 && <g clipPath={value.outline === 2 ? `url(#${clipId})` : undefined}><ReticleShape value={value} outline /></g>}
        <ReticleShape value={value} />
      </g>
    </svg>
  </div>;
}

function StyleIcon({ style }: { style: Crosshair["style"] }) {
  const value = { ...defaultCrosshair, style, gap: 4, length: 6, thickness: 1.5, color: "currentColor" };
  const dynamic = style === 0 || style === 1 || style === 7;
  return <svg aria-hidden="true" viewBox="-19 -19 38 38" className={studio.tileIcon}>
    {dynamic && <circle r={15} fill="none" stroke="currentColor" strokeWidth={0.65} strokeDasharray="2 4" opacity={0.75} />}
    <ReticleShape value={value} />
  </svg>;
}

function ColorControl({ label, colors, value, change }: {
  label: string; colors: readonly string[]; value: string; change: (color: string) => void;
}) {
  return <div role="group" aria-label={label} className="flex flex-wrap items-center gap-2.5">
    {colors.map((color) => <button type="button" key={color} aria-label={`${label} ${color}`} aria-pressed={value === color} onClick={() => change(color)}
      className={`${studio.swatch} rounded-full`} style={{ backgroundColor: color }} />)}
    <label className={`${studio.control} inline-flex items-center gap-1.5 rounded-full px-2 py-1`}>
      <input type="color" aria-label={label} value={value} onChange={(event) => change(event.target.value)} className="size-6 cursor-pointer border-0 bg-transparent p-0" />
      <span className="font-mono text-xs uppercase">{value}</span>
    </label>
  </div>;
}

function ReticleShape({ value, outline = false }: { value: Crosshair; outline?: boolean }) {
  const half = value.thickness / 2;
  const reach = value.gap + half;
  const ring = reach + value.length / 2;
  const circle = value.style === 1 || value.style === 3;
  const corners = value.style === 7 || value.style === 9;
  const stroke = outline ? value.outlineColor : value.color;
  const width = value.thickness + (outline ? 2 : 0);
  const bars = [
    { x: -reach - value.length, y: -half, width: value.length, height: value.thickness },
    { x: reach, y: -half, width: value.length, height: value.thickness },
    { x: -half, y: reach, width: value.thickness, height: value.length },
    { x: -half, y: -reach - value.length, width: value.thickness, height: value.length },
  ];
  const cornerStart = Math.max(0, ring - value.length);
  const corner = `M ${cornerStart} ${ring} H ${ring} V ${cornerStart}`;
  return <g fill={value.color}>
    {circle ? <circle r={ring} fill="none" stroke={stroke} strokeWidth={width} />
      : value.style === 8 ? <rect x={-ring} y={-ring} width={2 * ring} height={2 * ring} fill="none" stroke={stroke} strokeWidth={width} />
      : corners ? <g fill="none" stroke={stroke} strokeWidth={width}>
        {[0, 90, 180, 270].map((angle) => <path key={angle} transform={`rotate(${angle})`} d={corner} />)}
      </g> : value.style !== 6 && <g stroke={outline ? value.outlineColor : "none"} strokeWidth={2} paintOrder="stroke">
        {(value.tShape ? bars.slice(0, 3) : bars).map((bar) => <rect key={`${bar.x}:${bar.y}`} {...bar} />)}
      </g>}
    {(value.dot || value.style === 6) && <rect x={-half} y={-half} width={value.thickness} height={value.thickness}
      stroke={outline ? value.outlineColor : "none"} strokeWidth={2} paintOrder="stroke" />}
  </g>;
}
