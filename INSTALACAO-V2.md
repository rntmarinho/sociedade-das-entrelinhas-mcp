# Sociedade das Entrelinhas — atualização V2

## Instalação sem recriar o plugin

Extraia os arquivos. Na raiz do repositório GitHub existente, substitua config.py e server.py e adicione admin_api.py. Na pasta tests, substitua test_project.py e test_workos.py (mudança de contagem de ferramentas, de 8 para 16) e adicione test_admin_v2.py. Mantenha tests/__init__.py. O guia é facultativo no GitHub.

**Não substitua** auth.py, discord_api.py, requirements.txt, smoke_test.py ou render.yaml. Assim a autenticação WorkOS validada, o tratamento 429 que você ajustou e a configuração atual do Render serão preservados. Nenhuma credencial no ZIP.

Faça commit, aguarde deploy e confira 53 testes (33 anteriores + 20 novos). Se o Blueprint restaurar AUTH_MODE=bearer, ajuste para workos com Save and deploy; preserve as demais variáveis. Em futuras sincronizações mantenha render.yaml alinhado com os valores já validados. Nunca adicione tokens ao YAML.

## Novas ferramentas

| Ferramenta | Limites |
|---|---|
| create_category | Nome de categoria; requer ENABLE_ADMIN e ENABLE_CHANNEL_ADMIN |
| move_channel | Canal e categoria explicitamente autorizados, sem solicitar sincronização de permissões |
| edit_channel | Nome/tópico apenas; canais e categorias explicitamente autorizados |
| create_voice_channel | Categoria autorizada e limite de 0 a 99 usuários |
| create_role | Cargo decorativo, sem permissões adicionais nem menções |
| edit_role | Somente nome e cor de cargo autorizado, não gerenciado e com permissões 0 |
| pin_message | Mensagem existente de canal da allowlist de escrita; PIN_MESSAGES |
| create_poll | Enquete nativa 2–10 opções, 1–768 horas, seleção múltipla opcional |

O create_channel anterior mantém a compatibilidade; novo campo opcional category_id permite criar texto em categoria autorizada diferente da antiga. As outras ferramentas anteriores permanecem.

Todas as alterações exigem confirmação explícita; o argumento confirm não constitui prova criptográfica de autorização humana. O ChatGPT deve mostrar os parâmetros e solicitar aprovação antes da execução. Não há exclusão de recursos, alteração de hierarquia de cargos, concessão de permissões, edição de overwrites, atribuição de cargos a membros nem resultados de enquetes via ferramenta própria nesta versão.

## Variáveis de ambiente (Render)

As quatro flags adicionais estão desativadas por padrão. Para a organização inicial, mantenha ENABLE_ADMIN=true e ADMIN_CATEGORY_ID atual. Adicione:

ENABLE_CHANNEL_ADMIN=true
ADMIN_CATEGORY_IDS=1582103533212278794,1582103533212278798,1582103533212278802
ADMIN_CHANNEL_IDS=1582103533212278795,1582103533212278796,1582103533212278797,1582103533212278799,1582103533212278800,1582103533212278801,1582103533212278803,1582103533396955187,1582103533396955188,1582115868068814930,1582351436011016306,1582351467120037961,1582351502754848970,1582351539421581508,1582351574888353842,1582351609722310667,1582351646761951394,1582351687870455828
ENABLE_ROLE_ADMIN=false
ADMIN_ROLE_IDS=
ENABLE_PIN=false
ENABLE_POLLS=false

Os IDs são dos canais/categorias já consultados e criados neste servidor. Remova os recursos que não quiser autorizar. Não altere ALLOWED_CHANNEL_IDS nem WRITE_CHANNEL_IDS para habilitar admin: listas independentes. Criar/mover categorias não autoriza leitura dos conteúdos. Adicione IDs das novas categorias à ADMIN_CATEGORY_IDS e dos novos canais à ADMIN_CHANNEL_IDS antes de movê-los/editá-los; IDs de cargos novos em ADMIN_ROLE_IDS antes da edição. Para ler/escrever conteúdo, use as allowlists anteriores.

Para usar cargos, pin ou enquete, ative a respectiva flag quando precisar. Pins também exigem ENABLE_ADMIN e ID em WRITE_CHANNEL_IDS. Polls exigem ENABLE_SEND e ID em WRITE_CHANNEL_IDS. Cargos exigem ENABLE_ADMIN. Canais/voz exigem ENABLE_ADMIN. Salve com deploy.

## Permissões reais do bot no Discord

- View Channels, Read Message History, Send Messages: como antes.
- Manage Channels: criar categorias e canais e editar/mover os autorizados. Criar categorias requer a permissão no servidor; acesso só à categoria antiga não basta.
- Manage Roles: gerenciamento de cargos; a API pode exigir também para movimentação com lock_permissions. O cargo do bot deve estar acima dos cargos decorativos que editará. Não conceda Administrator.
- Pin Messages: fixar mensagens.
- Send Polls: publicar enquetes (também Send Messages).
- Preserve os overwrites de canais; move_channel envia lock_permissions=false, não pede sincronização com a categoria de destino. Revise a visibilidade após movimentar. Nenhuma operação muda permissões intencionalmente.

Permita somente as permissões necessárias, preferencialmente no menor escopo viável. Discord aplica limites de hierarquia e permissões independentemente das flags do servidor MCP.

## Teste final

No ChatGPT, abra os detalhes do plugin existente Sociedade das Entrelinhas e atualize/refresque a conexão/ferramentas. Não crie outro plugin. Se for necessário reconectar, use a mesma URL /mcp e OAuth WorkOS. Confirme que aparecem 16 ferramentas. Teste list_channels primeiro; para criar categorias, solicite a aprovação de seus nomes e servidor, e depois faça uma operação real por vez.

A atualização foi testada localmente com transporte Discord simulado, incluindo registros MCP, proteção OAuth (testes anteriores), flags, allowlists, confirmação, escopo de guild, papel sem privilégios, pin, poll e tratamento de 429 sem repetição. Não houve deploy da V2 nem alterações reais no Discord durante o desenvolvimento. Não prometa funcionamento real até o teste do plugin atualizado.

Referências: API oficial Discord (guild.mdx, channel.mdx, message.mdx, poll.mdx e permissions.mdx) em https://github.com/discord/discord-api-docs/tree/main/developers; guia OpenAI https://developers.openai.com/plugins/build/app-quickstart.
