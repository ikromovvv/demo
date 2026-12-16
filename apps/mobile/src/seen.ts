/* Which videos were already watched on this phone (for the NEW badge). Shared by every screen. */
import { useEffect, useSyncExternalStore } from "react";
import { load, save } from "./store";

let seen: ReadonlySet<number> = new Set();
let loaded = false;
const listeners = new Set<() => void>();
const set = (next: ReadonlySet<number>) => { seen = next; listeners.forEach((f) => f()); };
const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };

export function markSeen(id: number) {
  if (seen.has(id)) return;
  set(new Set([...seen, id]));
  void save("seenClips", [...seen].slice(-200).join(",")); // the keychain holds small values only
}

export function useSeen(): ReadonlySet<number> {
  useEffect(() => {
    if (loaded) return;
    loaded = true;
    void load("seenClips").then((v) => { if (v) set(new Set([...seen, ...v.split(",").map(Number)])); });
  }, []);
  return useSyncExternalStore(subscribe, () => seen);
}
