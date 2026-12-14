import { call } from "./api";

const json = (method: string, body?: unknown): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });

export const pushConfig = () => call<{ enabled: boolean; public_key: string; devices: number }>("/auth/push/config");
const sendSubscription = (s: PushSubscriptionJSON) => call<{ devices: number }>("/auth/push/subscribe", json("POST", s));
const dropSubscription = (endpoint: string) => call<{ devices: number }>("/auth/push/unsubscribe", json("POST", { endpoint }));

export const pushSupported = () => typeof window !== "undefined" && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

function keyBytes(b64: string): Uint8Array<ArrayBuffer> {
  const raw = atob((b64 + "=".repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

async function registration() {
  return navigator.serviceWorker.register("/sw.js").then(() => navigator.serviceWorker.ready);
}

/** Whether this browser currently holds a push subscription. */
export async function isPushOn(): Promise<boolean> {
  if (!pushSupported()) return false;
  const reg = await navigator.serviceWorker.getRegistration("/sw.js");
  return !!(reg && (await reg.pushManager.getSubscription()));
}

/** Ask permission, subscribe this browser and tell the server. Throws an Error with code "denied" if the user said no. */
export async function enablePush(publicKey: string): Promise<void> {
  if (!pushSupported()) throw Object.assign(new Error("unsupported"), { code: "unsupported" });
  if ((await Notification.requestPermission()) !== "granted") throw Object.assign(new Error("denied"), { code: "denied" });
  const reg = await registration();
  const sub = (await reg.pushManager.getSubscription()) ?? (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(publicKey) }));
  await sendSubscription(sub.toJSON());
}

export async function disablePush(): Promise<void> {
  const reg = await navigator.serviceWorker.getRegistration("/sw.js");
  const sub = reg && (await reg.pushManager.getSubscription());
  if (!sub) return;
  await dropSubscription(sub.endpoint).catch(() => {});
  await sub.unsubscribe();
}
