# Support Crew Live

Ask a support question and three CrewAI agents handle it in sequence, while a React + Three.js UI shows the work live.

1. **Assistant** – answers from a RAG knowledge base (LanceDB) built from a scraped portal and uploaded files.
2. **Search Assistant** – searches the live portal with Playwright. Its answer becomes the primary answer when the Assistant found nothing or its confidence is below `CONFIDENCE_THRESHOLD`; otherwise it adds supporting context.
3. **Entry Agent** – saves the question, both answers, the final answer, timestamp and status to `backend/logs/support_log.txt` and a Google Sheet.

**Stack:** CrewAI, OpenAI, LanceDB, Playwright, FastAPI, React + TypeScript (Vite), React Three Fiber, Google Sheets (gspread).

## Architecture

```mermaid
flowchart LR
  UI[React + R3F UI] -- POST /api/ask --> API[FastAPI]
  API -- thread --> Crew[CrewAI crew]
  Crew --> A[Assistant] --> S[Search Assistant] --> E[Entry Agent]
  A -- embeddings + search --> L[(LanceDB)]
  S -- Playwright --> P[Support portal]
  E --> T[support_log.txt]
  E --> G[Google Sheets]
  Crew -- events --> Bus[Event bus]
  Bus -- SSE /api/stream/id --> UI
  UI -- upload / scrape --> API --> L
```

## Setup

