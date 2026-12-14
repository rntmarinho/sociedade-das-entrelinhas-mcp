"""Teste somente leitura contra um MCP real. Não imprime tokens nem mensagens."""
import asyncio
import getpass
import json
import os
import sys
from urllib.parse import urlsplit
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from config import GUILD_ID, APPLICATION_ID

async def main():
    url = sys.argv[1] if len(sys.argv)>1 else "http://localhost:8000/mcp"
    u=urlsplit(url)
    if (u.scheme!="https" and not (u.scheme=="http" and u.hostname in {"localhost","127.0.0.1"})) or u.path!="/mcp" or u.username or u.password or u.query or u.fragment:
        raise ValueError("Use HTTPS /mcp ou localhost HTTP.")
    token=os.environ.get("MCP_TEST_TOKEN") or getpass.getpass("Chave bearer ou access token OAuth: ")
    async with httpx.AsyncClient(headers={"Authorization":"Bearer "+token},timeout=30,follow_redirects=False) as http:
        async with streamable_http_client(url,http_client=http) as (r,w,_):
            async with ClientSession(r,w) as session:
                await session.initialize()
                tools=await session.list_tools()
                print("Ferramentas:", ", ".join(t.name for t in tools.tools))
                result=await session.call_tool("get_server_info",{})
                if result.isError:
                    raise RuntimeError("get_server_info falhou; confira configuração, token Discord e instalação.")
                data=result.structuredContent
                if not data:
                    text_blocks=[block.text for block in result.content if block.type=="text"]
                    if len(text_blocks)!=1:
                        raise RuntimeError("Resposta de ferramenta inesperada.")
                    data=json.loads(text_blocks[0])
                if data.get("bot",{}).get("id")!=APPLICATION_ID or data.get("server",{}).get("id")!=GUILD_ID:
                    raise RuntimeError("Identidades inesperadas ou resposta não estruturada.")
                print("Identidades do bot e servidor verificadas. Nenhuma escrita realizada.")
if __name__=="__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print(f"Teste falhou ({type(exc).__name__}). Verifique URL, credenciais e configuração.",file=sys.stderr)
        sys.exit(1)
