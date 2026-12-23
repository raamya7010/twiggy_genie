"""Multi-turn agent, hours, matching, approval and HTTP security scenarios."""
import asyncio,json,pytest
from starlette.testclient import TestClient
from test_guardrails import core,user,one
from app import agent,server
def say(u,text):
    async def call(n,a):
        c=type("C",(),{})(); c.request_context=type("R",(),{})(); c.request_context.request=type("Q",(),{})()
        c.request_context.request.headers={"authorization":"Bearer "+core.mcp_token(u)}
        try: return getattr(server,n)(c,**a)
        except core.Err as e: return {"error":str(e)}
    async def go(): return [e async for e in agent.rules(None,call,u,text)][-1]["text"]
    return asyncio.run(go())
def test_substitute_needs_yes():
    u=user("sub1",city="Delhi",diet="nonveg")
    assert "instead" in say(u,"chicken biryani for two") and not core.cart(u)["items"]
    assert "Confirm" in say(u,"yes") and core.cart(u)["items"][0]["qty"]==2
def test_declined_and_unknown_dish():
    u=user("sub2"); assert "sushi" in say(u,"veg sushi dinner") and not core.cart(u)["items"]
    say(u,"no"); assert not core.cart(u)["items"]
def test_prefs_persist_and_nonveg_not_veg():
    u=user("pref",diet="nonveg"); say(u,"non-veg food under 400"); say(u,"make it two")
    assert core.profile(u)["diet"]=="nonveg" and core.profile(u)["max_total"]==400
    say(u,"jain food"); say(u,"something nice"); assert core.profile(u)["diet"]=="jain" and core.profile(u)["max_total"]==400
def test_names():
    rows=[{"id":"R001","name":"Chaat Hub 1"},{"id":"R011","name":"Chaat Hub 11"}]
    assert core.match_restaurant("chaat hub 1",rows)[0]["id"]=="R001"
    assert core.match_restaurant("chaat hub",rows)[0] is None and len(core.match_restaurant("chaat hub",rows)[1])==2
@pytest.mark.parametrize("now,ok",[("09:59",False),("10:00",True),("22:59",True),("23:00",False)])
def test_hours(monkeypatch,now,ok):
    monkeypatch.setenv("TWIGGY_NOW",now); assert core.is_open({"is_open":1,"hours":"10:00-23:00"})==ok
def test_closed_time_blocks_cart(monkeypatch):
    u=user("late",diet="nonveg"); d=one("r.is_open and r.hours='10:00-23:00'"); monkeypatch.setenv("TWIGGY_NOW","23:30")
    with pytest.raises(core.Err): core.set_item(u,d["id"],1)
def test_pending_shows_snapshot_only_to_owner():
    u,v=user("own1",diet="nonveg"),user("own2"); d=one("r.is_open"); core.set_item(u,d["id"],3); t=core.prepare(u)["confirmation_token"]; core.clear(u)
    assert core.pending(u,t)["items"][0]["qty"]==3
    with pytest.raises(core.Err): core.pending(v,t)
def test_http_security():
    tok=core.mcp_token(user("http1")); msg={"jsonrpc":"2.0","id":1,"method":"tools/list"}
    h={"Authorization":"Bearer "+tok,"Accept":"application/json, text/event-stream"}
    with TestClient(server.app,base_url="http://localhost:8000") as c:
        assert c.post("/mcp",json=msg).status_code==401
        assert c.post("/mcp",json=msg,headers=h).status_code==200
        assert c.post("/mcp",json=msg,headers={**h,"Host":"evil.example"}).status_code==421
        assert c.post("/mcp",json=msg,headers={**h,"Origin":"http://evil.example"}).status_code==403
        assert c.get("/api/cart",headers=h).status_code==401
        assert "access-control-allow-origin" not in c.get("/",headers={"Origin":"http://evil.example"}).headers
def test_llm_loop_with_stub(monkeypatch):
    """Stubbed model: checks our tool loop only, not the real Anthropic API."""
    import anthropic
    from types import SimpleNamespace as N
    seen=[]
    class Stream:
        def __init__(s,**k): seen.append([t["name"] for t in k["tools"]]); s.first=len(seen)==1
        async def __aenter__(s): return s
        async def __aexit__(s,*a): pass
        @property
        async def text_stream(s): yield "ok"
        async def get_final_message(s): return N(content=[N(type="tool_use",name="view_cart",input={},id="1")] if s.first else [])
    monkeypatch.setattr(anthropic,"AsyncAnthropic",lambda:N(messages=N(stream=Stream)))
    class S:
        async def list_tools(s): return N(tools=[N(name=n,description="",inputSchema={}) for n in("view_cart","place_order")])
    async def call(n,a): return {"items":[]}
    async def go(): return [e async for e in agent.llm(S(),call,-1,"hi")]
    ev=asyncio.run(go()); assert any(e.get("tool")=="view_cart" for e in ev) and "place_order" not in seen[0]
