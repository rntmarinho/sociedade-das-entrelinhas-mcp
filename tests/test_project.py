import dataclasses
import time
import unittest
from datetime import datetime, timedelta, timezone
import json
import httpx
from starlette.testclient import TestClient
from config import Config, GUILD_ID, APPLICATION_ID
from auth import IntrospectionVerifier
from discord_api import Discord, DiscordError
from server import build_app

CH="1582103531559714950"
OTHER="1582103531559714951"
CAT="1582103531559714952"
MSG="1582103531559714953"
KEY="test-key-only-"+"x"*32
CFG=Config(bot_token="fake-test-token",mcp_key=KEY,allowed_channels=frozenset({CH}),
           write_channels=frozenset({CH}),allow_send=True,allow_admin=True,allowed_category=CAT)

class FakeDiscord:
    def __init__(self):
        self.calls=[]
        self.foreign=False
        self.wrong_bot=False
        self.status=200
        self.transport=httpx.MockTransport(self.handle)
    def handle(self,r):
        assert r.url.host=="discord.com"
        assert r.headers["Authorization"]=="Bot fake-test-token"
        path=r.url.path
        assert path.startswith("/api/v10/")
        path=path.removeprefix("/api/v10")
        body=json.loads(r.content) if r.content else None
        self.calls.append((r.method,path,body))
        if self.status!=200:
            return httpx.Response(self.status,json={"message":"fake"})
        if path=="/users/@me":
            data={"id": OTHER if self.wrong_bot else APPLICATION_ID, "bot":True,"username":"bot"}
        elif path==f"/guilds/{GUILD_ID}":
            data={"id":GUILD_ID,"name":"Sociedade"}
        elif path==f"/channels/{CH}":
            data={"id":CH,"guild_id":OTHER if self.foreign else GUILD_ID,"type":0}
        elif path==f"/channels/{CAT}":
            data={"id":CAT,"guild_id":GUILD_ID,"type":4}
        elif path==f"/channels/{CH}/messages":
            if r.method=="POST":
                data={"id":MSG}
            else:
                data=[{"id":MSG,"channel_id":CH,"author":{"username":"Leitora"},"content":"Olá","attachments":[{"url":"private"}]}]
        elif path==f"/guilds/{GUILD_ID}/channels":
            data={"id":CH,"name":"leitura"} if r.method=="POST" else [{"id":CH,"guild_id":GUILD_ID,"name":"leitura","type":0}]
        elif path==f"/guilds/{GUILD_ID}/roles":
            data=[{"id":OTHER,"name":"Leitores"}]
        elif path==f"/guilds/{GUILD_ID}/scheduled-events":
            data={"id":MSG,"name":"Clube"} if r.method=="POST" else [{"id":MSG,"guild_id":GUILD_ID,"name":"Clube"}]
        else:
            raise AssertionError(path)
        return httpx.Response(200,json=data)

class ConfigTests(unittest.TestCase):
    def test_no_secret(self):
        with self.assertRaises(ValueError):
            Config.from_env({})
    def test_other_guild(self):
        with self.assertRaises(ValueError):
            Config.from_env({"DISCORD_GUILD_ID":OTHER})
    def test_write_subset(self):
        with self.assertRaises(ValueError):
            Config.from_env({"WRITE_CHANNEL_IDS":CH})
    def test_short_key(self):
        with self.assertRaises(ValueError):
            Config.from_env({"DISCORD_BOT_TOKEN":"fake","MCP_API_KEY":"short"})
    def test_defaults(self):
        c=Config.from_env({"DISCORD_BOT_TOKEN":"fake","MCP_API_KEY":KEY})
        self.assertFalse(c.allow_send)
        self.assertFalse(c.allow_admin)
        self.assertEqual(c.allowed_channels,frozenset())
        self.assertNotIn(KEY,repr(c))

class DiscordTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.fake=FakeDiscord()
        self.discord=Discord(CFG,self.fake.transport)
    async def test_identity(self):
        self.assertEqual((await self.discord.verify_bot())["id"],APPLICATION_ID)
        self.fake.wrong_bot=True
        with self.assertRaises(DiscordError):
            await self.discord.verify_bot()
    async def test_list(self):
        self.assertEqual((await self.discord.server_info())["id"],GUILD_ID)
        self.assertTrue((await self.discord.channels())[0]["read_enabled"])
        self.assertEqual((await self.discord.roles())[0]["name"],"Leitores")
        self.assertEqual((await self.discord.events())[0]["name"],"Clube")
    async def test_read(self):
        m=await self.discord.messages(CH)
        self.assertEqual(m[0]["content"],"Olá")
        self.assertNotIn("attachments",m[0])
    async def test_unlisted(self):
        with self.assertRaises(DiscordError):
            await self.discord.messages(OTHER)
        self.assertEqual(self.fake.calls,[])
    async def test_cross_guild(self):
        self.fake.foreign=True
        with self.assertRaises(DiscordError):
            await self.discord.send_message(CH,"teste",True)
        self.assertEqual(len(self.fake.calls),1)
    async def test_injection_id(self):
        with self.assertRaises(ValueError):
            await self.discord.messages("../users/@me")
    async def test_confirm_and_mentions(self):
        with self.assertRaises(DiscordError):
            await self.discord.send_message(CH,"@everyone")
        self.assertEqual(self.fake.calls,[])
        await self.discord.send_message(CH,"@everyone",True)
        self.assertEqual(self.fake.calls[-1][2]["allowed_mentions"]["parse"],[])
        self.assertTrue(self.fake.calls[-1][2]["enforce_nonce"])
    async def test_disabled_send(self):
        d=Discord(dataclasses.replace(CFG,allow_send=False),self.fake.transport)
        with self.assertRaises(DiscordError):
            await d.send_message(CH,"teste",True)
        self.assertEqual(self.fake.calls,[])
    async def test_limits(self):
        with self.assertRaises(ValueError):
            await self.discord.messages(CH,101)
        with self.assertRaises(ValueError):
            await self.discord.send_message(CH,"x"*2001,True)
    async def test_rate_limit_no_retry(self):
        self.fake.status=429
        with self.assertRaises(DiscordError):
            await self.discord.messages(CH)
        self.assertEqual(len(self.fake.calls),1)
    async def test_admin(self):
        with self.assertRaises(DiscordError):
            await self.discord.create_channel("leituras")
        await self.discord.create_channel("leituras",confirm=True)
        self.assertEqual(self.fake.calls[-1][2]["parent_id"],CAT)
    async def test_admin_off(self):
        d=Discord(dataclasses.replace(CFG,allow_admin=False),self.fake.transport)
        with self.assertRaises(DiscordError):
            await d.create_channel("leituras",confirm=True)
    async def test_event(self):
        start=datetime.now(timezone.utc)+timedelta(days=1)
        end=start+timedelta(hours=1)
        await self.discord.create_event("Clube",start.isoformat(),end.isoformat(),"Discord",confirm=True)
        self.assertEqual(self.fake.calls[-1][2]["entity_type"],3)
        with self.assertRaises(ValueError):
            await self.discord.create_event("Clube",end.isoformat(),start.isoformat(),"Discord",confirm=True)

class OAuthTests(unittest.IsolatedAsyncioTestCase):
    async def test_introspection(self):
        cfg=dataclasses.replace(CFG,auth_mode="oauth",public_url="https://mcp.example.com",
            oauth_issuer="https://auth.example.com",oauth_introspection_url="https://auth.example.com/introspect",
            oauth_owner_sub="owner",oauth_client_id="test",oauth_client_secret="test-secret")
        valid={"active":True,"sub":"owner","aud":cfg.public_url+"/mcp","exp":int(time.time())+60,"scope":"discord.mcp"}
        for changes, expected in [({},True),({"active":False},False),({"sub":"other"},False),
                                    ({"aud":"wrong"},False),({"exp":0},False),({"scope":"wrong"},False)]:
            payload=valid|changes
            v=IntrospectionVerifier(cfg,httpx.MockTransport(lambda r:httpx.Response(200,json=payload)))
            self.assertEqual(await v.verify_token("fake-token") is not None,expected)
    async def test_provider_error(self):
        cfg=dataclasses.replace(CFG,oauth_introspection_url="https://auth.example.com/introspect")
        v=IntrospectionVerifier(cfg,httpx.MockTransport(lambda r:httpx.Response(503)))
        self.assertIsNone(await v.verify_token("fake"))

