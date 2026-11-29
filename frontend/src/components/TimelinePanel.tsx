import { useEffect, useRef } from "react";
import { useRunStore } from "../store/runStore";
import { AGENTS, AGENT_META } from "../types";

export function TimelinePanel() {
  const events = useRunStore((s) => s.events);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "nearest" });
  }, [events.length]);

  const general = events.filter((e) => !e.agent);

  return (
    <section className="timeline" aria-labelledby="tl-h">
      <h2 id="tl-h">Live timeline</h2>
      {events.length === 0 && <p className="muted">Events appear here as the agents work.</p>}
      <div className="lanes">
        {AGENTS.map((a) => (
          <div key={a} className="lane" style={{ borderTopColor: AGENT_META[a].color }}>
            <h3 style={{ color: AGENT_META[a].color }}>{AGENT_META[a].label}</h3>
            <ul>
              {events
                .filter((e) => e.agent === a)
                .map((e, i) => (
                  <li key={i} className={e.type}>
                    <time>{new Date(e.ts * 1000).toLocaleTimeString([], { hour12: false })}</time>
                    <span className="type">{e.type.replace("_", " ")}</span>
                    {e.message}
                  </li>
                ))}
            </ul>
          </div>
        ))}
      </div>
      {general.length > 0 && (
        <ul className="general">
          {general.map((e, i) => (
            <li key={i} className={e.type}>
              <span className="type">{e.type.replace("_", " ")}</span> {e.message}
            </li>
          ))}
        </ul>
      )}
      <div ref={endRef} />
    </section>
  );
}
