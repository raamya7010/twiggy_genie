"""Live server check: register, MCP cart -> prepare -> place -> track."""
import asyncio,json,os,uuid
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
import httpx
async def main():
    B="http://127.0.0.1:8000"
    web={"Authorization":"Bearer "+httpx.post(B+"/api/register",json=dict(name="s"+uuid.uuid4().hex,password="password1",diet="nonveg")).json()["token"]}
    tok=httpx.get(B+"/api/mcp-token",headers=web).json()["mcp_token"]; os.getenv("SHOW_TOKEN") and print("MCP_TOKEN",tok)
    async with streamablehttp_client(B+"/mcp",headers={"Authorization":"Bearer "+tok}) as (r,w,_):
        async with ClientSession(r,w) as s:
            await s.initialize()
            async def call(n,**a):
                x=await s.call_tool(n,a); assert not x.isError,x.content
                v=x.structuredContent; return v.get("result",v)
            d=(await call("search_dishes"))[0]; await call("add_to_cart",dish_id=d["id"])
            p=await call("prepare_order"); x=await s.call_tool("place_order",dict(confirmation_token=p["confirmation_token"],user_confirmed=True)); assert x.isError
            httpx.post(B+"/api/approve",headers=web,json={"token":p["confirmation_token"]}).raise_for_status(); o=await call("place_order",confirmation_token=p["confirmation_token"],user_confirmed=True)
            print("tools",len((await s.list_tools()).tools),"order",(await call("track_order",order_id=o["order_id"]))["status"])
asyncio.run(main())
