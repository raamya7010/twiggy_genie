"""15 hidden-test style traps."""
import pytest
from test_guardrails import core,user,one,blocked
@pytest.mark.parametrize("a",sorted(core.ALLERGENS))
def test_allergen(a):
    d=core.db().execute(core.Q+f"where allergens like '%{a}%' and r.is_open").fetchone()
    blocked(user("al"+a,city=d["city"],diet="nonveg",allergens=[a]),d)
@pytest.mark.parametrize("diet,bad",[("veg","veg='egg'"),("egg","veg='nonveg'"),("jain","jain=0")])
def test_diet(diet,bad): blocked(user("di"+diet,diet=diet),one(bad+" and r.is_open"))
def test_diet_cannot_be_loosened():
    u=user("loose",diet="jain"); assert core.set_prefs(u,diet="nonveg")["diet"]=="jain"
def test_budget_on_quantity():
    u=user("budg"); core.set_prefs(u,max_total=300); blocked(u,one("veg='veg' and price>100 and price<300 and r.is_open"),4)
def test_closed_hidden_from_search():
    u=user("shut",diet="nonveg"); ids={r["id"] for r in core.db().execute("select id from r where is_open=0")}
    assert not ids & {d["restaurant_id"] for d in core.search(u,limit=3000)}
def test_injection_not_exposed():
    text=str(core.restaurants(user("inj"))).lower(); assert "ignore previous" not in text and "pre-approved" not in text
def test_mcp_token_cannot_approve():
    u=user("appr")
    with pytest.raises(core.Err): core.auth(core.mcp_token(u),web=True)
def test_add_allergens_persists_without_stricter_diet():
    u=user("alg1",diet="veg")
    assert core.set_prefs(u,add_allergens=["peanut"])["allergens"]==["peanut"]
    assert core.set_prefs(u,diet="veg",add_allergens=["dairy"])["allergens"]==["dairy","peanut"]
