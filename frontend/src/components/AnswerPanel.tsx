import { useState } from "react";
import { useRunStore } from "../store/runStore";
import { AGENTS, AGENT_META, type ProducedBy } from "../types";

const BADGE: Record<ProducedBy, { text: string; cls: string }> = {
  assistant: { text: "Answered by Assistant · knowledge base", cls: "assistant" },
  search: { text: "Answered by Search Assistant · live web", cls: "search" },
  none: { text: "No reliable answer found", cls: "none" },
};

const STATUS_LABEL = { idle: "Waiting", working: "Working", done: "Done", error: "Failed" } as const;

export function AnswerPanel() {
  const question = useRunStore((s) => s.question);
  const running = useRunStore((s) => s.running);
  const error = useRunStore((s) => s.error);
  const finalAnswer = useRunStore((s) => s.finalAnswer);
  const producedBy = useRunStore((s) => s.producedBy);
  const sources = useRunStore((s) => s.sources);
  const robots = useRunStore((s) => s.robots);
  const assistantAnswer = useRunStore((s) => s.assistantAnswer);
  const assistantConfidence = useRunStore((s) => s.assistantConfidence);
  const searchAnswer = useRunStore((s) => s.searchAnswer);
  const searchError = useRunStore((s) => s.searchError);
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(finalAnswer);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable */
    }
  };

  const hasAnswer = !!finalAnswer;
  const started = running || !!question;

  return (
    <section className="answer-panel" aria-labelledby="ans-h" aria-live="polite">
      <div className="answer-head">
        <h2 id="ans-h">Answer</h2>
        {hasAnswer && (
          <button className="ghost" onClick={copy}>
            {copied ? "Copied ✓" : "Copy"}
          </button>
        )}
      </div>

      {!started && (
        <div className="empty">
          <div className="empty-icon" aria-hidden="true">
            💬
          </div>
          <p className="empty-title">Your answer will appear here</p>
          <p className="muted">
            Ask a question on the left or pick an example. Watch each agent work in the 3D scene;
            the full answer shows in this panel.
          </p>
        </div>
      )}

      {started && (
        <>
          <div className="q-card">
            <span className="q-label">Question</span>
            <p>{question}</p>
          </div>

          <ol className="steps" aria-label="Agent progress">
            {AGENTS.map((a) => {
              const r = robots[a];
              return (
                <li
                  key={a}
                  className={`step ${r.status}`}
                  style={{ ["--c" as string]: AGENT_META[a].color }}
                >
                  <span className="step-dot" aria-hidden="true">
                    {r.status === "done" ? "✓" : r.status === "error" ? "!" : ""}
                  </span>
                  <span className="step-body">
                    <strong>{AGENT_META[a].label}</strong>
                    <small>{r.message || STATUS_LABEL[r.status]}</small>
                  </span>
                </li>
              );
            })}
          </ol>

          {running && !hasAnswer && (
            <div className="skeleton" aria-hidden="true">
              <span />
              <span />
              <span style={{ width: "60%" }} />
            </div>
          )}

          {error && !hasAnswer && (
            <div className="error-box" role="alert">
              {error}
            </div>
          )}

          {hasAnswer && (
            <article className="final">
              {producedBy && (
                <span className={`badge ${BADGE[producedBy].cls}`}>{BADGE[producedBy].text}</span>
              )}
              <p className="final-text">{finalAnswer}</p>

              {sources.length > 0 && (
                <div>
                  <h3>Sources</h3>
                  <ul className="chips" aria-label="Sources">
                    {sources.map((s) => (
                      <li key={s}>
                        {/^https?:\/\//.test(s) ? (
                          <a href={s} target="_blank" rel="noreferrer noopener" title={s}>
                            {s.replace(/^https?:\/\//, "").slice(0, 56)}
                          </a>
                        ) : (
                          <span>{s}</span>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <details className="how">
                <summary>How the agents answered</summary>
                <dl>
                  <dt style={{ color: AGENT_META.assistant.color }}>
                    Assistant
                    {assistantConfidence !== null &&
                      ` · confidence ${Math.round(assistantConfidence * 100)}%`}
                  </dt>
                  <dd>{assistantAnswer || "Nothing found in the knowledge base."}</dd>
                  <dt style={{ color: AGENT_META.search.color }}>Search Assistant</dt>
                  <dd className={!searchAnswer && searchError ? "warn" : undefined}>
                    {searchAnswer ||
                      (searchError ? `Web search failed: ${searchError}` : "No supporting web result.")}
                  </dd>
                </dl>
              </details>
            </article>
          )}
        </>
      )}
    </section>
  );
}
