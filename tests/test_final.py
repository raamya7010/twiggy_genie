import pytest
from starlette.testclient import TestClient
from test_guardrails import core,user,one
from app import server
def test_large_order_needs_browser_second_confirm():
    u=user("big1",diet="nonveg"); core.set_item(u,one("r.is_open and price>100")["id"],30); t=core.prepare(u)["confirmation_token"]
    with pytest.raises(core.Err): core.approve(u,t)
    with pytest.raises(core.Err): core.place(u,t,True,True)
def test_login_rate_limit():
    user("lim1")
    for _ in range(5):
        with pytest.raises(core.Err,match="Wrong"): core.login("lim1","badpassword")
    with pytest.raises(core.Err,match="Too many"): core.login("lim1","password1")
    assert core.login("lim1","password1","other-ip")
def test_rotation_revokes():
    u=user("rot1"); old=core.mcp_token(u); core.rotate_mcp(u)
    with pytest.raises(core.Err): core.auth(old)
def test_http_input_and_frame_headers():
    c=TestClient(server.app,base_url="http://localhost:8000")
    assert c.post("/api/login",json={"name":["x"],"password":1}).status_code==400
    assert "DENY"==c.get("/").headers["x-frame-options"]
