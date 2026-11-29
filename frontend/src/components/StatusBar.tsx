import { useHealth } from "../store/healthStore";

type Tone = "ok" | "warn" | "bad" | "idle";

function Pill({ tone, label, detail }: { tone: Tone; label: string; detail: string }) {
  return (
    <li className={`pill ${tone}`} title={`${label}: ${detail}`}>
      <span className="pill-dot" aria-hidden="true" />
      <span className="pill-label">{label}</span>
      <span className="pill-detail">{detail}</span>
    </li>
  );
}

export function StatusBar() {
  const online = useHealth((s) => s.online);
  const h = useHealth((s) => s.health);

  if (online === null) return <ul className="pills" aria-label="System status" />;

  return (
    <ul className="pills" aria-label="System status">
      <Pill tone={online ? "ok" : "bad"} label="API" detail={online ? "online" : "offline"} />
      {online && h && (
        <>
          <Pill
            tone={h.openai_configured ? "ok" : "bad"}
            label="OpenAI"
            detail={h.openai_configured ? "ready" : "key missing"}
          />
          <Pill
            tone={h.serpapi_configured ? "ok" : "warn"}
            label="Web search"
            detail={h.serpapi_configured ? "SerpAPI" : "portal browser"}
          />
          <Pill
            tone={h.sheets_configured ? "ok" : "idle"}
            label="Sheets"
            detail={h.sheets_configured ? "logging" : "off"}
          />
          {h.env === "production" && <Pill tone="idle" label="Env" detail="production" />}
        </>
      )}
    </ul>
  );
}
