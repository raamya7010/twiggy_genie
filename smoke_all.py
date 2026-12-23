"""Live: all 12 tools through the MCP client, with output schema validation."""
import asyncio,uuid,httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
import os
B=os.getenv("BASE","http://127.0.0.1:8000")
async def main():
    web={"Authorization":"Bearer "+httpx.post(B+"/api/register",json=dict(name="a"+uuid.uuid4().hex,password="password1",diet="nonveg")).json()["token"]}
    tok=httpx.get(B+"/api/mcp-token",headers=web).json()["mcp_token"]
    async with streamablehttp_client(B+"/mcp",headers={"Authorization":"Bearer "+tok}) as (r,w,_):
        async with ClientSession(r,w) as s:
            await s.initialize(); tools=(await s.list_tools()).tools
            assert len(tools)==12 and all(t.outputSchema for t in tools)
            used=set()
            async def call(n,**a):
                x=await s.call_tool(n,a); assert not x.isError,(n,x.content); used.add(n)
                v=x.structuredContent; return v.get("result",v)
            await call("get_profile"); await call("update_preferences",max_total=0); await call("search_restaurants")
            d=(await call("search_dishes"))[0]; await call("get_menu",restaurant_id=d["restaurant_id"])
            await call("add_to_cart",dish_id=d["id"]); await call("view_cart"); await call("clear_cart")
            for final in("track_order","cancel_order"):
                await call("add_to_cart",dish_id=d["id"]); p=await call("prepare_order")
                httpx.post(B+"/api/approve",headers=web,json={"token":p["confirmation_token"]}).raise_for_status()
                o=await call("place_order",confirmation_token=p["confirmation_token"],user_confirmed=True); await call(final,order_id=o["order_id"])
            print("tools called",len(used),"/ 12, all with output schemas")
asyncio.run(main())
