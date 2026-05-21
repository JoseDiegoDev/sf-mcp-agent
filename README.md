# sf-mcp-agent

Chatbot REPL interativo que conecta ao **Salesforce** via [Model Context Protocol (MCP)](https://help.salesforce.com/s/articleView?id=sf.mcp_overview.htm), usando LangGraph ReAct Agent + GPT-4o.

Enquanto o [sf-meeting-agent](https://github.com/JoseDiegoDev/Agents) converte reuniões em Opportunities com um pipeline determinístico, este agente é **conversacional**: você pergunta em linguagem natural e ele decide quais ferramentas MCP chamar para responder.

---

## O que ele faz

- Conecta-se a 4 MCP servers do Salesforce simultaneamente:
  - **sobject-reads** — consultas a qualquer objeto (Accounts, Contacts, Opportunities, Cases…)
  - **sobject-mutations** — criação, atualização e deleção de registros
  - **metadata-experts** — descrição de objetos, campos e picklist values
  - **salesforce-api-context** — informações sobre APIs da org
- Mantém **histórico de conversa** no loop (contexto acumulado por sessão)
- Exibe respostas em **Markdown** via rich

---

## Pré-requisitos

- Python 3.11+
- ffmpeg no PATH (apenas se quiser transcrição — não necessário aqui)
- Salesforce org com **External Client App** configurada
- OpenAI API key

### Configurar a External Client App no Salesforce

1. Setup → App Manager → **New External Client App**
2. Habilitar flow: **Authorization Code and Credentials**
3. Escopos: `mcp_api` + `refresh_token`
4. Callback URL: `http://localhost:8765/callback`
5. Copiar o **Consumer Key** → `SF_CLIENT_ID`

---

## Instalação

```bash
cd sf-mcp-agent
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux/macOS
pip install -r requirements.txt
cp .env.example .env
# editar .env com suas credenciais
```

---

## Uso

```bash
python -m src.main
python -m src.main --debug      # logs detalhados de todas as chamadas MCP
```

No primeiro uso, o browser abre para login OAuth. O access_token expira em ~1h — reinicie o agente para re-autenticar.

### Exemplos de perguntas

```
Quais são as 5 Opportunities abertas com maior valor?
Crie um contato João Silva na conta Acme Corp, email joao@acme.com
Quantos Cases estão com status Open esta semana?
Qual é o StageName padrão do objeto Opportunity?
Mude o Stage da Opportunity "Proposta Acme" para Closed Won
```

---

## Estrutura

```
sf-mcp-agent/
├── src/
│   ├── auth.py      # OAuth 2.0 + PKCE (RFC 7636)
│   ├── config.py    # Settings via pydantic-settings
│   ├── agent.py     # ReAct agent + MultiServerMCPClient
│   └── main.py      # CLI typer + rich REPL
├── .env.example
├── .vscode/
│   └── launch.json  # configs de debug VS Code
└── requirements.txt
```

---

## Por que Authorization Code + PKCE?

O MCP Server do Salesforce requer **contexto de usuário** (sessão delegada) — Client Credentials não funcionam aqui. PKCE ([RFC 7636](https://www.rfc-editor.org/rfc/rfc7636)) substitui o `client_secret` em clientes públicos, impedindo ataques de interceptação do authorization code.

Fluxo:
1. Agente gera `code_verifier` aleatório e calcula `code_challenge = BASE64URL(SHA256(verifier))`
2. Abre browser com URL de autorização (envia apenas o `challenge`)
3. Servidor local em `localhost:8765` captura o authorization code via callback
4. Troca o `code` + `code_verifier` por `access_token` no token endpoint

---

## Diferença para o sf-meeting-agent

| | sf-mcp-agent | sf-meeting-agent |
|---|---|---|
| **Arquitetura LangGraph** | `create_react_agent` | `StateGraph` (pipeline) |
| **Interação** | Chat livre (REPL) | Pipeline: transcrição → extração → revisão → persistência |
| **Input** | Perguntas em linguagem natural | Arquivo de áudio/vídeo/texto de reunião |
| **Output** | Resposta em Markdown | Opportunity + Tasks criados no Salesforce |
| **Checkpointing** | Sem persistência entre sessões | SqliteSaver (`agent_state.db`) |
