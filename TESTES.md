# Relatório de testes

**Resultado local: 27 testes executados e aprovados.**

Ambiente de teste: Python 3.12.16, mcp 1.29.0, httpx 0.28.1.
Comando: `python -m unittest discover -s tests -v`.

## Cobertura funcional

- Configuração obrigatória, senha curta e servidor diferente rejeitados.
- Escrita deve ser subconjunto da lista de leitura; flags desligadas por padrão.
- Identidade do bot validada, incluindo rejeição de token associado a outro bot simulado.
- Consulta de servidor, canais, cargos, eventos e histórico; dados de anexos minimizados.
- Bloqueio de canais não autorizados, IDs inválidos e guild diferente.
- Envio exige confirmação e flag de escrita; menções desativadas.
- Limites de texto e histórico e tratamento de HTTP 429 sem repetição.
- Criação de canais com categoria aprovada; eventos com datas válidas; flags administrativas.
- Introspecção OAuth: expiração, dono, audiência, escopo, token inativo e falha do provedor.
- HTTP ASGI real em processo: initialize, tools/list, tools/call, conteúdo da resposta, rejeição de origem inesperada, bloqueio sem chave.
- Descoberta de metadata OAuth; recusa de solicitações sem credencial ou com dono incorreto; aceitação de token simulado válido.

## O que ainda não foi verificado

A API Discord foi simulada via MockTransport do HTTPX. Não houve conexão de rede com o Discord, autenticação do bot real, implantação no Render, instalação de plugin ou consentimento OAuth real. As dependências foram verificadas no ambiente existente; não foi realizada uma instalação limpa no Render. O provedor OAuth e suas credenciais ainda não foram escolhidos. O smoke_test.py serve para a verificação de leitura real, posteriormente. A passagem local não substitui esses testes.