### Backend (Python 3.11+)
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
cp .env.example .env        # then fill in values
uvicorn app.main:app --reload
```
Set at least `OPENAI_API_KEY`. For the Search Assistant, either set `SERPAPI_API_KEY` (web search through [SerpAPI](https://serpapi.com); set `SERPAPI_SITE_RESTRICT=true` to limit it to the `PORTAL_BASE_URL` domain) or leave it empty and set `PORTAL_BASE_URL` / `PORTAL_SEARCH_URL` (use `{query}` as the placeholder) to search the portal with Playwright.

### Frontend (Node 20+)
```bash
cd frontend
npm install
npm run dev     # http://localhost:5173, proxies /api to :8000
```

### Google Sheets (optional)
1. In Google Cloud, create a project, enable the **Google Sheets API** and **Google Drive API**.
2. Create a **service account** and download its JSON key. Save it as `backend/service_account.json`.
3. Create a Google Sheet and **share it (Editor)** with the service account's `client_email`.
4. Set `GOOGLE_SERVICE_ACCOUNT_JSON=./service_account.json`, `GOOGLE_SHEET_ID=<id from the sheet URL>`, `GOOGLE_SHEET_TAB=Support Log`. The tab is created with a header row if it doesn't exist.

Without these, the Sheets step is skipped and reported as `saved_sheet=false`; the run still completes.

## Deploy with Docker (production)

```bash
cp backend/.env.example backend/.env     # then fill in OPENAI_API_KEY, ADMIN_API_KEY, ...
docker compose up -d --build
# open http://localhost:8080   (WEB_PORT=9000 docker compose up -d  to change the port)
```

| Piece | Details |
|---|---|
| `web` | nginx (unprivileged, read-only fs) serves the built React app and proxies `/api` to the backend. SSE (`/api/stream/*`) is proxied unbuffered. Sends CSP, `X-Frame-Options`, `nosniff`, cache headers; gzip on. |
| `backend` | FastAPI on Python 3.12 with Chromium for Playwright, runs as a non-root user, **not published to the host** (only `web` can reach it). Healthcheck on `/api/health`. |
| Data | Named volumes: `kb-data` (LanceDB + uploads) and `support-logs` (`support_log.txt`). Back these up. |
| Google Sheets | Put the service-account JSON at `secrets/service_account.json` (git-ignored) and set `GOOGLE_SHEET_ID`. |

**Production settings** (`backend/.env`):
- `ADMIN_API_KEY` - **required**. In production the upload / scrape / SerpAPI-status endpoints are disabled until it is set; the UI shows an *Admin key* field and sends it as `X-API-Key`.
- `RATE_LIMIT_PER_MINUTE` (default 10 per client IP) and `MAX_CONCURRENT_RUNS` (default 3) protect your OpenAI/SerpAPI spend. Excess requests get HTTP 429.
- `APP_ENV=production` is set by compose: API docs (`/docs`) are hidden.
- `CORS_ORIGINS` - the public URL of the site if it is served from another origin than `http://localhost:8080`.

### Going live with HTTPS (checklist)

1. **Server:** any Linux VM with Docker (2 GB RAM or more) and ports 80 and 443 open.
2. **Domain:** create a DNS `A` record, e.g. `support.yourcompany.com`, pointing to the server's IP.
3. **Secrets:** on the server, `cp backend/.env.example backend/.env` and set `OPENAI_API_KEY`, `ADMIN_API_KEY`
   (generate with `python -c "import secrets; print(secrets.token_urlsafe(32))"`) and optionally `SERPAPI_API_KEY`.
   Never put keys in source files or commit `.env`.
4. **Start with HTTPS:**
   ```bash
   DOMAIN=support.yourcompany.com docker compose -f docker-compose.yml -f docker-compose.https.yml up -d --build
   ```
   Caddy fetches and renews the certificate automatically (keep the `caddy-data` volume). The plain-HTTP port is not published in this mode.
5. **Verify:** open `https://support.yourcompany.com`; the status pills at the top should be green; in *Knowledge base* enter the admin key, then upload a file.
6. **Operate:** `docker compose logs -f backend`, `docker compose ps`; back up the `kb-data` and `support-logs` volumes.

Using a managed platform (Render, Railway, Azure Container Apps, ...) instead? Deploy the `web` and `backend` images, let the platform provide HTTPS, and
make sure `/api/` is routed to the backend and server-sent events are not buffered.

**Run it behind HTTPS.** Put the `web` container behind a TLS-terminating reverse proxy (Caddy, Traefik, a cloud load balancer) that forwards `X-Forwarded-For` so rate limiting sees real client IPs. Add `Strict-Transport-Security` there.

**Single worker.** The live event stream and the rate limiter are in-process memory, so the backend runs one uvicorn worker. Scale up by making the bus/limiter Redis-backed before adding replicas.

Useful: `docker compose logs -f backend`, `docker compose ps` (health), `docker compose down` (keeps volumes).

## Using it
Try it quickly with the bundled sample: upload `backend/sample_docs/support_faq.txt`, then ask e.g. *"How long is the password reset link valid?"* or *"What is the refund window for annual plans?"*.

1. Upload files (PDF, TXT, MD, DOCX; ≤10 MB) and/or click **Scrape portal** to build the knowledge base.
2. Ask a question. Watch the robots hand results to each other; the final answer shows which agent produced it.

## API
| Endpoint | Purpose |
|---|---|
| `POST /api/ask` `{question}` → `{run_id}` | start a run (background) |
| `GET /api/stream/{run_id}` | SSE events (replayed from the start, closes after `run_finished`/`error`) |
| `POST /api/upload` | multipart `files` |
| `POST /api/scrape` | crawl `PORTAL_BASE_URL` (same domain, robots.txt respected, `MAX_PAGES`/`MAX_DEPTH`) |
| `GET /api/kb/stats` | chunk count and sources |
| `GET /api/health` | status + which integrations are configured |

Event shape: `{run_id, ts, type, agent, message, data?}` with types `run_started | agent_started | tool_called | tool_result | agent_finished | handoff | run_finished | error`.

## Tests
```bash
cd backend && pip install -r requirements-dev.txt && pytest -q   # chunking, events, merge rule, SerpAPI, settings, auth/rate limits
cd frontend && npm run build     # type-check + production build
```

## Assumptions and design notes
- The final answer is decided in Python (`decide_final`), not by an LLM, so the fallback rule is deterministic: Assistant answer if present and confidence ≥ threshold (plus portal context when available); otherwise the Search Assistant's answer; otherwise a polite "no answer" message.
- The Entry Agent has one tool, `save_support_record`, that writes both sinks, so both are always written together. If the agent skips the tool, the server saves the record itself.
- The Entry task's details are filled in with the computed final answer once the Search task finishes.
- Portal result extraction is generic (result-like links); if your portal has a distinctive markup, adjust `_extract_results` in `portal_search_tool.py`.
- The Search Assistant's answer is only trusted if the portal tool actually read at least one page; otherwise it is discarded (the LLM tends to echo the Assistant's answer). Its `sources` are limited to URLs the tool really read. If the portal adds nothing, a below-threshold knowledge-base answer is still returned with a low-confidence caveat.
- The Vite proxy targets `127.0.0.1:8000` (not `localhost`) so Node's IPv6-first resolution can't hit another service (e.g. a Docker container) bound to `::1:8000`.
- Playwright and CrewAI run in worker threads (`asyncio.to_thread`), keeping the event loop free.
- No `docker-compose.yml` is included (it was optional).
