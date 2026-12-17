"use client";

import { useEffect, useRef, useState } from "react";
import { useI18n } from "@/lib/i18n";
import { markPath, readLogo, validMark } from "@/lib/logoMark";

export function LogoPreview({ value }: { value: string }) {
  return validMark(value) ? (
    <svg viewBox="0 0 48 48" className="h-full w-full" aria-hidden="true">
      <path d={markPath(value)} fill={`#${value.slice(0, 6)}`} />
    </svg>
  ) : null;
}

export function LogoPicker({ value, available, onChange, onPending }: {
  onPending: (pending: boolean) => void; value?: string; available: boolean; onChange: (value?: string) => void;
}) {
  const { t } = useI18n();
  const generation = useRef(0);
  const [candidate, setCandidate] = useState<Awaited<ReturnType<typeof readLogo>>>(null);
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(false);
  const [color, setColor] = useState(validMark(value) ? value.slice(0, 6) : "64DDFF");
  useEffect(() => () => { generation.current++; }, []);

  async function select(file: File) {
    const attempt = ++generation.current;
    setFailed(false);
    onPending(true);
    setLoading(true);
    setCandidate(null);
    const result = await readLogo(file).catch(() => null);
    if (generation.current !== attempt) return;
    setCandidate(result);
    onPending(!!result);
    setFailed(!result);
    setLoading(false);
  }

  const mark = candidate ? color + ":" + candidate.primary : value;
  const button = "min-h-10 rounded-lg border border-line px-3 text-xs font-semibold hover:border-cyan";
  return <div className="space-y-2 rounded-xl border border-line p-3">
    <div className="flex flex-wrap items-center gap-2">
      <strong className="text-sm">{t("mark.title")}</strong>
      {available && <label className={button + " relative inline-flex cursor-pointer items-center focus-within:ring-2 focus-within:ring-cyan"}>
        {t("mark.choose")}
        <input className="sr-only" type="file" accept="image/png" onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void select(file);
        }} />
      </label>}
      {mark && <div className="h-14 w-14 rounded-lg bg-slate-800 p-1"><LogoPreview value={mark} /></div>}
      {mark && available && <input aria-label={t("mark.color")} type="color" className="h-10 w-12 cursor-pointer"
        value={"#" + color} onChange={(event) => {
          const next = event.target.value.slice(1).toUpperCase();
          setColor(next);
          if (!candidate) onChange(next + mark.slice(6));
        }} />}
      {candidate?.alternate && <button type="button" className={button}
        onClick={() => setCandidate({ primary: candidate.alternate!, alternate: candidate.primary })}>{t("mark.invert")}</button>}
      {candidate && available && <button type="button" className={button + " text-cyan"}
        onClick={() => { onPending(false); onChange(mark); setCandidate(null); }}>{t("mark.apply")}</button>}
      {(mark || loading) && <button type="button" className={button} onClick={() => {
        onPending(false);
        generation.current++;
        setColor((candidate || loading) && validMark(value) ? value.slice(0, 6) : "64DDFF");
        if (!candidate && !loading) onChange(undefined);
        setCandidate(null);
        setLoading(false);
        setFailed(false);
      }}>{t(candidate || loading ? "mark.cancel" : "mark.remove")}</button>}
    </div>
    <p role="status" className="text-xs text-muted">{t(!available ? "mark.agent" : failed ? "mark.invalid" : "mark.hint")}</p>
  </div>;
}
