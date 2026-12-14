"""REST Discord v10. Destino fixo, sem URLs fornecidas por ferramentas."""
from datetime import datetime, timezone
import re
import secrets
import httpx
from config import Config, GUILD_ID, APPLICATION_ID, snowflake

API = "https://discord.com/api/v10"
TEXT_TYPES = {0, 5}  # texto e anúncios; threads/DMs excluídos

class DiscordError(RuntimeError):
    pass

class Discord:
    def __init__(self, config: Config, transport=None):
        self.cfg = config
        self.transport = transport
        self.guild = f"/guilds/{GUILD_ID}"

    async def request(self, method, path, *, params=None, payload=None):
        try:
            async with httpx.AsyncClient(base_url=API, headers={
                "Authorization": f"Bot {self.cfg.bot_token}",
                "User-Agent": "SociedadeEntrelinhasMCP/1.0",
            }, timeout=15, follow_redirects=False, transport=self.transport) as client:
                response = await client.request(method, path, params=params, json=payload)
        except httpx.HTTPError:
            raise DiscordError("Falha de comunicação. Não repita automaticamente uma escrita; confira o Discord.") from None
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
        
            try:
                data = response.json()
                retry_after = data.get("retry_after", retry_after)
            except (ValueError, AttributeError):
                pass
        
            raise DiscordError(
                f"Limite de requisições do Discord. "
                f"Tempo de espera informado: {retry_after or 'indisponível'} segundos."
            )
        if response.status_code in (401, 403):
            raise DiscordError("Discord recusou a autenticação ou a permissão do bot.")
        if response.status_code == 404:
            raise DiscordError("Recurso do Discord não encontrado ou inacessível.")
        if not 200 <= response.status_code < 300:
            raise DiscordError(f"Discord retornou HTTP {response.status_code}.")
        if response.status_code == 204:
            return None
        try:
            return response.json()
        except ValueError:
            raise DiscordError("Resposta JSON inválida do Discord.") from None

    async def verify_bot(self):
        data = await self.request("GET", "/users/@me")
        if data.get("id") != APPLICATION_ID or data.get("bot") is not True:
            raise DiscordError("O token não pertence ao bot configurado.")
        return {"id": data["id"], "username": data.get("username")}

    async def server_info(self):
        data = await self.request("GET", self.guild)
        if data.get("id") != GUILD_ID:
            raise DiscordError("Servidor inesperado.")
        return {k: data.get(k) for k in ("id","name","description")}

    async def channels(self):
        # Metadados somente; conteúdo exige allowlist explícita.
        data = await self.request("GET", self.guild + "/channels")
        return [{"id": c["id"], "name": c.get("name"), "type": c.get("type"),
                 "parent_id": c.get("parent_id"), "read_enabled": c["id"] in self.cfg.allowed_channels,
                 "write_enabled": self.cfg.allow_send and c["id"] in self.cfg.write_channels}
                for c in data if c.get("guild_id") == GUILD_ID]

    async def checked_channel(self, channel_id, *, write=False, category=False):
        channel_id = snowflake(channel_id)
        if not category and channel_id not in (self.cfg.write_channels if write else self.cfg.allowed_channels):
            raise DiscordError("Canal não autorizado na configuração privada.")
        c = await self.request("GET", f"/channels/{channel_id}")
        if c.get("id") != channel_id or c.get("guild_id") != GUILD_ID:
            raise DiscordError("Canal fora do servidor autorizado.")
        if c.get("type") not in ({4} if category else TEXT_TYPES):
            raise DiscordError("Tipo de canal não autorizado.")
        return c

    async def messages(self, channel_id, limit=20, before=None):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit deve estar entre 1 e 100.")
        await self.checked_channel(channel_id)
        params = {"limit":limit}
        if before is not None:
            params["before"] = snowflake(before)
        data = await self.request("GET", f"/channels/{channel_id}/messages", params=params)
        return [{"id": m.get("id"), "timestamp": m.get("timestamp"),
                 "author": m.get("author", {}).get("username"), "bot": m.get("author", {}).get("bot", False),
                 "content": m.get("content", ""), "attachment_count": len(m.get("attachments", []))}
                for m in data if m.get("channel_id") == channel_id]

    async def send_message(self, channel_id, content, confirm=False):
        if not self.cfg.allow_send or confirm is not True:
            raise DiscordError("Envio desabilitado ou não confirmado.")
        if not isinstance(content, str) or not content.strip() or len(content.encode("utf-16-le")) // 2 > 2000:
            raise ValueError("Mensagem deve ter de 1 a 2000 unidades UTF-16.")
        await self.checked_channel(channel_id, write=True)
        data = await self.request("POST", f"/channels/{channel_id}/messages", payload={
            "content": content, "allowed_mentions": {"parse": [], "replied_user": False},
            "nonce": secrets.token_hex(12), "enforce_nonce": True,
        })
        return {"id":data["id"], "channel_id":channel_id,
                "url":f"https://discord.com/channels/{GUILD_ID}/{channel_id}/{data['id']}"}

    async def roles(self):
        return [{"id": r["id"], "name": r.get("name"), "managed": r.get("managed")}
                for r in await self.request("GET", self.guild+"/roles")]

    async def events(self):
        return [{k:e.get(k) for k in ("id","name","description","scheduled_start_time","scheduled_end_time","status","channel_id")}
                for e in await self.request("GET",self.guild+"/scheduled-events") if e.get("guild_id") == GUILD_ID]

    def require_admin(self, confirm):
        if not self.cfg.allow_admin or confirm is not True:
            raise DiscordError("Ação administrativa desabilitada ou não confirmada.")

    async def create_channel(self, name, topic="", confirm=False):
        self.require_admin(confirm)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", name):
            raise ValueError("Nome: 1 a 80 caracteres, minúsculas, números e hífen.")
        if len(topic) > 1024:
            raise ValueError("Tópico excede 1024 caracteres.")
        await self.checked_channel(self.cfg.allowed_category, category=True)
        c = await self.request("POST", self.guild+"/channels", payload={
            "name":name, "type":0, "parent_id": self.cfg.allowed_category, "topic":topic})
        return {"id":c["id"],"name":c.get("name"),"note":"Novo canal não habilitado para mensagens até atualização da allowlist."}

    async def create_event(self, name, start, end, location, description="", confirm=False):
        self.require_admin(confirm)
        def date(s):
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if d.tzinfo is None or d.utcoffset() is None:
                raise ValueError("Inclua fuso horário ISO 8601.")
            return d.astimezone(timezone.utc)
        a,b = date(start),date(end)
        if a <= datetime.now(timezone.utc) or b <= a:
            raise ValueError("Evento deve começar no futuro e terminar depois do início.")
        if not (1 <= len(name.strip()) <= 100 and 1 <= len(location.strip()) <= 100 and len(description) <= 1000):
            raise ValueError("Nome/local: 1–100 caracteres; descrição: até 1000.")
        e = await self.request("POST",self.guild+"/scheduled-events",payload={
            "name":name,"description":description,"privacy_level":2,"entity_type":3,
            "entity_metadata":{"location":location},"scheduled_start_time":a.isoformat(),
            "scheduled_end_time":b.isoformat(),"channel_id":None})
        return {"id":e["id"],"name":e.get("name"),"url":f"https://discord.com/events/{GUILD_ID}/{e['id']}"}
