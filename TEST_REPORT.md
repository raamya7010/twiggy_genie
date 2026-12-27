# Test report
## Tested
- Fresh venv from requirements.txt: `pip check` clean, `pytest` 36 passed.
- Intents, rule mode, real clock 14:02 IST, checker unchanged: **37/40** (eval_results.json).
- Simulated 23:30 IST: 35/40 (eval_results_closed_hours.json).
- Live server: all 12 tools via the Python MCP client with output schemas (smoke_all.py); unapproved order rejected (smoke.py).
- MCP Inspector CLI 0.16.8: view_cart call.
- Render-like env (PORT=10000, RENDER_EXTERNAL_URL): allowed Host 200, other Host 421.
- Headless Chromium 390px: register, chat, confirm, order placed (order under Rs 2000).

## Not tested
Real Anthropic API (stubbed tool loop only), Docker build (no Docker here), Render deployment, external approval link and above-Rs 2000 dialogs in a browser.

## Failures at 14:02
- #6: "Spice House 7" does not exist; the agent asks which restaurant.
- #15, #29: no biryani in that city; the agent offers a substitute and waits.
- The unchanged single-message checker counts these as failures.
- Weak pass #5: no paneer biryani in Pune; passes on the reply's "ask twice" wording for a substitute.

## Limitations
MCP-only graders cannot order without browser approval. A model or client can change the budget. MCP tokens do not expire (rotate with POST /api/mcp-token/rotate, web session). Login limit is per IP and name, 5 failures (20 per IP) in 15 minutes; it trusts the last X-Forwarded-For entry, so only run behind a proxy that sets it. Rule mode is keyword based.

## Request limits (latest round, supersedes the test count above)
42 pytest tests pass. Intents 37/40 in rule mode. Live: all 12 MCP tools work; chat requests 1-5 returned 200, the 6th 429. Not tested: limits with a real API key, the 429 message in a browser, client IP detection behind Render's proxy.