class MCPTests(unittest.TestCase):
    def setUp(self):
        self.fake=FakeDiscord()
        self.client=TestClient(build_app(CFG,self.fake.transport),base_url="http://localhost:8000")
        self.client.__enter__()
        self.addCleanup(self.client.__exit__,None,None,None)
        self.headers={"Authorization":"Bearer "+KEY,"Accept":"application/json, text/event-stream"}
    def rpc(self,method,params=None):
        r=self.client.post("/mcp",headers=self.headers,json={"jsonrpc":"2.0","id":1,"method":method,"params":params or {}})
        self.assertEqual(r.status_code,200,r.text)
        return r.json()
    def test_auth(self):
        self.assertEqual(self.client.get("/health").status_code,200)
        self.assertEqual(self.client.post("/mcp",json={}).status_code,401)
        self.assertEqual(self.client.post("/mcp",headers={"Authorization":"Bearer errado"},json={}).status_code,401)
    def test_initialize_and_list(self):
        result=self.rpc("initialize",{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"test","version":"1"}})
        self.assertIn("serverInfo",result["result"])
        result=self.rpc("tools/list")
        self.assertEqual(len(result["result"]["tools"]),16)
    def test_call(self):
        r=self.rpc("tools/call",{"name":"get_server_info","arguments":{}})
        self.assertFalse(r["result"]["isError"])
        self.assertIn(GUILD_ID,json.dumps(r))
        data=r["result"].get("structuredContent") or json.loads(r["result"]["content"][0]["text"])
        self.assertEqual(data["server"]["id"],GUILD_ID)
        self.assertEqual(data["bot"]["id"],APPLICATION_ID)
    def test_wrong_bot_rejected(self):
        self.fake.wrong_bot=True
        r=self.rpc("tools/call",{"name":"list_channels","arguments":{}})
        self.assertTrue(r["result"]["isError"])
        self.assertEqual(len(self.fake.calls),1)
    def test_origin_rejected(self):
        r=self.client.post("/mcp",headers=self.headers|{"Origin":"https://evil.example"},json={})
        self.assertEqual(r.status_code,403)

class OAuthHTTPTests(unittest.TestCase):
    def test_metadata_and_unauthorized(self):
        cfg=dataclasses.replace(CFG,auth_mode="oauth",public_url="https://mcp.example.com",
          oauth_issuer="https://auth.example.com",oauth_introspection_url="https://auth.example.com/introspect",
          oauth_owner_sub="owner",oauth_client_id="test",oauth_client_secret="test-secret")
        with TestClient(build_app(cfg,FakeDiscord().transport),base_url=cfg.public_url) as client:
            r=client.get("/.well-known/oauth-protected-resource/mcp")
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["resource"],cfg.public_url+"/mcp")
            self.assertEqual(client.post("/mcp",json={}).status_code,401)
    def test_oauth_authenticated_and_wrong_owner(self):
        cfg=dataclasses.replace(CFG,auth_mode="oauth",public_url="https://mcp.example.com",
          oauth_issuer="https://auth.example.com",oauth_introspection_url="https://auth.example.com/introspect",
          oauth_owner_sub="owner",oauth_client_id="test",oauth_client_secret="test-secret")
        for owner,expected in [("owner",200),("other",401)]:
            transport=httpx.MockTransport(lambda req:httpx.Response(200,json={
                "active":True,"sub":owner,"aud":cfg.public_url+"/mcp",
                "exp":int(time.time())+60,"scope":"discord.mcp"}))
            with TestClient(build_app(cfg,FakeDiscord().transport,transport),base_url=cfg.public_url) as client:
                r=client.post("/mcp",headers={"Authorization":"Bearer sample","Accept":"application/json, text/event-stream"},
                  json={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}})
                self.assertEqual(r.status_code,expected,r.text)
