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
- **LLM** → **Ollama Cloud's direct API** instead of a local daemon. A
  local Ollama needs a resident process holding a multi-GB model in
  memory — no serverless or free-tier container platform supports that.
  Ollama Cloud is reachable at `https://ollama.com` with just an API
  key, no daemon or tunnel needed, so the same `LLM_PROVIDER=ollama` code
  path used locally works unchanged — only `OLLAMA_BASE_URL` and
  `OLLAMA_API_KEY` differ. (Groq is also supported, see
  `gateway/app/agents/llm_factory.py`, if you'd rather use that instead.)
- **Frontend** (`web/index.html`, a static copy of the chat UI) →
  **Vercel**, talking to the Render backend over CORS.

## 1. Deploy the backend to Render

1. Get an Ollama Cloud API key: https://ollama.com/settings/keys
2. In Render: **New → Blueprint**, point it at this repo. It reads
   `render.yaml` and creates all 4 services + Redis automatically.
3. On the `bank-agentic-gateway` service, set the env vars marked
   `sync: false` in `render.yaml`:
   - `OLLAMA_API_KEY` — the key from step 1
   - `ALLOWED_ORIGINS` — leave as `*` until step 2 gives you the Vercel
     URL, then narrow it to that exact origin
4. Deploy. Note the gateway's public URL
   (`https://bank-agentic-gateway.onrender.com` or similar).

Free-tier Render web services spin down after 15 minutes of inactivity and
take ~30-60s to wake back up on the next request — the first message in a
demo session may be slow for that reason alone, separate from LLM latency.

**If a Render env var change or redeploy doesn't seem to take effect**:
Blueprint syncs don't always re-apply `render.yaml` changes to services
that already exist — go to the service's **Environment** tab and set/
verify the value directly, then use **Manual Deploy → Deploy latest
commit** rather than assuming a git push alone triggered a fresh deploy.

## 2. Deploy the frontend to Vercel

1. Edit `web/index.html`: change the `API_BASE` constant near the top of
   the `<script>` block to your Render gateway URL from step 1.
2. `vercel deploy` from the `web/` directory (or import the repo in the
   Vercel dashboard with `web/` as the root directory).
3. Once deployed, go back to Render and set `ALLOWED_ORIGINS` on the
   gateway to your Vercel URL, so CORS isn't wide open to `*` in the
   public demo.

## What's different from the local setup

- **LLM provider**: still `ollama`, just pointed at Ollama Cloud instead
  of a local daemon: `OLLAMA_BASE_URL=https://ollama.com`,
  `OLLAMA_MODEL=gpt-oss:20b`, `OLLAMA_API_KEY=<key>` (see
  `gateway/app/agents/llm_factory.py` and `.env.example`).
- **Audit log**: written to `/tmp/audit.jsonl` on Render's free tier
  (no persistent disk — it resets on redeploy/restart). Fine for a
  portfolio demo; not durable audit storage.
- **Cost tracking**: Ollama is priced at $0/token in `cost_tracker.py`,
  matching Ollama Cloud's free tier — this will need updating if you
  move to a paid plan or a different hosted provider later.
- **CrewAI's `cache_breakpoint` message flag**: worked around in
  `llm_factory.py` (`_patch_cache_breakpoint_stripping`) — a CrewAI
  1.15.21 bug where an internal prompt-caching marker leaks into the
  outgoing message payload for providers that route through its generic
  litellm-backed `LLM` class (e.g. Groq). Ollama's own concrete class
  isn't affected, but the patch is provider-agnostic and harmless either
  way. See that function's docstring for the full story.
