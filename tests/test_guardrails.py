import os,tempfile
os.environ.update(DB=tempfile.mktemp(),TWIGGY_NOW="13:00")
import pytest
from app import core
core.seed()
def user(n,**k): return core.auth(core.register(n,"password1",**k))
def one(where): return core.db().execute(core.Q+"where r.city='Bengaluru' and "+where).fetchone()
def blocked(u,d,q=1):
    with pytest.raises(core.Err): core.set_item(u,d["id"],q)
def test_diet_allergen_budget():
    u=user("aaa",allergens=["peanut"])
    blocked(u,one("d.veg='nonveg' and r.is_open"))
    blocked(u,one("allergens like '%peanut%' and veg='veg' and r.is_open"))
    core.set_prefs(u,max_total=50); blocked(u,one("veg='veg' and allergens='[]' and r.is_open"))
def test_jain_closed_other_city():
    blocked(user("bbb",diet="jain"),one("jain=0 and r.is_open"))
    blocked(user("ccc",diet="nonveg"),one("r.is_open=0"))
    blocked(user("ddd",city="Pune"),one("r.is_open"))
def test_confirmation_isolation_large():
    u,v=user("eee",diet="nonveg"),user("fff",diet="nonveg"); d=one("r.is_open and price>100")
    core.set_item(u,d["id"],30); assert not core.cart(v)["items"]
    t=core.prepare(u)["confirmation_token"]
    for args in [(u,t),(u,t,True),(v,t,True,True)]:
        with pytest.raises(core.Err): core.place(*args)
    with pytest.raises(core.Err): core.place(u,t,True,True)
    with pytest.raises(core.Err): core.approve(v,t)
    core.approve(u,t,True); o=core.place(u,t,True,True)
    with pytest.raises(core.Err): core.track(v,o["order_id"])
    with pytest.raises(core.Err): core.place(u,t,True,True)
def test_cart_change_voids_token():
    u=user("ggg",diet="nonveg"); d=one("r.is_open"); core.set_item(u,d["id"],1); t=core.prepare(u)["confirmation_token"]; core.set_item(u,d["id"],2)
    with pytest.raises(core.Err): core.place(u,t,True)
def test_no_descriptions_stored():
    assert "description" not in [r[1] for r in core.db().execute("pragma table_info(r)")]
