import type { FaceitHistoryDto } from "./api";

export function newestFaceitImport(history: FaceitHistoryDto) {
  if (!history.linked || history.error || history.auto_import_enabled !== true || history.downloads_available === false) return null;
  let newest: FaceitHistoryDto["results"][number] | undefined;
  let finishedAt = 0;
  for (const match of history.results) {
    const time = match.finished_at;
    if (typeof time === "number" && Number.isFinite(time) && time > finishedAt) {
      newest = match;
      finishedAt = time;
    }
  }
  if (!newest || newest.match_id !== null || newest.import_state !== null) return null;
  return { id: newest.faceit_match_id, finishedAt };
}

export async function claimFaceitImport<T>(
  accountId: number,
  finishedAt: number,
  storage: Storage,
  locks: LockManager,
  isCurrent: () => boolean,
  submit: () => Promise<T>,
): Promise<T | undefined> {
  const key = `demolens.faceit-auto:${accountId}`;
  return locks.request(key, { ifAvailable: true }, async (lock) => {
    if (!lock || !isCurrent()) return;
    try {
      if (Number(storage.getItem(key)) >= finishedAt) return;
      // Keep the attempt even if the browser closes or FACEIT refuses the download.
      storage.setItem(key, String(finishedAt));
    } catch {
      return;
    }
    return submit();
  });
}
