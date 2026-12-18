import { invoke, isTauri } from "@tauri-apps/api/core";
import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { dictionary, languages, selectLocale, type Locale } from "./locale";
import { canRetryFailed, createQueueActions, queueProgressFields, scansFolder, type Command, type Confirmation, type Snapshot } from "./queue";
import "../../../packages/design-system/tokens.css";
import "./styles.css";

const localeKey = "demolens.desktop.locale";

function initialLocale(): Locale {
  let saved = null;
  try {
    saved = localStorage.getItem(localeKey);
  } catch {
    // Language still follows the system if storage is unavailable.
  }
  return selectLocale(saved, navigator.languages);
}

function App() {
  const native = isTauri();
  const [locale, setLocale] = useState(initialLocale);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [busy, setBusy] = useState<Command | null>(null);
  const [scanning, setScanning] = useState(false);
  const [failure, setFailure] = useState(false);
  const [feedback, setFeedback] = useState<{ command: Command; added: number | null } | null>(null);
  const [actions] = useState(() => createQueueActions((command, args) => invoke<Snapshot>(command, args)));
  const presentedGrant = useRef<string | null>(null);
  const declaration = useRef<HTMLDialogElement>(null);
  const revokeButton = useRef<HTMLButtonElement>(null);
  const folderHeading = useRef<HTMLHeadingElement>(null);
  const copy = dictionary(locale);
  const format = new Intl.NumberFormat(locale);

  function run(command: Command, confirmation?: Confirmation) {
    const displayedGrant = snapshot?.grant ?? null;
    if (!native || (command === "retry_failed" && !canRetryFailed(snapshot))) return;
    void actions.run(command, {
      start: () => {
        setBusy(command);
        setFailure(false);
        setFeedback(null);
        if (scansFolder(command)) setScanning(true);
      },
      success: (result) => {
        setSnapshot(result);
        if (!result.cancelled) setFeedback({ command, added: result.added });
      },
      error: (refreshed) => {
        if (refreshed !== undefined) setSnapshot(refreshed);
        setFailure(true);
      },
      finish: () => setBusy(null),
      endScan: () => setScanning(false),
    }, confirmation ?? { presented: displayedGrant, current: displayedGrant });
  }

  useEffect(() => {
    run("status");
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale;
    try {
      localStorage.setItem(localeKey, locale);
    } catch {
      // The current window keeps the selected language.
    }
  }, [locale]);

  const folderStatus = snapshot?.granted
    ? snapshot.paused ? copy.paused : copy.ready
    : copy.ungranted;
  const interruptible = busy === null || scansFolder(busy);
  const message = !native ? copy.offlineError
    : failure ? copy.operationError
    : busy === "scan" ? copy.scanning
    : busy === "retry_failed" ? copy.retrying
    : busy === "status" && !snapshot ? copy.checking
    : busy ? copy.applying
    : feedback?.command === "scan" && feedback.added !== null
      ? `${copy.added} · ${format.format(feedback.added)}`
      : feedback?.command === "retry_failed" && feedback.added !== null
        ? feedback.added === 0 ? copy.noneRetried : `${copy.requeued} · ${format.format(feedback.added)}`
      : feedback?.command === "choose_folder" ? copy.granted
      : feedback?.command === "revoke" ? copy.revoked
      : "";

  function removeAccess() {
    const presented = presentedGrant.current;
    presentedGrant.current = null;
    declaration.current?.close("revoke");
    run("revoke", { presented, current: snapshot?.grant ?? null });
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand"><span className="logo" aria-hidden="true">D</span> DemoLens</div>
        <div className="toolbar">
          <select aria-label={copy.language} value={locale} onChange={(event) => setLocale(event.target.value as Locale)}>
            {Object.entries(languages).map(([id, label]) => (
              <option key={id} value={id} lang={id}>{label}</option>
            ))}
          </select>
          <button type="button" className="secondary" disabled={!native || busy !== null} onClick={() => run("status")}>{copy.refresh}</button>
        </div>
      </header>

      <main>
        <section className="intro" aria-labelledby="title">
          <span className="scope"><span className="dot" />{copy.local}</span>
          <h1 id="title">{copy.title}</h1>
          <p>{copy.intro}</p>
        </section>

        <section className="panel folder" aria-labelledby="folder-title">
          <div className="folder-info">
            <h2 id="folder-title" ref={folderHeading} tabIndex={-1}>{copy.folder}</h2>
            {snapshot && <span className="badge" data-state={snapshot.granted ? snapshot.paused ? "paused" : "ready" : "none"}>{folderStatus}</span>}
          </div>
          <p>{copy.grantHelp}</p>
          <div className="actions">
            {snapshot?.granted ? (
              <>
                <button className="primary" type="button" disabled={busy !== null || scanning || snapshot.paused} onClick={() => run("scan")}>{busy === "scan" ? copy.scanning : copy.scan}</button>
                {snapshot.failed > 0 && <button className="secondary" type="button" disabled={busy !== null || scanning || !canRetryFailed(snapshot)} onClick={() => run("retry_failed")}>{copy.retryFailed}</button>}
                <button className="secondary" type="button" disabled={!interruptible} onClick={() => run(snapshot.paused ? "resume" : "pause")}>{snapshot.paused ? copy.resume : copy.pause}</button>
                <button ref={revokeButton} className="danger" type="button" disabled={!interruptible || !snapshot.grant} onClick={() => {
                  const modal = declaration.current;
                  if (modal && snapshot.grant) {
                    presentedGrant.current = snapshot.grant;
                    modal.returnValue = "";
                    modal.showModal();
                  }
                }}>{copy.revoke}</button>
              </>
            ) : (
              <button className="primary" type="button" disabled={!snapshot || busy !== null} onClick={() => run("choose_folder")}>{copy.choose}</button>
            )}
          </div>
        </section>

        <p className={failure || !native ? "feedback error" : "feedback"} role="status" aria-live="polite" aria-atomic="true">{message}</p>

        <div className="details">
          <section className="panel" aria-labelledby="queue-title">
            <h2 id="queue-title">{copy.queue}</h2>
            <dl className="stats">
              {queueProgressFields.map((field) => (
                <div key={field}><dt>{copy[`queue_${field}`]}</dt><dd>{snapshot ? format.format(snapshot.progress[field]) : "—"}</dd></div>
              ))}
              <div><dt>{copy.failed}</dt><dd className={snapshot?.failed ? "failed-count" : ""}>{snapshot ? format.format(snapshot.failed) : "—"}</dd></div>
            </dl>
          </section>
          <section className="panel" aria-labelledby="summary-title">
            <h2 id="summary-title">{copy.latest}</h2>
            {snapshot?.latest ? (
              <dl className="stats">
                <div><dt>{copy.rounds}</dt><dd>{format.format(snapshot.latest.rounds)}</dd></div>
                <div><dt>{copy.highlights}</dt><dd>{format.format(snapshot.latest.highlights)}</dd></div>
              </dl>
            ) : <p>{copy.empty}</p>}
          </section>
        </div>
      </main>

      <dialog ref={declaration} aria-labelledby="revoke-title" aria-describedby="revoke-help" onClose={() => {
        presentedGrant.current = null;
        if (declaration.current?.returnValue === "revoke") folderHeading.current?.focus();
        else revokeButton.current?.focus();
      }}>
        <h2 id="revoke-title">{copy.revokeTitle}</h2>
        <p id="revoke-help">{copy.revokeHelp}</p>
        <div className="dialog-actions">
          <button type="button" className="secondary" autoFocus onClick={() => declaration.current?.close("cancel")}>{copy.cancel}</button>
          <button type="button" className="danger filled" onClick={removeAccess}>{copy.revoke}</button>
        </div>
      </dialog>
    </div>
  );
}

const root = document.getElementById("root");
if (root) createRoot(root).render(<App />);
