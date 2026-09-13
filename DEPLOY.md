# Deploying the demo publicly

The local/Docker Compose setup (`docker-compose.yml`) runs Ollama and Redis
as containers alongside the 4 app services — that's the right shape for
local development, but it doesn't map onto Vercel: Vercel runs stateless,
short-lived serverless functions, and this app needs a resident LLM
process, a persistent Redis connection, and 4 services calling each other
over HTTP. None of that fits a serverless function.

The split that does work, and what's set up here:

- **Backend** (gateway + 3 MCP services + Redis) → **Render**, via
  `render.yaml`. Render runs real containers from your existing
  Dockerfiles, so this is close to a direct port of docker-compose.yml.
- **LLM** → **Groq** (hosted API, free tier) instead of Ollama. Ollama
  needs a resident process holding a multi-GB model in memory — no
  serverless or free-tier container platform supports that. Groq's
  free tier has real usage limits (see their docs) but no cost.
- **Frontend** (`web/index.html`, a static copy of the chat UI) →
  **Vercel**, talking to the Render backend over CORS.

## 1. Deploy the backend to Render

1. Get a free Groq API key: https://console.groq.com/keys
2. In Render: **New → Blueprint**, point it at this repo. It reads
   `render.yaml` and creates all 4 services + Redis automatically.
3. On the `bank-agentic-gateway` service, set the env vars marked
   `sync: false` in `render.yaml`:
   - `GROQ_API_KEY` — the key from step 1
   - `ALLOWED_ORIGINS` — leave as `*` until step 2 gives you the Vercel
     URL, then narrow it to that exact origin
4. Deploy. Note the gateway's public URL
   (`https://bank-agentic-gateway.onrender.com` or similar).

Free-tier Render web services spin down after 15 minutes of inactivity and
take ~30-60s to wake back up on the next request — the first message in a
demo session may be slow for that reason alone, separate from LLM latency.

## 2. Deploy the frontend to Vercel

1. Edit `web/index.html`: change the `API_BASE` constant near the top of
   the `<script>` block to your Render gateway URL from step 1.
2. `vercel deploy` from the `web/` directory (or import the repo in the
   Vercel dashboard with `web/` as the root directory).
3. Once deployed, go back to Render and set `ALLOWED_ORIGINS` on the
   gateway to your Vercel URL, so CORS isn't wide open to `*` in the
   public demo.

## What's different from the local setup

- **LLM provider**: `groq` instead of `ollama` — no code path changes,
  just `LLM_PROVIDER=groq` (see `gateway/app/agents/llm_factory.py`).
- **Audit log**: written to `/tmp/audit.jsonl` on Render's free tier
  (no persistent disk — it resets on redeploy/restart). Fine for a
  portfolio demo; not durable audit storage.
- **Cost tracking**: Groq is priced at $0/token in `cost_tracker.py`,
  matching its free tier — this will need updating if you move to a paid
  Groq plan or a different hosted provider later.
