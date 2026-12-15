# Atualização OAuth — Sociedade das Entrelinhas

## 1. Atualizar o GitHub sem perder a integração funcional

Copie **apenas** os arquivos auth.py, config.py, server.py e requirements.txt para a raiz do repositório já existente. Substitua os arquivos de mesmo nome. Copie tests/test_workos.py para a pasta tests do repositório (mantenha test_project.py e __init__.py). O guia é facultativo no GitHub.

Não sobrescreva discord_api.py, render.yaml, smoke_test.py, os testes existentes ou o arquivo .env. Isso preserva as correções anteriores e o diagnóstico de HTTP 429. auth.py substitui o diagnóstico temporário AUTH DEBUG.

Faça o commit e aguarde o Render concluir o build com 33 testes esperados (27 originais e 6 novos). O modo bearer continua funcionando enquanto AUTH_MODE=bearer.

## 2. WorkOS Staging

CIMD habilitado; resource indicator exato https://sociedade-das-entrelinhas-mcp.onrender.com/mcp (default); escopo personalizado discord-mcp configurado em Default scopes; usuário criado e autorizado. O domínio do AuthKit foi verificado na metadata pública. O teste ainda precisa de login real e consentimento.

## 3. Configurar o Render (uma alteração conjunta)

PUBLIC_URL=https://sociedade-das-entrelinhas-mcp.onrender.com
OAUTH_ISSUER=https://fulfilled-afternoon-57-staging.authkit.app
OAUTH_OWNER_SUB=user_01M9WMGWZAHKZ78GERZ03JK39H
OAUTH_SCOPE=discord-mcp
AUTH_MODE=workos

Mantenha DISCORD_BOT_TOKEN e MCP_API_KEY intactos e privados. Este modo usa as chaves públicas JWKS do WorkOS, não precisa de client secret ou chave API WorkOS. Mantenha ENABLE_SEND e ENABLE_ADMIN desabilitados até o primeiro teste. Se necessário, adicione canais específicos à allowlist depois.

Salve com deploy. Verifique em https://sociedade-das-entrelinhas-mcp.onrender.com/.well-known/oauth-protected-resource/mcp que resource e authorization_servers correspondem exatamente aos acima e scope é discord-mcp. GET /mcp sem token deve responder 401. /health responde 200 apenas para o processo.

## 4. Conectar no ChatGPT

Plugins → + → Add custom MCP server. Nome: Sociedade das Entrelinhas. URL: https://sociedade-das-entrelinhas-mcp.onrender.com/mcp. Authentication: OAuth; Client ID Metadata Document (CIMD), se solicitado. Não use No authentication. Revise os dados de conexão e conclua o login WorkOS com a conta criada, autorize o acesso e instale o plugin. Teste primeiro get_server_info e list_channels. Não forneça senha ou token ao chat.

## 5. Recuperação

Se houver erro, volte AUTH_MODE=bearer, salve e implante. O teste anterior smoke_test.py usando MCP_API_KEY voltará a funcionar. Não altere tokens do Discord. O Blueprint render.yaml declara AUTH_MODE=bearer, então uma futura sincronização pode restaurar essa opção; após validar OAuth, mantenha o valor do Blueprint alinhado com a configuração do dashboard.

## Segurança / verificação

Verifica assinatura RS256 com chaves do JWKS fixo do emissor, expiração, iat, issuer exato, audience /mcp, subject único, escopo, client_id e consent ID. Rejeita tokens de outros usuários, algoritmos diferentes, agentes e falhas de JWKS. Cache de chaves até cinco minutos; tokens assinados podem permanecer válidos até a expiração de cinco minutos, mesmo após revogação no provedor. A aplicação não armazena tokens. Não há OAuth real verificado até concluir consentimento no ChatGPT. Staging é para testes; avalie antes de mover para produção.
