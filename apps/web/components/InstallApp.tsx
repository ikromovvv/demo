"use client";

import { Download } from "lucide-react";
import { useEffect, useState } from "react";
import { useT } from "@/lib/i18n";

interface InstallPrompt extends Event { prompt(): Promise<void>; userChoice: Promise<{ outcome: "accepted" | "dismissed" }> }

/** "Install the app": uses the browser's install prompt where there is one; on iPhone/iPad (no prompt) it explains Add to Home Screen. */
export function InstallApp() {
  const t = useT();
  const [ev, setEv] = useState<InstallPrompt | null>(null);
  const [installed, setInstalled] = useState(false);
  const [ios, setIos] = useState(false);
  useEffect(() => {
    const standalone = window.matchMedia("(display-mode: standalone)").matches || (navigator as unknown as { standalone?: boolean }).standalone === true;
    setInstalled(standalone);
    setIos(/iphone|ipad|ipod/i.test(navigator.userAgent) && !standalone);
    const onPrompt = (e: Event) => { e.preventDefault(); setEv(e as InstallPrompt); };
    const onDone = () => { setInstalled(true); setEv(null); };
    window.addEventListener("beforeinstallprompt", onPrompt);
    window.addEventListener("appinstalled", onDone);
    return () => { window.removeEventListener("beforeinstallprompt", onPrompt); window.removeEventListener("appinstalled", onDone); };
  }, []);
  if (installed) return <p className="text-sm text-muted">{t("pwa.installed")}</p>;
  if (ev) return (
    <button onClick={() => { ev.prompt().then(() => ev.userChoice).then((c) => { if (c.outcome === "accepted") setEv(null); }).catch(() => {}); }}
      className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-white">
      <Download size={16} aria-hidden="true" /> {t("pwa.install")}
    </button>
  );
  if (ios) return <p className="text-sm text-muted">{t("pwa.ios")}</p>;
  return <p className="text-sm text-muted">{t("pwa.other")}</p>;
}
