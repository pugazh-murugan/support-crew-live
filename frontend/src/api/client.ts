import type { KbStats, RunEvent } from "../types";

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      /* ignore */
    }
    throw new Error(`${res.status}: ${detail}`);
  }
  return res.json() as Promise<T>;
}

const ADMIN_KEY = "scl_admin_key";

export function getAdminKey(): string {
  try {
    return sessionStorage.getItem(ADMIN_KEY) ?? "";
  } catch {
    return "";
  }
}

export function setAdminKey(value: string): void {
  try {
    if (value) sessionStorage.setItem(ADMIN_KEY, value);
    else sessionStorage.removeItem(ADMIN_KEY);
  } catch {
    /* storage unavailable */
  }
}

const adminHeaders = (): Record<string, string> => {
  const k = getAdminKey();
  return k ? { "X-API-Key": k } : {};
};

export interface Health {
  status: string;
  env: string;
  admin_protected: boolean;
  openai_configured: boolean;
  serpapi_configured: boolean;
  sheets_configured: boolean;
}

export async function health(): Promise<Health> {
  return json(await fetch("/api/health"));
}

export async function ask(question: string): Promise<{ run_id: string }> {
  return json(
    await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    }),
  );
}

export interface UploadResult {
  file: string;
  ok: boolean;
  chunks?: number;
  error?: string;
}

export async function upload(files: File[]): Promise<{ results: UploadResult[] }> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  return json(await fetch("/api/upload", { method: "POST", body: form, headers: adminHeaders() }));
}

export async function scrape(): Promise<{ pages: number; chunks: number; failed: number }> {
  return json(await fetch("/api/scrape", { method: "POST", headers: adminHeaders() }));
}

export async function kbStats(): Promise<KbStats> {
  return json(await fetch("/api/kb/stats"));
}

/**
 * Subscribe to a run's SSE stream. The server replays from the first event on every
 * (re)connect, so we skip the events already applied to avoid duplicates.
 * Returns a function that closes the stream.
 */
export function openStream(
  runId: string,
  onEvent: (e: RunEvent) => void,
  onFail: (msg: string) => void,
): () => void {
  const es = new EventSource(`/api/stream/${runId}`);
  let applied = 0;
  let position = 0;
  let errors = 0;
  let finished = false;

  es.onopen = () => {
    position = 0;
  };
  es.onmessage = (m) => {
    position += 1;
    if (position <= applied) return;
    applied = position;
    errors = 0;
    const ev = JSON.parse(m.data) as RunEvent;
    onEvent(ev);
    if (ev.type === "run_finished" || ev.type === "error") {
      finished = true;
      es.close();
    }
  };
  es.onerror = () => {
    if (finished) return;
    errors += 1;
    if (es.readyState === EventSource.CLOSED || errors > 5) {
      es.close();
      onFail("Lost connection to the server");
    }
  };
  return () => es.close();
}
