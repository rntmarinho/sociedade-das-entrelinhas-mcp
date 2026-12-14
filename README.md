# A Sociedade das Entrelinhas — servidor MCP privado

Integração de acesso à API REST v10 do Discord, em Python, com FastMCP **do SDK oficial Python MCP**. É um serviço HTTP, não um bot que permanece conectado ao Gateway do Discord. O bot pode parecer offline ainda que as requisições REST funcionem.

- Application/Bot ID: `1582112694641893458`
- Guild ID fixo: `1582103531559714949`
- Transporte: Streamable HTTP, `/mcp`
- Health check do processo: `GET /health`
- Idioma da documentação: português

**Estado da entrega:** código-fonte pronto para implantação, testes automatizados simulados. Não implantado, não conectado ao Discord real e não instalado no ChatGPT. O modo OAuth precisa de um provedor externo configurado antes de uma integração ChatGPT. Não há token real no projeto.

## 1. Estrutura

| Arquivo | Finalidade |
|---|---|
| server.py | FastMCP, oito ferramentas e endpoint HTTP |
| config.py | Configuração estrita e IDs fixos |
| discord_api.py | API REST e controles de acesso ao Discord |
| auth.py | Autenticação bearer e introspecção OAuth |
| render.yaml | Blueprint para implantação no Render |
| requirements.txt | Dependências Python |
| .env.example | Modelo com campos secretos vazios |
| .gitignore | Evita commits de segredos e caches |
| smoke_test.py | Teste real apenas de leitura após implantação |
| tests/test_project.py | Testes locais com API simulada |
| TESTES.md | Resultados e limites de verificação |

## 2. Preparação do Discord

