import { lazy, Suspense, useEffect } from "react";
import { AnswerPanel } from "./components/AnswerPanel";
import { ChatPanel } from "./components/ChatPanel";
import { KnowledgePanel } from "./components/KnowledgePanel";
import { SceneBoundary } from "./components/SceneBoundary";
import { StatusBar } from "./components/StatusBar";
import { TimelinePanel } from "./components/TimelinePanel";
import { useHealth } from "./store/healthStore";
import { useRunStore } from "./store/runStore";

// three.js is ~1 MB: load it after the first paint so the UI appears immediately.
const Scene3D = lazy(() => import("./components/Scene3D").then((m) => ({ default: m.Scene3D })));

export default function App() {
  const toast = useRunStore((s) => s.toast);
  const setToast = useRunStore((s) => s.setToast);
  const refreshHealth = useHealth((s) => s.refresh);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 7000);
    return () => clearTimeout(t);
  }, [toast, setToast]);

  useEffect(() => {
    void refreshHealth();
    const id = setInterval(() => void refreshHealth(), 30_000);
    return () => clearInterval(id);
  }, [refreshHealth]);

  return (
    <div className="app">
      <header>
        <div className="brand">
          <span className="logo" aria-hidden="true">
            ◈
          </span>
          <div>
            <h1>Support Crew Live</h1>
            <p className="tagline">Assistant → Search Assistant → Entry Agent</p>
          </div>
        </div>
        <StatusBar />
      </header>
      <aside className="left">
        <ChatPanel />
        <KnowledgePanel />
      </aside>
      <main className="center">
        <SceneBoundary>
          <Suspense fallback={<div className="scene scene-fallback" role="status">Loading 3D view…</div>}>
            <Scene3D />
          </Suspense>
        </SceneBoundary>
        <TimelinePanel />
      </main>
      <AnswerPanel />
      {toast && (
        <div className="toast" role="alert">
          <span>{toast}</span>
          <button onClick={() => setToast(null)} aria-label="Dismiss">
            ×
          </button>
        </div>
      )}
    </div>
  );
}
