"use client";

import { useEffect, useState } from "react";
import { Clock3, Loader2, RefreshCw, ShieldCheck } from "lucide-react";
import { call, getToken } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useRegionalFormats } from "@/lib/RegionalContext";

type Faceit = { level:number|null; elo:number|null; matches:number|null; last_sync:string|null; automatic:boolean; retry_at:string|null };
type Grant = {configured:boolean; verified:boolean};
const field="block w-full rounded-lg bg-bg px-3 py-2.5 font-mono text-sm ring-1 ring-line";

function useStatus<T>(url:string) {
  const [value,setValue]=useState<T>();
  const [failed,setFailed]=useState(false);
  const [attempt,reload]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();
    const token=getToken();
    const current=()=>!controller.signal.aborted && token===getToken();
    setFailed(false);
    const timer=setTimeout(()=>{
      call<T>(url,{signal:controller.signal,cache:"no-store"}).then(data=>{
        if(current()) setValue(data);
      }).catch(()=>{if(current()) setFailed(true);});
    },0);
    return ()=>{clearTimeout(timer);controller.abort();};
  },[url,attempt]);
  const {t}=useI18n();
  const placeholder=failed ? <button className="mt-3 flex items-center gap-2 text-sm text-cyan" onClick={()=>reload(n=>n+1)}><RefreshCw size={14}/>{t("ml.retry")}</button>
    : <Loader2 size={18} className="mt-3 animate-spin text-muted"/>;
  return {value,setValue,placeholder};
}

export function FaceitHealth(){
  const {value:v,placeholder}=useStatus<Faceit>("/faceit/status");
  const {lang,t}=useI18n();
  const fmt=useRegionalFormats();
  const uz=lang==="uz";
  if(!v) return placeholder;
  return <div className="mt-4 space-y-3 border-t border-line pt-4">
    <dl className="grid grid-cols-3 gap-2">
      {[[t("nav.matches"),v.matches],["ELO",v.elo],[uz?"Daraja":"Level",v.level]].map(([label,n])=>
        <div key={label} className="rounded-xl bg-bg/60 px-3 py-2"><dt className="text-xs text-muted">{label}</dt>
        <dd className="text-xl font-bold tabular-nums">{n ?? "—"}</dd></div>)}
    </dl>
    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
      <span className="flex items-center gap-2 text-muted"><Clock3 size={14}/>{v.last_sync ? (uz?"Oxirgi sinxronlash · ":"Last sync · ")+fmt.date(v.last_sync) : uz?"Tarix yuklanmadi":"History unavailable"}</span>
      <span className={v.automatic?"text-success":"text-warning"}>{v.automatic?(uz?"Avtoimport yoqilgan":"Auto-import enabled"):v.retry_at?(uz?"Qayta tekshirish · ":"Retry · ")+fmt.date(v.retry_at):uz?"Avtoimport uchun server ruxsati kerak":"Server access required for auto-import"}</span>
    </div>
  </div>;
}

export function SteamGrant(){
  const {lang,t}=useI18n();
  const uz=lang==="uz";
  const {value,setValue,placeholder}=useStatus<Grant>("/steam/access");
  const [busy,setBusy]=useState(false);
  const [failed,setFailed]=useState(false);
  const [guide,setGuide]=useState(false);
  async function change(data?:FormData){
    if(busy) return;
    const token=getToken();
    setBusy(true);setFailed(false);
    try {
      const result=await call<Grant>("/steam/access",data?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(Object.fromEntries(data))}:{method:"DELETE"});
      if(token===getToken())setValue(result);
    }catch{setFailed(true);}finally{setBusy(false);}
  }
  if(!value) return placeholder;
  return <div className="mt-4 space-y-3 border-t border-line pt-4 text-sm">
    <div className="flex flex-wrap items-center justify-between gap-2"><strong>Premier · Competitive</strong>
      <button type="button" aria-expanded={guide} onClick={()=>setGuide(!guide)} className="text-cyan">{guide?(uz?"Yashirish":"Hide"):(uz?"Qanday ulash mumkin?":"How to connect")}</button></div>
    {guide && <div className="space-y-3">
      <ol className="list-decimal space-y-2 pl-5 text-muted">
        <li>{uz?"Steam’da CS2 uchun o‘yin tarixi ruxsatini oching.":"Open game history permissions in Steam for CS2."}</li>
        <li>{uz?"O‘yin autentifikatsiya kodini va so‘nggi matchning ulashish kodini oling.":"Get your game authentication code and latest match sharing code."}</li>
        <li>{uz?"Ikkala kodni faqat shu sahifaga kiriting. Steam paroli kerak emas.":"Use both codes here. Never enter your Steam password."}</li>
      </ol>
    </div>}
    {value.verified ? <div className="flex items-center gap-2"><ShieldCheck size={16} className="text-success"/>{t("set.linked")}
        <button className="ml-auto text-muted hover:text-error" disabled={busy} onClick={()=>change()}>{t("set.unlink")}</button></div>
      : !value.configured ? <p className="text-muted">{uz?"Steam tarixi bu serverda hali yoqilmagan.":"Steam history is not enabled on this server yet."}</p>
      : <form className="space-y-3" onSubmit={e=>{e.preventDefault();void change(new FormData(e.currentTarget));}}>
        <label className="block">{uz?"O‘yin autentifikatsiya kodi":"Game authentication code"}<input required name="permission" type="password" autoComplete="off" minLength={8} maxLength={64} className={field}/></label>
        <label className="block">{uz?"Oxirgi match kodi":"Latest sharing code"}<input required name="known" type="password" autoComplete="off" pattern="CSGO(-[A-Za-z0-9]{5}){5}" className={field}/></label>
        <button className="btn-primary rounded-lg px-4 py-2" disabled={busy}>{t("set.link")}</button>
      </form>}
    {failed && <p role="alert" className="text-error">{uz?"Ruxsatni tekshirib bo‘lmadi. Kodlarni tekshirib qayta urining.":"Could not verify access. Check the codes and retry."}</p>}
  </div>;
}