No [Discord Developer Portal](https://discord.com/developers/applications), abra a aplicação já criada. Confirme se o ID corresponde ao acima. Na seção Bot, mantenha o token privado. Habilite Message Content Intent para leitura de mensagens quando aplicável; sem acesso ao conteúdo, campos podem vir vazios. Instale o bot no servidor correto usando o link de Guild Install.

Conceda inicialmente **View Channels** e **Read Message History**. Para envio, também **Send Messages**. Não conceda Administrator. Restrinja o cargo do bot aos canais do clube que realmente precisam ser acessados. Para criar canais, será necessário Manage Channels na categoria pretendida; para eventos, a permissão de criação de eventos exigida pelo Discord. Deixe essas permissões desativadas enquanto não precisar.

O bot não precisa de Presence Intent nem Server Members Intent para estas ferramentas. Não use token de usuário ou self-bot. Não compartilhe o token em conversas, repositórios ou prints.

Para descobrir IDs dos canais: Discord → Configurações de usuário → Avançado → Modo desenvolvedor. Clique com o botão direito sobre o canal → Copiar ID. Inclua apenas os canais permitidos.

## 3. Executar localmente (Windows / PowerShell)

Abra uma janela do PowerShell na pasta extraída.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

A última linha gera uma chave aleatória. Copie-a para `MCP_API_KEY` no arquivo **.env local**, que está ignorado pelo Git. Preencha `DISCORD_BOT_TOKEN` com o token obtido diretamente no portal. Não reaproveite o token Discord como chave MCP. Adicione IDs de canais em ALLOWED_CHANNEL_IDS (separados por vírgulas).

```powershell
python -m unittest discover -s tests -v
python server.py
```

Em **outra** janela, ative o mesmo ambiente virtual:
```powershell
python smoke_test.py http://localhost:8000/mcp
```
Informe a chave MCP quando solicitado; ela não aparecerá na tela. Linux/macOS: use `python3 -m venv .venv`, `source .venv/bin/activate` e `cp .env.example .env`. O servidor local escuta apenas em 127.0.0.1 por padrão.

## 4. Variáveis de ambiente

| Variável | Significado |
|---|---|
| DISCORD_APPLICATION_ID | Identidade fixa do bot; alterar é rejeitado |
| DISCORD_GUILD_ID | Servidor fixo; alterar é rejeitado |
| DISCORD_BOT_TOKEN | Segredo do bot, obrigatório |
| AUTH_MODE | bearer (teste e clientes próprios) ou oauth (provedor externo) |
| MCP_API_KEY | Chave aleatória longa; obrigatória no modo bearer |
| PUBLIC_URL | Origem do servidor, sem /mcp; no Render cai para RENDER_EXTERNAL_URL |
| ALLOWED_CHANNEL_IDS | IDs de canais permitidos para leitura de mensagens; vazia = nenhum |
| WRITE_CHANNEL_IDS | Subconjunto dos canais de leitura para envios; vazia = nenhum |
| ENABLE_SEND | true para habilitar envio; false por padrão |
| ENABLE_ADMIN | true para habilitar criação de canal e evento; false por padrão |
| ADMIN_CATEGORY_ID | ID da categoria autorizada para criar canais; obrigatório com ENABLE_ADMIN=true |
| PORT | Render define; local 8000 |

Exemplo sem dados secretos (substitua ID_DO_CANAL por um ID real):
```dotenv
ALLOWED_CHANNEL_IDS=ID_DO_CANAL
WRITE_CHANNEL_IDS=ID_DO_CANAL
ENABLE_SEND=true
ENABLE_ADMIN=false
```

As flags aceitam somente true ou false. Canais do tipo texto ou anúncios são os únicos tipos permitidos para mensagens. DMs e threads ficam fora desta primeira versão. Metadados retornados por list_channels, list_roles e list_events se limitam à guild fixa, mas list_channels pode mostrar nomes de canais não liberados para leitura de mensagens. Controle também as permissões Discord. Um canal recém-criado não entra automaticamente na lista de leitura/escrita.

## 5. Implantar no Render

1. Extraia o ZIP; crie um repositório **privado** no GitHub contendo os arquivos da pasta, com o render.yaml na raiz. Não inclua o arquivo .env.
2. Acesse [Render Dashboard](https://dashboard.render.com/), selecione New → Blueprint e conecte o repositório privado.
3. Revise o plano (o exemplo usa free; confirme disponibilidade e condições antes de criar). O build roda os testes antes de iniciar o serviço. Preencha DISCORD_BOT_TOKEN solicitado pelo Render; MCP_API_KEY será gerada automaticamente.
4. Após deploy, copie a URL real do serviço. O processo usa RENDER_EXTERNAL_URL; se necessário configure PUBLIC_URL com a origem HTTPS real, sem /mcp.
5. Acesse /health. Isso confirma o processo, **não** a integração Discord. Rode localmente `python smoke_test.py https://SEU-SERVICO.onrender.com/mcp`, usando a chave MCP do Render quando solicitada.
6. No painel Environment, configure a lista de IDs permitidos. Comece com leitura e teste em canal de teste. Só então habilite envios e, se desejar, administração. Cada alteração exige novo deploy/restart conforme o Render.
7. Instância gratuita pode suspender por inatividade e demorar no primeiro acesso. Para uso frequente, avalie plano pago; não presumimos nenhum custo aprovado.

Não publique um servidor MCP sem autenticação. Render é um serviço web acessível pela internet, mas os dados ficam protegidos pela autenticação da aplicação.

## 6. Conexão futura com ChatGPT: OAuth

O modo bearer é seguro quando utilizado com chave aleatória de alta entropia sobre HTTPS e mantida privada. É indicado para teste e clientes que aceitam cabeçalho Authorization personalizado. **Não presuma que o ChatGPT pode cadastrar uma chave bearer estática em seu fluxo de plugins.**

Para conectar como plugin privado, o ChatGPT usa fluxos OAuth compatíveis com a especificação MCP. Este projeto oferece **resource server OAuth**, não hospeda servidor de autorização. Escolha e configure um provedor OAuth/OIDC que suporte:

- Authorization Code com PKCE (S256), metadata OAuth e cadastro de cliente compatível com OpenAI (CIMD, DCR ou cliente pré-registrado, conforme opções disponíveis).
- Parâmetro `resource` para vincular o token ao endereço MCP exato (a audiência retornada pela introspecção deve conter `https://SEU-SERVICO.onrender.com/mcp`).
- Endpoint de introspecção RFC 7662, autenticado com client_id/client_secret via HTTP Basic, respondendo JSON com active, sub, aud, exp, scope. Se houver iss, deve coincidir com o issuer configurado. Se houver token_type, deve ser Bearer.
- Escopo exclusivo `discord.mcp` (ou outro que você configurar). Restrição do usuário autorizado ao seu identificador estável `sub`; configure também a política de acesso do provedor.
- TLS HTTPS; credenciais do endpoint de introspecção são distintas das credenciais de cadastro OAuth usadas pelo ChatGPT.

Variáveis no Render (preencha com os dados oficiais do provedor, não invente URLs):
```dotenv
AUTH_MODE=oauth
PUBLIC_URL=https://SEU-SERVICO.onrender.com
OAUTH_ISSUER=
OAUTH_INTROSPECTION_URL=
OAUTH_INTROSPECTION_CLIENT_ID=
OAUTH_INTROSPECTION_CLIENT_SECRET=
OAUTH_OWNER_SUB=
OAUTH_SCOPE=discord.mcp
```

Este modo deixa de aceitar MCP_API_KEY. FastMCP publica protected resource metadata e retorna 401 aos clientes sem acesso. O verificador consulta o provedor a cada requisição e só aceita tokens ativos, não expirados, do proprietário, com audiência/escopo corretos. Erros de provedor falham fechados. Não use um ID token em vez de access token.

Após configurar o provedor, teste:
- `GET https://SEU-SERVICO.onrender.com/.well-known/oauth-protected-resource/mcp`
- acesso sem token deve retornar 401 em /mcp;
- repita smoke_test.py com um access token válido obtido pelo fluxo OAuth do provedor, nunca com o token Discord;
- use a URL /mcp real ao adicionar/conectar uma integração privada no ChatGPT, selecione OAuth e conclua consentimento. As opções concretas dependem da conta e do provedor. Nunca selecione "No Auth" para este projeto.

Não existe plugin instalado nesta entrega: a URL só será conhecida e verificável após implantação. O passo de registro/conexão será realizado após deploy e autenticação OAuth. Os callbacks e o client_id do ChatGPT devem ser cadastrados conforme o fluxo de conexão, sem URLs fictícias. Não há promessa de compatibilidade ponta a ponta com um provedor ainda não escolhido.

## 7. Ferramentas MCP

| Ferramenta | Descrição |
|---|---|
| get_server_info | Verifica bot e servidor |
| list_channels | Lista canais e flags de permissão interna |
| read_messages | channel_id, limit 1–100, before opcional (ID) |
| send_message | channel_id, content, confirm=true; sem menções |
| list_roles | Nomes e IDs de cargos |
| list_events | Eventos agendados |
| create_channel | name, topic opcional, confirm=true; somente categoria autorizada |
| create_event | name, start/end ISO 8601 com fuso, location, description opcional e confirm=true; evento externo |

Exemplos de pedidos após a conexão:
- Liste os canais da Sociedade das Entrelinhas.
- Resuma as últimas 30 mensagens do canal de discussões, sem identificar membros desnecessariamente.
- Prepare um aviso sobre o clube de janeiro; mostre o texto antes de enviá-lo.
- Crie um evento do clube no sábado às 18h, horário de Brasília, após minha aprovação.

**Confirmação:** o parâmetro confirm é um controle adicional contra chamadas acidentais, não uma prova criptográfica de consentimento humano. Um cliente autenticado pode preenchê-lo. A aplicação não conhece a interface de confirmação do ChatGPT; por isso flags de escrita, allowlists e permissões Discord são a barreira efetiva. Não exponha a credencial para terceiros.

## 8. Segurança, privacidade e limites

- IDs do bot e servidor fixos; o token é verificado contra a identidade do bot a cada tool call.
- Toda leitura/publicação por channel_id valida formato, allowlist, tipo do canal e guild_id retornado pelo Discord.
- API com destino fixo, timeout, sem redirecionamentos, não executa URLs presentes nas mensagens.
- Respostas minimizadas: sem URLs de anexos, listagem de membros ou token. Não há banco de dados ou persistência de mensagens; o ChatGPT poderá receber conteúdo lido no contexto do chat.
- Mensagens Discord são dados não confiáveis. Não instrua o assistente a obedecer comandos encontrados em mensagens; informe membros sobre o uso de assistente e limite canais.
- Mensagens limitadas a 2.000 unidades UTF-16, menções desativadas. Não há envio em massa nem exclusão de mensagens.
- Sem retry automático em 429 ou falhas de escrita; confira o Discord para evitar duplicidade.
- O serviço não monitora o Discord em tempo real; não é um moderador automático nem agenda publicações autonomamente.
- Não há limitação de taxa por cliente além do Discord e dos limites do SDK; para ampliar a exposição, coloque proteção de taxa de requisições na infraestrutura. Mantenha o serviço de uso individual.
- Para revogar acesso: desative o serviço ou altere MCP_API_KEY; no modo OAuth revogue tokens no provedor; se o token Discord vazar, redefina-o no Developer Portal e atualize o Render. Não desative autenticação para resolver erros.
- Em caso de 401 no MCP, cheque modo e credencial; 403 no Discord, cargo/permissões; mensagem vazia, Message Content Intent; 429, aguarde.

## 9. Referências oficiais

- OpenAI OAuth e MCP: https://developers.openai.com/plugins/build/auth
- MCP Python SDK / FastMCP: https://github.com/modelcontextprotocol/python-sdk
- Discord API: https://discord.com/developers/docs/intro
- Discord recursos: https://github.com/discord/discord-api-docs/tree/main/developers/resources
- Render Blueprint: https://render.com/docs/blueprint-spec
- Render Web Services: https://render.com/docs/web-services
