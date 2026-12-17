"use client";

import { useEffect, useId, useRef, useState } from "react";
import type { ClipOptions } from "@/lib/api";
import { useT, type Key } from "@/lib/i18n";
import {
  applyPreset, makePreset, MAX_PRESET_NAME, MAX_PRESETS, readPresets, samePresetName, writePresets, type MontagePreset,
} from "@/lib/montagePresets";

const control = "min-h-10 rounded-lg border border-line bg-surface px-2.5 text-sm";
const button = `${control} enabled:hover:border-primary disabled:opacity-50`;

export function MontagePresets({ storageKey, options, disableSave, onApply }: {
  storageKey: string;
  disableSave?: boolean;
  options: ClipOptions;
  onApply: (options: ClipOptions) => void;
}) {
  const t = useT();
  const id = useId();
  const select = useRef<HTMLSelectElement>(null);
  const [presets, setPresets] = useState<MontagePreset[]>([]);
  const [selected, setSelected] = useState("");
  const [name, setName] = useState("");
  const [status, setStatus] = useState<Key | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    function load() {
      try {
        const entries = readPresets(window.localStorage.getItem(storageKey));
        setPresets(entries);
        setSelected((current) => entries.some((entry) => entry.name === current) ? current : "");
        setReady(true);
      } catch {
        setReady(false);
        setStatus("preset.unavailable");
      }
    }
    function onStorage(event: StorageEvent) {
      if (event.key === storageKey || event.key === null) load();
    }
    load();
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [storageKey]);

  const chosen = presets.find((preset) => preset.name === selected);

  function save() {
    if (disableSave) return;
    const preset = makePreset(name, options);
    if (!preset) {
      setStatus("preset.invalid");
      return;
    }
    try {
      const storage = window.localStorage;
      const current = readPresets(storage.getItem(storageKey));
      if (current.some((entry) => samePresetName(entry.name, preset.name))) {
        setStatus("preset.duplicate");
        return;
      }
      if (current.length >= MAX_PRESETS) {
        setStatus("preset.limit");
        return;
      }
      const next = [...current, preset];
      storage.setItem(storageKey, writePresets(next));
      setPresets(next);
      setSelected(preset.name);
      setName("");
      setStatus("preset.saved");
    } catch {
      setStatus("preset.unavailable");
    }
  }

  function remove() {
    if (!chosen || !window.confirm(t("preset.confirmDelete", { name: chosen.name }))) return;
    try {
      const storage = window.localStorage;
      const current = readPresets(storage.getItem(storageKey));
      const remaining = current.filter((entry) => entry.name !== chosen.name);
      storage.setItem(storageKey, writePresets(remaining));
      setPresets(remaining);
      setSelected("");
      setStatus("preset.deleted");
      select.current?.focus();
    } catch {
      setStatus("preset.unavailable");
    }
  }

  return (
    <details className="space-y-3 rounded-xl border border-line px-3 py-2">
      <summary className="min-h-8 cursor-pointer pt-1 text-sm font-semibold">{t("preset.title")}</summary>
      <p className="text-xs text-muted">{t("preset.hint")}</p>
      <div className="flex flex-wrap items-end gap-2">
        <label className="flex min-w-32 flex-1 flex-col gap-1 text-xs text-muted" htmlFor={`${id}-saved`}>
          {t("preset.select")}
          <select ref={select} id={`${id}-saved`} value={selected} onChange={(event) => setSelected(event.target.value)}
            disabled={!ready} className={`${control} w-full text-ink`}>
            <option value="">{t("preset.choose")}</option>
            {presets.map((preset) => <option key={preset.name} value={preset.name}>{preset.name}</option>)}
          </select>
        </label>
        <button type="button" className={button} disabled={!chosen} onClick={() => {
          if (!chosen) return;
          onApply(applyPreset(options, chosen));
          setStatus("preset.applied");
        }}>{t("preset.apply")}</button>
        <button type="button" className={button} disabled={!chosen} onClick={remove}>{t("preset.delete")}</button>
      </div>
      <div className="flex items-end gap-2">
        <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs text-muted" htmlFor={`${id}-name`}>
          {t("preset.name")}
          <input id={`${id}-name`} value={name} maxLength={MAX_PRESET_NAME} disabled={!ready}
            onChange={(event) => { setName(event.target.value); setStatus(null); }}
            onKeyDown={(event) => {
              if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
              event.preventDefault();
              save();
            }} className={`${control} w-full text-ink`} />
        </label>
        <button type="button" className={button} disabled={disableSave || !ready || !name.trim()} onClick={save}>{t("preset.save")}</button>
      </div>
      <p role="status" className="text-xs text-muted">{status && t(status)}</p>
    </details>
  );
}
