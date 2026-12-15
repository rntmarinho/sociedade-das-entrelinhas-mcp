"""Configuração validada; nenhum segredo em código ou logs."""
from dataclasses import dataclass, field
import os
import re
from urllib.parse import urlsplit

APPLICATION_ID = "1582112694641893458"
GUILD_ID = "1582103531559714949"

def snowflake(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{17,20}", value):
        raise ValueError("ID Discord inválido.")
    return value

def ids(value: str) -> frozenset[str]:
    return frozenset(snowflake(item.strip()) for item in value.split(",") if item.strip())

def flag(env, key):
    value = env.get(key, "false").strip().lower()
    if value not in {"true", "false"}:
        raise ValueError(f"{key}: use true ou false.")
    return value == "true"

def https_url(value: str) -> str:
    u = urlsplit(value)
    if u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment:
        raise ValueError("URL HTTPS sem credenciais, query ou fragmento obrigatória.")
    return value

@dataclass(frozen=True)
class Config:
    bot_token: str = field(repr=False)
    auth_mode: str = "bearer"
    mcp_key: str = field(default="", repr=False)
    public_url: str = "http://localhost:8000"
    allowed_channels: frozenset[str] = frozenset()
    write_channels: frozenset[str] = frozenset()
    allow_send: bool = False
    allow_admin: bool = False
    allowed_category: str = ""
    allow_channel_admin: bool = False
    allow_role_admin: bool = False
    allow_pin: bool = False
    allow_polls: bool = False
    admin_channels: frozenset[str] = frozenset()
    admin_categories: frozenset[str] = frozenset()
    admin_roles: frozenset[str] = frozenset()
    oauth_issuer: str = ""
    oauth_introspection_url: str = ""
    oauth_client_id: str = ""
    oauth_client_secret: str = field(default="", repr=False)
    oauth_owner_sub: str = ""
    oauth_scope: str = "discord.mcp"

    @classmethod
    def from_env(cls, env=None):
        e = os.environ if env is None else env
        def required(k):
            v = e.get(k, "").strip()
            if not v:
                raise ValueError(f"Variável obrigatória ausente: {k}")
            return v
        if e.get("DISCORD_APPLICATION_ID", APPLICATION_ID) != APPLICATION_ID or e.get("DISCORD_GUILD_ID", GUILD_ID) != GUILD_ID:
            raise ValueError("Este projeto está vinculado exclusivamente ao servidor e bot definidos.")
        mode = e.get("AUTH_MODE", "bearer")
        if mode not in {"bearer", "oauth", "workos"}:
            raise ValueError("AUTH_MODE inválido.")
        public = (e.get("PUBLIC_URL") or e.get("RENDER_EXTERNAL_URL") or "http://localhost:8000").rstrip("/")
        url = urlsplit(public)
        if url.path or url.query or url.fragment or url.username or url.password:
            raise ValueError("PUBLIC_URL deve ser a origem, sem caminho.")
        if public not in {"http://localhost:8000", "http://127.0.0.1:8000"}:
            https_url(public)
        if e.get("RENDER") == "true" and url.scheme != "https":
            raise ValueError("Configure PUBLIC_URL HTTPS no Render.")
        read = ids(e.get("ALLOWED_CHANNEL_IDS", ""))
        write = ids(e.get("WRITE_CHANNEL_IDS", ""))
        if not write.issubset(read):
            raise ValueError("WRITE_CHANNEL_IDS deve ser subconjunto de ALLOWED_CHANNEL_IDS.")
        admin = flag(e, "ENABLE_ADMIN")
        cat = e.get("ADMIN_CATEGORY_ID", "").strip()
        if cat:
            snowflake(cat)
        if admin and not cat:
            raise ValueError("ADMIN_CATEGORY_ID é obrigatório para criação de canais.")
        base = dict(bot_token=required("DISCORD_BOT_TOKEN"), auth_mode=mode, public_url=public,
                    allowed_channels=read, write_channels=write, allow_send=flag(e,"ENABLE_SEND"),
                    allow_admin=admin, allowed_category=cat,
                    allow_channel_admin=flag(e,"ENABLE_CHANNEL_ADMIN"),
                    allow_role_admin=flag(e,"ENABLE_ROLE_ADMIN"),
                    allow_pin=flag(e,"ENABLE_PIN"),
                    allow_polls=flag(e,"ENABLE_POLLS"),
                    admin_channels=ids(e.get("ADMIN_CHANNEL_IDS","")),
                    admin_categories=ids(e.get("ADMIN_CATEGORY_IDS","")),
                    admin_roles=ids(e.get("ADMIN_ROLE_IDS","")))
        if mode == "bearer":
            key = required("MCP_API_KEY")
            if len(key) < 32:
                raise ValueError("MCP_API_KEY deve ter pelo menos 32 caracteres aleatórios.")
            return cls(**base, mcp_key=key)
        if url.scheme != "https":
            raise ValueError("OAuth exige PUBLIC_URL HTTPS.")
        if mode == "workos":
            issuer = https_url(required("OAUTH_ISSUER")).rstrip("/")
            u = urlsplit(issuer)
            if u.path or u.port is not None or not u.hostname.endswith(".authkit.app"):
                raise ValueError("OAUTH_ISSUER deve ser o domínio HTTPS AuthKit, sem caminho.")
            owner = required("OAUTH_OWNER_SUB")
            if not re.fullmatch(r"user_[A-Za-z0-9]+", owner):
                raise ValueError("OAUTH_OWNER_SUB deve ser um ID de usuário WorkOS.")
            scope = e.get("OAUTH_SCOPE", "discord-mcp").strip()
            if not re.fullmatch(r"[A-Za-z0-9:._-]+", scope):
                raise ValueError("OAUTH_SCOPE inválido.")
            return cls(**base, oauth_issuer=issuer, oauth_owner_sub=owner, oauth_scope=scope)
        return cls(**base, oauth_issuer=https_url(required("OAUTH_ISSUER")),
                   oauth_introspection_url=https_url(required("OAUTH_INTROSPECTION_URL")),
                   oauth_client_id=required("OAUTH_INTROSPECTION_CLIENT_ID"),
                   oauth_client_secret=required("OAUTH_INTROSPECTION_CLIENT_SECRET"),
                   oauth_owner_sub=required("OAUTH_OWNER_SUB"),
                   oauth_scope=e.get("OAUTH_SCOPE", "discord.mcp"))
