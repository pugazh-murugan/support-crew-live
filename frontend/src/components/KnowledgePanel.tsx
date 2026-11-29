import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { getAdminKey, kbStats, scrape, setAdminKey, upload, type UploadResult } from "../api/client";
import { useHealth } from "../store/healthStore";
import { useRunStore } from "../store/runStore";
import type { KbStats } from "../types";

export function KnowledgePanel() {
  const [stats, setStats] = useState<KbStats | null>(null);
  const [busy, setBusy] = useState<"upload" | "scrape" | null>(null);
  const [dragging, setDragging] = useState(false);
  const [results, setResults] = useState<UploadResult[]>([]);
  const [keyDraft, setKeyDraft] = useState(getAdminKey());
  const [keySaved, setKeySaved] = useState(!!getAdminKey());
  const fileRef = useRef<HTMLInputElement>(null);
  const setToast = useRunStore((s) => s.setToast);
  const adminProtected = useHealth((s) => s.health?.admin_protected ?? false);

  const refresh = useCallback(async () => {
    try {
      setStats(await kbStats());
    } catch {
      setStats(null);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const doUpload = async (files: File[]) => {
    if (!files.length || busy) return;
    setBusy("upload");
    setResults([]);
    try {
      const res = await upload(files);
      setResults(res.results);
      await refresh();
    } catch (e) {
      setToast(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setBusy(null);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    void doUpload(Array.from(e.dataTransfer.files));
  };

  const onScrape = async () => {
    setBusy("scrape");
    setResults([]);
    try {
      const r = await scrape();
      setResults([
        { file: `Portal crawl: ${r.pages} page(s)`, ok: true, chunks: r.chunks },
        ...(r.failed ? [{ file: `${r.failed} page(s) could not be indexed`, ok: false }] : []),
      ]);
      await refresh();
    } catch (e) {
      setToast(e instanceof Error ? e.message : "Scrape failed");
    } finally {
      setBusy(null);
    }
  };

  const saveKey = () => {
    setAdminKey(keyDraft.trim());
    setKeySaved(!!keyDraft.trim());
  };

  return (
    <section className="panel" aria-labelledby="kb-h">
      <div className="panel-head">
        <h2 id="kb-h">Knowledge base</h2>
        <span className="count" aria-live="polite">
          {stats ? `${stats.chunks} chunks · ${stats.sources.length} source${stats.sources.length === 1 ? "" : "s"}` : "offline"}
        </span>
      </div>

      {adminProtected && (
        <div className="admin-key">
          <label htmlFor="admin-key" className="q-label">
            Admin key {keySaved && <span className="saved">· saved for this tab</span>}
          </label>
          <div className="row">
            <input
              id="admin-key"
              type="password"
              autoComplete="off"
              placeholder="Required to upload or scrape"
              value={keyDraft}
              onChange={(e) => {
                setKeyDraft(e.target.value);
                setKeySaved(false);
              }}
              onKeyDown={(e) => e.key === "Enter" && saveKey()}
            />
            <button type="button" className="ghost" onClick={saveKey}>
              Save
            </button>
          </div>
        </div>
      )}

      <div
        className={`dropzone${dragging ? " over" : ""}${busy === "upload" ? " busy" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <input
          ref={fileRef}
          id="kb-files"
          type="file"
          multiple
          accept=".pdf,.txt,.md,.docx"
          className="sr-only"
          onChange={(e) => void doUpload(Array.from(e.target.files ?? []))}
        />
        <label htmlFor="kb-files">
          <strong>{busy === "upload" ? "Indexing…" : "Drop files here"}</strong>
          <span>or click to browse · PDF, TXT, MD, DOCX · up to 10 MB</span>
        </label>
      </div>

      <button className="secondary" onClick={onScrape} disabled={busy !== null}>
        {busy === "scrape" ? "Crawling portal…" : "Scrape support portal"}
      </button>

      {results.length > 0 && (
        <ul className="results" aria-live="polite">
          {results.map((r, i) => (
            <li key={i} className={r.ok ? "ok" : "bad"}>
              <span aria-hidden="true">{r.ok ? "✓" : "✕"}</span>
              <span>
                {r.file}
                {r.ok && r.chunks !== undefined ? ` — ${r.chunks} chunks` : ""}
                {!r.ok && r.error ? ` — ${r.error}` : ""}
              </span>
            </li>
          ))}
        </ul>
      )}

      {stats && stats.sources.length > 0 && (
        <ul className="sources">
          {stats.sources.slice(0, 8).map((s) => (
            <li key={s.source} title={s.source}>
              <span className={`dot ${s.source_type}`} />
              {s.source.replace(/^https?:\/\//, "").slice(0, 40)} <em>{s.chunks}</em>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
