"use client";

import { useEffect, useMemo, useState } from "react";
import { Package, Search } from "lucide-react";
import { useAccount } from "@/components/AppShell";
import { useI18n } from "@/lib/i18n";
import { catalogURL, loadouts, skinCatalog, type Loadout, type Skin } from "@/lib/skin-catalog";

export default function LoadoutsPage() {
  const { id } = useAccount();
  return <LoadoutEditor key={id ?? "guest"} owner={id} />;
}

function LoadoutEditor({owner}: {owner: number | null}) {
  const { lang } = useI18n();
  const say = (uz: string, ru: string, en: string) => lang === "uz" ? uz : lang === "ru" ? ru : en;
  const storage = owner == null ? null : "demolens:loadouts:" + owner;
  const [catalog, setCatalog] = useState<Skin[]>();
  const [saved, setSaved] = useState<Loadout[]>([]);
  const [items, setItems] = useState<Record<string, Skin>>({});
  const [name, setName] = useState("");
  const [weapon, setWeapon] = useState("");
  const [query, setQuery] = useState("");
  const [error, setError] = useState(false);
  const [retry, setRetry] = useState(0);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    if (!storage) return;
    try { setSaved(loadouts(JSON.parse(localStorage.getItem(storage) ?? "[]"))); } catch { setSaved([]); }
  }, [storage]);
  useEffect(() => {
    const controller = new AbortController();
    setError(false);
    fetch(catalogURL, {signal: controller.signal, credentials: "omit", referrerPolicy: "no-referrer"})
      .then(async (response) => {
        if (!response.ok) throw new Error();
        const rows = skinCatalog(await response.json());
        if (!rows.length) throw new Error();
        if (!controller.signal.aborted) setCatalog(rows);
      }).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [retry]);
  const weapons = useMemo(() => [...new Set((catalog ?? []).map(skin => skin.weapon))].sort(), [catalog]);
  const matching = (catalog ?? []).filter(skin => (!weapon || skin.weapon === weapon)
    && skin.name.toLowerCase().includes(query.trim().toLowerCase()));
  function persist(next: Loadout[]) {
    if (!storage) return;
    try {
      localStorage.setItem(storage, JSON.stringify(next));
      setSaved(next);
      setNotice(say("Saqlandi", "Сохранено", "Saved"));
    } catch { setNotice(say("Brauzerda saqlanmadi", "Не удалось сохранить", "Could not save")); }
  }
  return <div className="mx-auto max-w-7xl space-y-6">
    <header className="flex items-start gap-3">
      <Package className="mt-1 text-primary"/>
      <div><h1 className="text-3xl font-bold">{say("Qurol to‘plamlari", "Наборы оружия", "Loadouts")}</h1>
        <p className="mt-2 text-sm text-muted">{say("CS2 skinlarini toping va shaxsiy ro‘yxat tuzing. To‘plam shu brauzerda saqlanadi.", "Выберите скины CS2 и сохраните набор в этом браузере.", "Browse CS2 finishes and save a personal preset in this browser.")}</p>
      </div>
    </header>
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_325px]">
      <section className="card min-w-0 space-y-4 p-4 sm:p-5">
        <div className="flex flex-wrap gap-3">
          <label className="relative min-w-[12rem] flex-1"><Search aria-hidden size={16} className="pointer-events-none absolute left-3 top-3.5 text-muted"/>
            <input aria-label={say("Skin qidirish", "Найти скин", "Find a finish")} type="search" value={query}
              onChange={event => setQuery(event.target.value)} placeholder={say("Skin qidirish", "Найти скин", "Find a finish")} className="w-full pl-9"/>
          </label>
          <select aria-label={say("Qurol", "Оружие", "Weapon")} value={weapon} onChange={event => setWeapon(event.target.value)}>
            <option value="">{say("Barcha qurollar", "Всё оружие", "All weapons")}</option>
            {weapons.map(option => <option key={option}>{option}</option>)}
          </select>
        </div>
        {error ? <button type="button" onClick={() => setRetry(retry + 1)} className="text-primary">
          {say("Katalog yuklanmadi. Qayta urinish", "Повторить загрузку каталога", "Retry loading the catalog")}
        </button> : !catalog ? <p role="status">{say("Yuklanmoqda…", "Загрузка…", "Loading…")}</p> :
          <p role="status" className="text-xs text-muted">{Math.min(80, matching.length)} / {matching.length}</p>}
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {matching.slice(0, 80).map(skin => <button type="button" key={skin.id} aria-pressed={items[skin.weapon]?.id === skin.id}
            onClick={() => {setItems({...items, [skin.weapon]:skin});setNotice("");}}
            className="min-w-0 rounded-xl border border-line bg-bg p-3 text-left hover:border-primary aria-pressed:border-primary aria-pressed:bg-primary/10">
            <span className="block text-xs text-muted">{skin.weapon}</span>
            <span className="mt-1 block break-words text-sm font-semibold">{skin.name}</span>
            <span className="mt-1 block text-xs text-ink"><span style={{backgroundColor:skin.color}} className="mr-1 inline-block size-2 rounded-full"/>{skin.rarity}</span>
          </button>)}
        </div>
      </section>
      <aside className="card h-fit min-w-0 space-y-4 p-4">
        <h2 className="text-lg font-semibold">{say("Tanlangan jihozlar", "Выбранные предметы", "Selected items")}</h2>
        {Object.values(items).map(skin => <div key={skin.weapon} className="flex items-center justify-between gap-2 border-b border-line pb-2 text-sm">
          <span>{skin.name}</span>
          <button type="button" aria-label={say("Olib tashlash", "Убрать", "Remove") + " " + skin.name}
            className="grid size-10 shrink-0 place-items-center rounded-lg hover:bg-elevated"
            onClick={() => {const next = {...items};delete next[skin.weapon];setItems(next);}}>×</button>
        </div>)}
        <form className="space-y-2" onSubmit={event => {
          event.preventDefault();
          const label = name.trim();
          if (label && Object.keys(items).length && (saved.length < 12 || saved.some(preset => preset.name === label))) {
            persist([{name:label, items}, ...saved.filter(preset => preset.name !== label)]);
          }
        }}>
          <input className="w-full" value={name} maxLength={40} onChange={event => setName(event.target.value)}
            placeholder={say("To‘plam nomi", "Название набора", "Preset name")} aria-label={say("To‘plam nomi", "Название набора", "Preset name")}/>
          <button className="min-h-10 rounded-xl bg-primary px-4 font-semibold text-bg disabled:opacity-50"
            disabled={!storage || !name.trim() || !Object.keys(items).length || (saved.length >= 12 && !saved.some(preset => preset.name === name.trim()))}>
            {say("Saqlash", "Сохранить", "Save")}
          </button>
        </form>
        {notice && <p role="status" className="text-sm">{notice}</p>}
        {saved.map(preset => <div key={preset.name} className="flex justify-between gap-2 border-t border-line pt-2 text-sm">
          <button className="break-all text-left text-primary" onClick={() => {setName(preset.name);setItems(preset.items);}}>{preset.name}</button>
          <button aria-label={say("O‘chirish", "Удалить", "Delete") + " " + preset.name}
            onClick={() => persist(saved.filter(item => item.name !== preset.name))}>×</button>
        </div>)}
      </aside>
    </div>
    <p className="text-xs text-muted">{say("Ma’lumot manbasi", "Источник данных", "Catalog source")} · <a href="https://github.com/ByMykel/CSGO-API" className="underline">CSGO API</a></p>
  </div>;
}
