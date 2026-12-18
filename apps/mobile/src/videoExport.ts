type ExportMode = "save" | "share";
type ExportStatus =
  | { phase: "downloading"; percent: number | null }
  | { phase: "preparing" | "cancelling" | "saving" | "sharing" | "saved" | "noGallery" | "saveFailed" | "shareFailed" | "shareUnavailable" | "idle" };

type ExportFile = { uri: string; remove: () => void };

export function createVideoExport(deps: {
  current: () => boolean;
  update: (status: ExportStatus) => void;
  refresh: (signal: AbortSignal) => Promise<string>;
  makeFile: () => ExportFile;
  download: (
    url: string, file: ExportFile, signal: AbortSignal,
    onProgress: (bytesWritten: number, totalBytes: number) => void,
  ) => Promise<void>;
  allowSave: () => Promise<boolean>;
  allowShare: () => Promise<boolean>;
  save: (file: ExportFile) => Promise<void>;
  share: (file: ExportFile) => Promise<void>;
  cleanupShared: (file: ExportFile) => void;
}) {
  let active: AbortController | undefined;
  let delivering = false;
  const remove = (file: ExportFile) => { try { file.remove(); } catch {} };

  async function start(mode: ExportMode) {
    if (active || !deps.current()) return;
    const request = new AbortController();
    active = request;
    const { signal } = request;
    const current = () => active === request && deps.current() && !signal.aborted;
    const show = (status: ExportStatus) => { if (current()) deps.update(status); };
    let file: ExportFile | undefined;
    let shared = false;
    try {
      show({ phase: "preparing" });
      const allowed = await (mode === "save" ? deps.allowSave() : deps.allowShare());
      if (!current()) return;
      if (!allowed) { show({ phase: mode === "save" ? "noGallery" : "shareUnavailable" }); return; }
      for (let attempt = 0; attempt < 2; attempt++) {
        const uri = await deps.refresh(signal);
        if (!current()) return;
        if (!uri) throw new Error("Video is no longer available");
        file = deps.makeFile();
        let percent: number | null = null;
        show({ phase: "downloading", percent });
        try {
          await deps.download(uri, file, signal, (written, total) => {
            const next = total > 0 && Number.isFinite(total) && Number.isFinite(written)
              ? Math.min(100, Math.max(0, Math.floor(written * 100 / total))) : null;
            if (!delivering && percent !== next) {
              percent = next;
              show({ phase: "downloading", percent });
            }
          });
          break;
        } catch (error) {
          // Expo reports the status in the download error on both native platforms.
          if (attempt || !current() || !(error instanceof Error)
              || !/response has status:? (401|403|404)\b/i.test(error.message)) throw error;
          remove(file);
          file = undefined;
          show({ phase: "preparing" });
        }
      }
      if (!current() || !file) return;
      if (!file.uri.startsWith("file://")) throw new Error("Expected a local video file");
      delivering = true;
      show({ phase: mode === "save" ? "saving" : "sharing" });
      if (mode === "save") {
        await deps.save(file);
        show({ phase: "saved" });
      } else {
        await deps.share(file);
        shared = true;
        show({ phase: "idle" });
      }
    } catch {
      show({ phase: mode === "save" ? "saveFailed" : "shareFailed" });
    } finally {
      if (file) {
        if (shared) deps.cleanupShared(file);
        else remove(file);
      }
      active = undefined;
      delivering = false;
      if (signal.aborted && deps.current()) deps.update({ phase: "idle" });
    }
  }

  return {
    start,
    cancel() {
      if (!active || delivering || active.signal.aborted) return;
      active.abort();
      if (deps.current()) deps.update({ phase: "cancelling" });
    },
    abort: () => active?.abort(),
  };
}

export type { ExportStatus };
