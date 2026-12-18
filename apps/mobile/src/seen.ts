/* Which videos were already watched on this phone (for the NEW badge). Shared by every screen. */
import { useEffect, useSyncExternalStore } from "react";
import { load, save } from "./store";

const HISTORY_LIMIT = 200;
let status: { clips: ReadonlySet<number>; hydrated: boolean } = { clips: new Set(), hydrated: false };
let loading = false;
let canPersist = false;
let write = Promise.resolve();
const listeners = new Set<() => void>();
const set = (next: typeof status) => { status = next; listeners.forEach((f) => f()); };
const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };
const snapshot = () => status;

function persistSeen() {
  if (!canPersist) return;
  const value = [...status.clips].slice(-HISTORY_LIMIT).join(",");
  write = write.then(() => save("seenClips", value)).catch(() => {});
}

function hydrateSeen() {
  if (loading) return;
  loading = true;
  void load("seenClips").then((value) => {
    canPersist = true;
    const recent = status.clips;
    const saved = value ? value.split(",").map(Number).filter((id) => !recent.has(id)) : [];
    set({ clips: new Set([...saved, ...recent]), hydrated: true });
    if (recent.size) persistSeen();
  }, () => {
    // Keep the in-memory watch history without replacing data that storage could not read.
    set({ ...status, hydrated: true });
  });
}

export function markSeen(id: number) {
  if (status.clips.has(id)) return;
  set({ ...status, clips: new Set([...status.clips, id]) });
  if (status.hydrated) persistSeen();
  else hydrateSeen();
}

export function useSeenStatus() {
  useEffect(hydrateSeen, []);
  return useSyncExternalStore(subscribe, snapshot);
}

export function useSeen(): ReadonlySet<number> {
  return useSeenStatus().clips;
}
