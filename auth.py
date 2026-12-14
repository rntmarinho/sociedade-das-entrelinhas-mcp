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
            import logging
                logging.getLogger("uvicorn.error").warning(
                    "AUTH DEBUG: headers=%s, bearer=%s, received_length=%s, expected_length=%s",
                    len(headers),
                    bool(headers and headers[0].startswith(b"Bearer ")),
                    len(headers[0]) if headers else 0,
                    len(self.key) + 7
                )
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
