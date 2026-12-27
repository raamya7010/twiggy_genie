import pytest
from starlette.testclient import TestClient
from test_guardrails import core,user
from app import server
def reset():
    with core.db() as c: c.execute("create table if not exists f(k,at real)"); c.execute("delete from f")
def client(tok=None): return TestClient(server.app,base_url="http://localhost:8000",headers={"Authorization":"Bearer "+tok} if tok else {})
def test_user_chat_limit(monkeypatch):
    reset(); monkeypatch.setenv("CHAT_PER_MIN","2"); core.chat_allowed(1); core.chat_allowed(1)
    with pytest.raises(core.Limit): core.chat_allowed(1)
    core.chat_allowed(2)
def test_global_limit_returns_429(monkeypatch):
    reset(); monkeypatch.setenv("CHAT_GLOBAL_PER_DAY","0")
    t=core.register("glob1","password1"); r=client(t).post("/api/chat",json={"message":"hi"}); assert r.status_code==429
def test_signup_limits(monkeypatch):
    reset(); monkeypatch.setenv("SIGNUPS_PER_IP_HOUR","1"); c=client()
    assert c.post("/api/register",json={"name":"sg1","password":"password1"}).status_code==200
    assert c.post("/api/register",json={"name":"sg2","password":"password1"}).status_code==429
    reset(); monkeypatch.setenv("MAX_USERS","1"); assert c.post("/api/register",json={"name":"sg3","password":"password1"}).status_code==429
def test_login_cleanup_keeps_daily_counts():
    reset(); core.take(("x",5,86400))
    with core.db() as c: c.execute("update f set at=at-1000")
    core.throttle("y",5); assert core.db().execute("select count(*) from f where k='x'").fetchone()[0]==1
def test_key_not_served(monkeypatch):
    reset(); monkeypatch.setenv("ANTHROPIC_API_KEY","test-secret-value"); t=core.register("key1","password1"); c=client(t)
    for path in("/","/api/cart","/api/history","/api/mcp-token"): assert "test-secret-value" not in c.get(path).text
def test_ai_budget_falls_back_without_calling_api(monkeypatch):
    import asyncio,anthropic
    from types import SimpleNamespace as N
    from app import agent
    reset(); monkeypatch.setenv("LLM_CALLS_PER_DAY","0"); monkeypatch.setattr(anthropic,"AsyncAnthropic",lambda **k:pytest.fail("API called"))
    class S:
        async def list_tools(s): return N(tools=[])
    async def call(n,a): return {}
    async def go(): return [e async for e in agent.llm(S(),call,-5,"something nice")]
    assert "basic mode" in asyncio.run(go())[0]["text"]
