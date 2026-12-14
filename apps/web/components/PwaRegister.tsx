"use client";

import { useEffect } from "react";

/** Registers the service worker (offline page + push) once the page has loaded. Safe to render everywhere; does nothing without support. */
export function PwaRegister() {
  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;
    const go = () => { navigator.serviceWorker.register("/sw.js").catch(() => {}); };
    if (document.readyState === "complete") go(); else window.addEventListener("load", go, { once: true });
  }, []);
  return null;
}
