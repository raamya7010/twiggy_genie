# Twiggy Genie
Python, Starlette, official MCP SDK, SQLite: one language, one process, no build step.

    python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    uvicorn app.server:app --port 8000                  # open http://localhost:8000

- `ANTHROPIC_API_KEY` turns on the Claude agent (`MODEL` overrides it). Without it a rule-based parser answers.
- `DB` sets the database path. `PORT` must match the server port.
- MCP: `http://localhost:8000/mcp`, header `Authorization: Bearer <token>` (shown after sign-in).
- Tests: `pytest`. With the server running: `python smoke.py`, `python evals.py`.
- Deploy: `docker build -t genie .` then `docker run -p 8000:8000 genie`. Use HTTPS and a persistent volume for `DB`.

`python smoke_all.py` (server running) checks all 12 tools.

## Environment
| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Enables Claude mode. Secret. |
| `MODEL` | Claude model override |
| `PUBLIC_URL` | Public base URL: approval links and allowed Host/Origin. Defaults to Render's `RENDER_EXTERNAL_URL`, else localhost:8000 |
| `PORT` | Server port |
| `DB` | SQLite path |
| `TWIGGY_NOW` | HH:MM simulated IST clock for tests. Never set in production |

## Deploy on Render (not done)
Push to GitHub, then New > Blueprint (render.yaml). Enter `ANTHROPIC_API_KEY`. Set `PUBLIC_URL` only for a custom domain. Verify login, order, approval and `/mcp` on the live URL.

**Storage:** the free plan's disk is wiped on restart or redeploy, so accounts and orders are lost. To keep them, use a paid instance, attach a persistent disk at `/var/data` and set `DB=/var/data/twiggy.db`.

See TEST_REPORT.md for results and limitations.

## Request limits
| Variable | Default |
|---|---|
| `CHAT_PER_MIN` / `CHAT_PER_DAY` (per user) | 5 / 30 |
| `CHAT_GLOBAL_PER_MIN` / `CHAT_GLOBAL_PER_DAY` | 20 / 200 |
| `LLM_CALLS_PER_DAY` (all Claude API calls) | 300, then basic mode |
| `SIGNUPS_PER_IP_HOUR` / `SIGNUPS_PER_DAY` | 5 / 50 |
| `MAX_USERS` | 500 |

Counters live in SQLite, so a restart resets them. Set a spend limit in the Anthropic console as the hard cap.
