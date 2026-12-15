import dataclasses
import json
import unittest
import httpx
from config import Config, GUILD_ID, APPLICATION_ID
from discord_api import DiscordError
from admin_api import DiscordAdmin

CH="1582103533212278799"
CAT="1582103533212278798"
DEST="1582103533212278802"
VOICE="1582103533212278803"
ROLE="1582103533212278890"
MSG="1582103533212278891"
FOREIGN="1582103533212278892"
NEW="1582103533212278893"

CFG=Config(bot_token="fake",mcp_key="x"*32,allow_admin=True,allowed_category=CAT,
    allow_channel_admin=True,allow_role_admin=True,allow_pin=True,allow_polls=True,allow_send=True,
    allowed_channels=frozenset({CH}),write_channels=frozenset({CH}),
    admin_channels=frozenset({CH,VOICE}),admin_categories=frozenset({DEST}),
    admin_roles=frozenset({ROLE,GUILD_ID}))

class Fake:
    def __init__(self):
        self.calls=[]
        self.foreign=False
        self.managed=False
        self.permissions="0"
        self.status=None
        self.transport=httpx.MockTransport(self.handle)

    def handle(self,r):
        assert r.url.host=="discord.com" and r.url.path.startswith("/api/v10/")
        assert r.headers["Authorization"]=="Bot fake"
        path=r.url.path.removeprefix("/api/v10")
        body=json.loads(r.content) if r.content else None
        self.calls.append((r.method,path,body))
        if self.status:
            return httpx.Response(self.status,json={"message":"simulado"})
        if r.method=="GET" and path=="/users/@me":
            return httpx.Response(200,json={"id":APPLICATION_ID,"bot":True})
        if r.method=="GET" and path.startswith("/channels/") and path.count("/")==2:
            id=path.split("/")[-1]
            return httpx.Response(200,json={"id":id,"guild_id":FOREIGN if self.foreign else GUILD_ID,
                "type":4 if id in {CAT,DEST} else 2 if id==VOICE else 0,"parent_id":CAT})
        if r.method=="GET" and path==f"/channels/{CH}/messages/{MSG}":
            return httpx.Response(200,json={"id":MSG,"channel_id":CH})
        if r.method=="GET" and path==f"/guilds/{GUILD_ID}/roles":
            return httpx.Response(200,json=[{"id":ROLE,"managed":self.managed,"permissions":self.permissions}])
        if r.method=="PATCH" and path==f"/guilds/{GUILD_ID}/channels":
            return httpx.Response(204)
        if r.method=="PUT" and path.endswith("/messages/pins/"+MSG):
            return httpx.Response(204)
        if r.method=="PATCH" and path.startswith("/channels/"):
            return httpx.Response(200,json={"id":CH,**body})
        if r.method=="PATCH" and path.startswith(f"/guilds/{GUILD_ID}/roles/"):
            return httpx.Response(200,json={"id":ROLE,**body})
        if r.method=="POST" and path.startswith(f"/guilds/{GUILD_ID}/"):
            return httpx.Response(200,json={"id":NEW,**body})
        if r.method=="POST" and path==f"/channels/{CH}/messages":
            return httpx.Response(200,json={"id":MSG})
        raise AssertionError((r.method,path))

class AdminTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.f=Fake()
        self.d=DiscordAdmin(CFG,self.f.transport)
    def last(self):
        return self.f.calls[-1]
    async def test_create_category(self):
        r=await self.d.create_category("📚 Clube do livro",True)
        self.assertEqual(r["id"],NEW)
        self.assertEqual(self.last(),("POST",f"/guilds/{GUILD_ID}/channels",{"name":"📚 Clube do livro","type":4}))
    async def test_no_confirmation(self):
        for method,args in [(self.d.create_category,("Teste",)),(self.d.move_channel,(CH,DEST)),
            (self.d.edit_channel,(CH,)),(self.d.create_voice_channel,("Sala",DEST)),(self.d.create_role,("Leitor",)),
            (self.d.edit_role,(ROLE,)),(self.d.pin_message,(CH,MSG)),(self.d.create_poll,(CH,"Livro?",["A","B"]))]:
            with self.subTest(method=method.__name__):
                with self.assertRaises(DiscordError): await method(*args)
        self.assertEqual(self.f.calls,[])
    async def test_feature_flags(self):
        for field, method,args in [("allow_channel_admin","create_category",("Teste",)),
            ("allow_role_admin","create_role",("Leitor",)),("allow_pin","pin_message",(CH,MSG)),
            ("allow_polls","create_poll",(CH,"Livro?",["A","B"]))]:
            d=DiscordAdmin(dataclasses.replace(CFG,**{field:False}),self.f.transport)
            with self.assertRaises(DiscordError): await getattr(d,method)(*args,confirm=True)
        self.assertEqual(self.f.calls,[])
    async def test_move(self):
        r=await self.d.move_channel(CH,DEST,True)
        self.assertTrue(r["changed"])
        self.assertEqual(self.last(),("PATCH",f"/guilds/{GUILD_ID}/channels",
            [{"id":CH,"parent_id":DEST,"lock_permissions":False}]))
    async def test_move_noop(self):
        r=await self.d.move_channel(CH,CAT,True)
        self.assertFalse(r["changed"])
        self.assertTrue(all(c[0]=="GET" for c in self.f.calls))
    async def test_cross_guild_blocked(self):
        self.f.foreign=True
        with self.assertRaises(DiscordError): await self.d.move_channel(CH,DEST,True)
        self.assertTrue(all(c[0]=="GET" for c in self.f.calls))
    async def test_unlisted_resources(self):
        with self.assertRaises(DiscordError): await self.d.edit_channel(FOREIGN,name="test",confirm=True)
        with self.assertRaises(DiscordError): await self.d.create_voice_channel("Sala",FOREIGN,confirm=True)
        with self.assertRaises(DiscordError): await self.d.edit_role(FOREIGN,name="test",confirm=True)
        self.assertEqual(self.f.calls,[])
    async def test_edit_channel_fields(self):
        await self.d.edit_channel(CH,name="novo-nome",topic="Descrição",confirm=True)
        self.assertEqual(self.last()[2],{"name":"novo-nome","topic":"Descrição"})
        with self.assertRaises(ValueError): await self.d.edit_channel(VOICE,topic="Não",confirm=True)
    async def test_create_text_alternate_category(self):
        await self.d.create_channel("novo-canal","",True,DEST)
        self.assertEqual(self.last()[2]["parent_id"],DEST)
    async def test_create_voice(self):
        await self.d.create_voice_channel("Sala de leitura",DEST,10,True)
        self.assertEqual(self.last()[2],{"name":"Sala de leitura","type":2,"parent_id":DEST,"user_limit":10})
        with self.assertRaises(ValueError): await self.d.create_voice_channel("Sala",DEST,100,True)
    async def test_create_role_no_privileges(self):
        await self.d.create_role("Leitores","#8E44AD",True)
        self.assertEqual(self.last()[2]["permissions"],"0")
        self.assertFalse(self.last()[2]["mentionable"])
        self.assertEqual(self.last()[2]["colors"]["primary_color"],0x8E44AD)
    async def test_edit_role_cosmetic_only(self):
        await self.d.edit_role(ROLE,name="Leitor",color="#123456",confirm=True)
        self.assertEqual(set(self.last()[2]),{"name","colors"})
    async def test_role_protected(self):
        with self.assertRaises(DiscordError): await self.d.edit_role(GUILD_ID,name="test",confirm=True)
        self.f.managed=True
        with self.assertRaises(DiscordError): await self.d.edit_role(ROLE,name="test",confirm=True)
        self.f.managed=False
        self.f.permissions="8"
        with self.assertRaises(DiscordError): await self.d.edit_role(ROLE,name="test",confirm=True)
        self.assertTrue(all(c[0]=="GET" for c in self.f.calls))
    async def test_pin(self):
        await self.d.pin_message(CH,MSG,True)
        self.assertEqual(self.last(),("PUT",f"/channels/{CH}/messages/pins/{MSG}",None))
    async def test_poll(self):
        await self.d.create_poll(CH,"Qual livro?",["Livro A","Livro B"],48,False,True)
        body=self.last()[2]
        self.assertEqual(body["poll"]["duration"],48)
        self.assertEqual(len(body["poll"]["answers"]),2)
        self.assertEqual(body["allowed_mentions"]["parse"],[])
    async def test_poll_validation_and_allowlist(self):
        for opts in [["A"],["A","a"],["A","x"*56]]:
            with self.assertRaises(ValueError): await self.d.create_poll(CH,"Qual livro?",opts,confirm=True)
        with self.assertRaises(DiscordError): await self.d.create_poll(VOICE,"Qual livro?",["A","B"],confirm=True)
        self.assertEqual(self.f.calls,[])
    async def test_no_retry_on_limit(self):
        self.f.status=429
        with self.assertRaises(DiscordError): await self.d.create_category("Teste",True)
        self.assertEqual(len(self.f.calls),1)

class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        c=Config.from_env({"DISCORD_BOT_TOKEN":"mock","MCP_API_KEY":"x"*32})
        self.assertFalse(c.allow_channel_admin or c.allow_role_admin or c.allow_pin or c.allow_polls)
        self.assertEqual(c.admin_channels,frozenset())
    def test_trim_boolean_and_ids(self):
        c=Config.from_env({"DISCORD_BOT_TOKEN":"mock","MCP_API_KEY":"x"*32,
            "ENABLE_CHANNEL_ADMIN":" true ","ADMIN_CHANNEL_IDS":CH,"ADMIN_CATEGORY_IDS":CAT})
        self.assertTrue(c.allow_channel_admin)
        self.assertEqual(c.admin_categories,frozenset({CAT}))

class MCPV2Tests(unittest.TestCase):
    def test_tool_registration_and_authenticated_call(self):
        from server import build_app
        from starlette.testclient import TestClient
        f=Fake()
        headers={"Authorization":"Bearer "+CFG.mcp_key,"Accept":"application/json, text/event-stream"}
        with TestClient(build_app(CFG,f.transport),base_url=CFG.public_url) as client:
            def rpc(method,params):
                r=client.post("/mcp",json={"jsonrpc":"2.0","id":1,"method":method,"params":params},headers=headers)
                self.assertEqual(r.status_code,200,r.text)
                return r.json()["result"]
            names={t["name"] for t in rpc("tools/list",{})["tools"]}
            self.assertEqual(len(names),16)
            self.assertTrue({"create_category","move_channel","edit_channel","create_voice_channel","create_role","edit_role","pin_message","create_poll"} <= names)
            r=rpc("tools/call",{"name":"create_category","arguments":{"name":"Clube","confirm":False}})
            self.assertTrue(r["isError"])
            self.assertTrue(all(c[0]=="GET" for c in f.calls))
            r=rpc("tools/call",{"name":"create_category","arguments":{"name":"Clube","confirm":True}})
            self.assertFalse(r["isError"])
            self.assertEqual(f.calls[-1][2],{"name":"Clube","type":4})
