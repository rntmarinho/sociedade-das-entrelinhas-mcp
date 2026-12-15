import dataclasses
import json
import time
import unittest
import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient
from auth import WorkOSVerifier
from config import Config
from server import build_app

ISSUER = "https://example.authkit.app"
OWNER = "user_TEST"
SCOPE = "discord-mcp"
PUBLIC = "https://mcp.example.com"

class WorkOSFixture:
    def __init__(self):
        self.cfg = Config.from_env({
            "DISCORD_BOT_TOKEN":"mock", "AUTH_MODE":"workos", "PUBLIC_URL":PUBLIC,
            "OAUTH_ISSUER":ISSUER,"OAUTH_OWNER_SUB":OWNER,"OAUTH_SCOPE":SCOPE})
        self.private = rsa.generate_private_key(public_exponent=65537,key_size=2048)
        self.public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.private.public_key()))
        self.public.update(kid="valid-key",alg="RS256",use="sig")
        self.calls=0
        self.transport=httpx.MockTransport(self.handle)

    def handle(self,req):
        self.calls+=1
        assert str(req.url)==ISSUER+"/oauth2/jwks"
        return httpx.Response(200,json={"keys":[self.public]})

    def token(self, **changes):
        claims={"iss":ISSUER,"aud":PUBLIC+"/mcp","sub":OWNER,"scope":SCOPE,
                "client_id":"test-client","sid":"test-consent","iat":int(time.time())-1,"exp":int(time.time())+300}
        claims.update(changes)
        return jwt.encode(claims,self.private,algorithm="RS256",headers={"kid":"valid-key","typ":"at+jwt"})

class WorkOSVerifierTests(unittest.IsolatedAsyncioTestCase):
    async def test_signed_owner_and_cache(self):
        f=WorkOSFixture()
        v=WorkOSVerifier(f.cfg,f.transport)
        for _ in range(2):
            self.assertEqual((await v.verify_token(f.token())).subject,OWNER)
        self.assertEqual(f.calls,1)

    async def test_reject_bad_claims(self):
        f=WorkOSFixture()
        v=WorkOSVerifier(f.cfg,f.transport)
        for claims in [{"sub":"user_OTHER"},{"aud":"https://wrong.example"},{"iss":"https://other.authkit.app"},
                       {"exp":int(time.time())-1},{"scope":"other"},{"sid":""},{"sub_profile":"ai_agent"},
                       {"iat":int(time.time())+1000}]:
            with self.subTest(claims=claims):
                self.assertIsNone(await v.verify_token(f.token(**claims)))

    async def test_reject_tampered_and_wrong_algorithm(self):
        f=WorkOSFixture()
        v=WorkOSVerifier(f.cfg,f.transport)
        other=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        token=f.token()
        claims=jwt.decode(token,options={"verify_signature":False})
        forged=jwt.encode(claims,other,algorithm="RS256",headers={"kid":"valid-key"})
        self.assertIsNone(await v.verify_token(forged))
        self.assertIsNone(await v.verify_token(jwt.encode(claims,"x"*32,algorithm="HS256",headers={"kid":"valid-key"})))
        self.assertIsNone(await v.verify_token("invalid"))

    async def test_jwks_failure_fails_closed(self):
        f=WorkOSFixture()
        t=httpx.MockTransport(lambda req:httpx.Response(503))
        self.assertIsNone(await WorkOSVerifier(f.cfg,t).verify_token(f.token()))

class WorkOSHTTPTests(unittest.TestCase):
    def test_http_auth_and_metadata(self):
        f=WorkOSFixture()
        with TestClient(build_app(f.cfg,oauth_transport=f.transport),base_url=PUBLIC) as client:
            md=client.get("/.well-known/oauth-protected-resource/mcp")
            self.assertEqual(md.status_code,200)
            self.assertEqual(md.json()["authorization_servers"],[ISSUER])
            self.assertEqual(client.get("/.well-known/oauth-protected-resource").json(),md.json())
            self.assertEqual(md.json()["resource"],PUBLIC+"/mcp")
            self.assertEqual(md.json()["scopes_supported"],[SCOPE])
            body={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}
            headers={"Accept":"application/json, text/event-stream"}
            self.assertEqual(client.post("/mcp",json=body,headers=headers).status_code,401)
            self.assertEqual(client.post("/mcp",json=body,headers=headers|{"Authorization":"Bearer "+f.token(sub="user_OTHER")}).status_code,401)
            r=client.post("/mcp",json=body,headers=headers|{"Authorization":"Bearer "+f.token()})
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(len(r.json()["result"]["tools"]),16)
    
    def test_invalid_missing_workos_config(self):
        with self.assertRaises(ValueError):
            Config.from_env({"DISCORD_BOT_TOKEN":"mock","AUTH_MODE":"workos","PUBLIC_URL":PUBLIC})
