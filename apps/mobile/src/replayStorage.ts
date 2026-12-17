export function replayStorageErrorKey(error: unknown) {
  if (!(error instanceof Error) || !("status" in error) || error.status !== 403 || !("code" in error)) return undefined;
  if (error.code === "replay_storage_full") return "replayStorage.full";
  if (error.code === "replay_storage_unknown") return "replayStorage.unknown";
  return undefined;
}

export type ReplayStorageErrorKey = NonNullable<ReturnType<typeof replayStorageErrorKey>>;
