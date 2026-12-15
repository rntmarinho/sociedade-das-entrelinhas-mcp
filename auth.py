"""Autenticação: chave de alta entropia (teste/cliente próprio) ou OAuth externo."""
import hmac
import time
import httpx
from starlette.responses import JSONResponse
from mcp.server.auth.provider import AccessToken

class BearerGate:
    def __init__(self, app, key):
        self.app = app
        self.key = key.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not (scope["path"] == "/health" and scope["method"] == "GET"):
            headers = [v for k,v in scope["headers"] if k == b"authorization"]
            if len(headers) != 1 or not hmac.compare_digest(headers[0], b"Bearer " + self.key):
                await JSONResponse({"error":"unauthorized"}, status_code=401,
                                   headers={"WWW-Authenticate":"Bearer","Cache-Control":"no-store"})(scope,receive,send)
                return
        await self.app(scope,receive,send)

class IntrospectionVerifier:
    """Verifica token de acesso junto a um provedor OAuth confiável (RFC 7662).
    Exige subject proprietário, escopo, expiração e audience exata do MCP.
    """
    def __init__(self, cfg, transport=None):
        self.cfg = cfg
        self.transport = transport

    async def verify_token(self, token):
        if not token or len(token) > 16384:
            return None
        try:
            async with httpx.AsyncClient(timeout=8, follow_redirects=False, transport=self.transport) as client:
                r = await client.post(self.cfg.oauth_introspection_url,
                    auth=(self.cfg.oauth_client_id, self.cfg.oauth_client_secret),
                    data={"token":token,"token_type_hint":"access_token"})
                if r.status_code != 200:
                    return None
                d = r.json()
            if not isinstance(d, dict) or d.get("active") is not True or d.get("sub") != self.cfg.oauth_owner_sub:
                return None
            if "iss" in d and str(d["iss"]).rstrip("/") != self.cfg.oauth_issuer.rstrip("/"):
                return None
            if "token_type" in d and str(d["token_type"]).lower() != "bearer":
                return None
            aud = d.get("aud")
            expected = self.cfg.public_url + "/mcp"
            if isinstance(aud, str):
                aud = [aud]
            if not isinstance(aud, list) or expected not in aud:
                return None
            scope = d.get("scope", "")
            expires = d.get("exp")
            if not isinstance(scope,str) or self.cfg.oauth_scope not in scope.split():
                return None
            if isinstance(expires,bool) or not isinstance(expires,int) or expires <= time.time():
                return None
            return AccessToken(token=token, client_id=str(d.get("client_id") or self.cfg.oauth_client_id),
                scopes=scope.split(), expires_at=expires, resource=expected, subject=d["sub"])
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            return None

class WorkOSVerifier:
    """Valida JWT Connect do AuthKit pelo JWKS oficial, sem segredos do provedor."""
    def __init__(self, cfg, transport=None):
        import asyncio
        self.cfg = cfg
        self.transport = transport
        self.keys = {}
        self.fetched = float("-inf")
        self.lock = asyncio.Lock()
        self.jwks_url = cfg.oauth_issuer + "/oauth2/jwks"

    async def signing_key(self, kid):
        import jwt
        # O cache e o intervalo mínimo impedem que kids falsos provoquem
        # uma requisição ao provedor para cada tentativa de acesso.
        async with self.lock:
            now = time.monotonic()
            age = now - self.fetched
            if kid in self.keys and age < 300:
                return self.keys[kid]
            if age < 60:
                return None
            self.fetched = now
            self.keys = {}
            async with httpx.AsyncClient(timeout=8, follow_redirects=False, transport=self.transport) as client:
                response = await client.get(self.jwks_url)
                response.raise_for_status()
                items = response.json()["keys"]
            if not isinstance(items, list) or len(items) > 100:
                return None
            for entry in items:
                if not isinstance(entry, dict) or entry.get("kty") != "RSA":
                    continue
                if entry.get("alg", "RS256") != "RS256" or entry.get("use", "sig") != "sig":
                    continue
                if not isinstance(entry.get("kid"), str):
                    continue
                try:
                    self.keys[entry["kid"]] = jwt.PyJWK.from_dict(entry, algorithm="RS256").key
                except (jwt.PyJWTError, ValueError, TypeError):
                    continue
            return self.keys.get(kid)

    async def verify_token(self, token):
        import jwt
        if not isinstance(token, str) or not token or len(token) > 16384:
            return None
        try:
            # Cabeçalho não verificado só seleciona uma chave do domínio fixo.
            # Não usa jku, x5u nem jwk fornecidos pelo token.
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if header.get("alg") != "RS256" or not isinstance(kid, str) or not 1 <= len(kid) <= 256:
                return None
            if header.get("typ") not in (None, "at+jwt", "JWT"):
                return None
            key = await self.signing_key(kid)
            if key is None:
                return None
            expected = self.cfg.public_url + "/mcp"
            claims = jwt.decode(token, key, algorithms=["RS256"], issuer=self.cfg.oauth_issuer,
                audience=expected, options={"require":["iss","aud","sub","exp","iat","client_id","scope","sid"]})
            if claims.get("sub") != self.cfg.oauth_owner_sub or claims.get("sub_profile") == "ai_agent":
                return None
            if not isinstance(claims["scope"], str) or self.cfg.oauth_scope not in claims["scope"].split():
                return None
            if not all(isinstance(claims[k],str) and claims[k] for k in ("client_id","sid")):
                return None
            if isinstance(claims["exp"], bool) or not isinstance(claims["exp"], int):
                return None
            return AccessToken(token=token, client_id=claims["client_id"], scopes=claims["scope"].split(),
                expires_at=claims["exp"], resource=expected, subject=claims["sub"])
        except (jwt.PyJWTError, httpx.HTTPError, ValueError, TypeError, KeyError, OverflowError):
            return None
