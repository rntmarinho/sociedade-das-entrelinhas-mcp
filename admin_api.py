"""V2: operações administrativas limitadas, sem alterar permissões ou excluir recursos."""
import re
import secrets
from config import GUILD_ID, snowflake
from discord_api import Discord, DiscordError, TEXT_TYPES

CHANNEL_TYPES = {0, 2, 5}

def clean_text(value, maxlen, field, *, empty=False):
    if not isinstance(value, str):
        raise ValueError(f"{field}: texto obrigatório.")
    value = value.strip()
    if (not empty and not value) or len(value.encode("utf-16-le")) // 2 > maxlen:
        raise ValueError(f"{field}: até {maxlen} caracteres, respeitando o mínimo.")
    if any(ord(c) < 32 and c not in "\n\t" for c in value):
        raise ValueError(f"{field}: caracteres de controle inválidos.")
    return value

def rgb(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[A-Fa-f0-9]{6}", value):
        raise ValueError("Cor deve usar #RRGGBB.")
    return {"primary_color": int(value[1:],16), "secondary_color":None,"tertiary_color":None}

class DiscordAdmin(Discord):
    def require_feature(self, enabled, confirm):
        self.require_admin(confirm)
        if not enabled:
            raise DiscordError("Esta função administrativa está desabilitada.")

    def approved_categories(self):
        return self.cfg.admin_categories | ({self.cfg.allowed_category} if self.cfg.allowed_category else set())

    async def admin_channel(self, channel_id, *, category=False, allow_category=True):
        channel_id=snowflake(channel_id)
        allowed = self.approved_categories() if category else self.cfg.admin_channels
        if not category and allow_category:
            allowed = allowed | self.approved_categories()
        if channel_id not in allowed:
            raise DiscordError("Recurso não autorizado para administração na configuração privada.")
        c=await self.request("GET",f"/channels/{channel_id}")
        types = {4} if category else CHANNEL_TYPES | ({4} if allow_category else set())
        if c.get("id") != channel_id or c.get("guild_id") != GUILD_ID or c.get("type") not in types:
            raise DiscordError("Canal fora do servidor ou tipo não autorizado.")
        return c

    async def create_category(self,name,confirm=False):
        self.require_feature(self.cfg.allow_channel_admin,confirm)
        name=clean_text(name,100,"Nome")
        if "\n" in name or "\t" in name:
            raise ValueError("Nome deve ocupar uma linha.")
        c=await self.request("POST",self.guild+"/channels",payload={"name":name,"type":4})
        return {"id":c["id"],"name":c.get("name"),
                "note":"Adicione o ID a ADMIN_CATEGORY_IDS antes de mover/criar canais nesta categoria."}

    async def move_channel(self,channel_id,category_id,confirm=False):
        self.require_feature(self.cfg.allow_channel_admin,confirm)
        c=await self.admin_channel(channel_id,allow_category=False)
        await self.admin_channel(category_id,category=True)
        if c.get("parent_id")==category_id:
            return {"id":channel_id,"parent_id":category_id,"changed":False}
        # Não sincroniza overwrites com a categoria nova. A operação usa o
        # endpoint documentado de posições e envia lock_permissions=false.
        await self.request("PATCH",self.guild+"/channels",payload=[
            {"id":channel_id,"parent_id":category_id,"lock_permissions":False}])
        return {"id":channel_id,"parent_id":category_id,"changed":True,
                "note":"Movido sem solicitar sincronização das permissões."}

    async def edit_channel(self,channel_id,name=None,topic=None,confirm=False):
        self.require_feature(self.cfg.allow_channel_admin,confirm)
        c=await self.admin_channel(channel_id)
        payload={}
        if name is not None:
            name=clean_text(name,100,"Nome")
            if "\n" in name or "\t" in name:
                raise ValueError("Nome deve ocupar uma linha.")
            if c["type"] in TEXT_TYPES and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,99}",name):
                raise ValueError("Canal de texto: use minúsculas, números e hífen.")
            payload["name"]=name
        if topic is not None:
            if c["type"] not in TEXT_TYPES:
                raise ValueError("Tópico só é permitido em canal de texto/anúncio.")
            payload["topic"]=clean_text(topic,1024,"Tópico",empty=True)
        if not payload:
            raise ValueError("Informe pelo menos nome ou tópico.")
        result=await self.request("PATCH",f"/channels/{channel_id}",payload=payload)
        return {"id":result["id"],"name":result.get("name"),"topic":result.get("topic")}

    async def create_channel(self,name,topic="",confirm=False,category_id=None):
        # Comportamento original preservado quando não é indicada categoria.
        if category_id is None:
            return await super().create_channel(name,topic,confirm)
        self.require_feature(self.cfg.allow_channel_admin,confirm)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}",name):
            raise ValueError("Nome: 1 a 80 caracteres, minúsculas, números e hífen.")
        topic=clean_text(topic,1024,"Tópico",empty=True)
        await self.admin_channel(category_id,category=True)
        c=await self.request("POST",self.guild+"/channels",payload={"name":name,"type":0,"parent_id":category_id,"topic":topic})
        return {"id":c["id"],"name":c.get("name"),"note":"Adicione o ID às listas necessárias antes de ler, enviar ou administrar."}

    async def create_voice_channel(self,name,category_id,user_limit=0,confirm=False):
        self.require_feature(self.cfg.allow_channel_admin,confirm)
        name=clean_text(name,100,"Nome")
        if "\n" in name or "\t" in name:
            raise ValueError("Nome deve ocupar uma linha.")
        if type(user_limit) is not int or not 0<=user_limit<=99:
            raise ValueError("Limite de usuários: 0 (sem limite) a 99.")
        await self.admin_channel(category_id,category=True)
        c=await self.request("POST",self.guild+"/channels",payload={"name":name,"type":2,"parent_id":category_id,"user_limit":user_limit})
        return {"id":c["id"],"name":c.get("name"),"note":"Adicione o ID a ADMIN_CHANNEL_IDS antes de editar/mover."}

    async def create_role(self,name,color="#000000",confirm=False):
        self.require_feature(self.cfg.allow_role_admin,confirm)
        name=clean_text(name,100,"Nome")
        if name.casefold() in {"@everyone","@here"} or "\n" in name or "\t" in name:
            raise ValueError("Nome de cargo reservado ou inválido.")
        role=await self.request("POST",self.guild+"/roles",payload={"name":name,"colors":rgb(color),
            "permissions":"0","mentionable":False,"hoist":False})
        return {"id":role["id"],"name":role.get("name"),"note":"Cargo sem permissões adicionais; adicione a ADMIN_ROLE_IDS antes de editar."}

    async def edit_role(self,role_id,name=None,color=None,confirm=False):
        self.require_feature(self.cfg.allow_role_admin,confirm)
        role_id=snowflake(role_id)
        if role_id==GUILD_ID or role_id not in self.cfg.admin_roles:
            raise DiscordError("Cargo não autorizado para edição.")
        roles=await self.request("GET",self.guild+"/roles")
        role=next((r for r in roles if r.get("id")==role_id),None)
        if not role or role.get("managed") is not False or role.get("permissions")!="0":
            raise DiscordError("Cargo gerenciado, inexistente ou com permissões adicionais; edição bloqueada.")
        payload={}
        if name is not None:
            name=clean_text(name,100,"Nome")
            if name.casefold() in {"@everyone","@here"} or "\n" in name or "\t" in name:
                raise ValueError("Nome de cargo reservado ou inválido.")
            payload["name"]=name
        if color is not None:
            payload["colors"]=rgb(color)
        if not payload:
            raise ValueError("Informe nome ou cor.")
        r=await self.request("PATCH",self.guild+f"/roles/{role_id}",payload=payload)
        return {"id":r["id"],"name":r.get("name"),"colors":r.get("colors")}

    async def pin_message(self,channel_id,message_id,confirm=False):
        self.require_feature(self.cfg.allow_pin,confirm)
        message_id=snowflake(message_id)
        await self.checked_channel(channel_id,write=True)
        m=await self.request("GET",f"/channels/{channel_id}/messages/{message_id}")
        if m.get("id")!=message_id or m.get("channel_id")!=channel_id:
            raise DiscordError("Mensagem fora do canal autorizado.")
        await self.request("PUT",f"/channels/{channel_id}/messages/pins/{message_id}")
        return {"id":message_id,"channel_id":channel_id,"url":f"https://discord.com/channels/{GUILD_ID}/{channel_id}/{message_id}"}

    async def create_poll(self,channel_id,question,answers,duration_hours=24,multiselect=False,confirm=False):
        if not self.cfg.allow_send or not self.cfg.allow_polls or confirm is not True:
            raise DiscordError("Votação desabilitada ou não confirmada.")
        question=clean_text(question,300,"Pergunta")
        if not isinstance(answers,list) or not 2<=len(answers)<=10:
            raise ValueError("Forneça 2 a 10 opções.")
        options=[clean_text(a,55,"Opção") for a in answers]
        if len({a.casefold() for a in options})!=len(options):
            raise ValueError("Opções duplicadas.")
        if type(duration_hours) is not int or not 1<=duration_hours<=768:
            raise ValueError("Duração entre 1 e 768 horas.")
        if type(multiselect) is not bool:
            raise ValueError("multiselect deve ser booleano.")
        await self.checked_channel(channel_id,write=True)
        p=await self.request("POST",f"/channels/{channel_id}/messages",payload={
            "poll":{"question":{"text":question},"answers":[{"poll_media":{"text":a}} for a in options],
                    "duration":duration_hours,"allow_multiselect":multiselect,"layout_type":1},
            "allowed_mentions":{"parse":[],"replied_user":False},
            "nonce":secrets.token_hex(12),"enforce_nonce":True})
        return {"id":p["id"],"channel_id":channel_id,"url":f"https://discord.com/channels/{GUILD_ID}/{channel_id}/{p['id']}"}
