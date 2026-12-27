# Architecture
    Browser -> /api/chat (SSE) -> Genie agent -> MCP client -> /mcp -> core.py -> SQLite
    Browser -> /api/* (cart, confirm, status) -----------------------> core.py
    External assistant -> /mcp (Bearer token) -----------------------> core.py

- `core.py`: auth (PBKDF2, random tokens), data, filters, cart, orders. All rules are enforced here.
- ETA = prep minutes + 3 min per km from the city centre (no user address in the dataset).
- Status is derived from elapsed time: placed, preparing, out_for_delivery, delivered; or cancelled.
- Confirmation: `prepare_order` stores a pending order (user, cart snapshot, 5-minute expiry). The user approves it with a web session (`/api/approve`). Only then does `place_order` succeed, once. The MCP token cannot approve, and a changed cart voids it.
- Sessions expire in 24 hours and are stored hashed. MCP tokens are long-lived and separate.
- Genie's model is not given `place_order`.
- Injection: restaurant descriptions are never stored in the database or returned by tools.
- Allergens rely on the dataset's labels.

## Security and agent behaviour
- `/mcp` returns 401 without a valid token. DNS rebinding protection checks Host and Origin. No CORS headers are sent, so browsers stay same-origin.
- The approval dialog shows the stored pending order, not the current cart.
- Restaurant names match exactly; near matches are asked about, never auto-picked.
- The rule agent asks before substituting. The offer is held in memory until the next message.
- Hours are IST; opening time inclusive, closing time exclusive.
- Above Rs 2000, the second confirmation is enforced by `/api/approve` (browser session), not by client flags.
- Every MCP tool returns a strict Pydantic model (extra fields forbidden).
- Failed logins and registrations are rate limited. MCP tokens can be rotated. The page cannot be framed.
- Chat, AI-call and signup limits are atomic SQLite counters (core.take). Chat history is capped.
