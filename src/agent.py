"""
Salesforce MCP Agent — chatbot ReAct conectado ao Salesforce via MCP.

Usa create_react_agent (LangGraph) com todos os MCP servers disponíveis.
O agente decide automaticamente qual tool chamar com base na pergunta do usuário.

Por que create_react_agent e não StateGraph?
Para um chatbot REPL interativo sem pipeline fixo, o ReAct é a escolha certa:
o agente raciocina livremente sobre qual ferramenta usar em cada turno.
O StateGraph (usado no sf-meeting-agent) é melhor para pipelines com
etapas determinísticas e human-in-the-loop estruturado.
"""

import logging

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

from src.config import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """Você é um assistente especializado em Salesforce conectado diretamente \
à organização via MCP (Model Context Protocol).

Você tem acesso a quatro servidores MCP do Salesforce:
- sobject-reads: consultar registros (Accounts, Contacts, Opportunities, Cases, etc.)
- sobject-mutations: criar, atualizar e deletar registros
- metadata-experts: descrever objetos, listar campos e picklist values
- salesforce-api-context: informações sobre APIs e contexto da org

Diretrizes:
- Sempre confirme antes de criar, atualizar ou deletar registros
- Use SOQL para buscas quando precisar filtrar ou relacionar objetos
- Responda em português, a menos que o usuário escreva em inglês
- Seja direto: mostre IDs e links quando relevante
- Se não encontrar um registro, sugira refinamentos na busca
"""


async def build_agent(access_token: str):
    """
    Instancia o MultiServerMCPClient e cria o ReAct agent.

    Por que NÃO usar async with?
    langchain-mcp-adapters 0.1.0 removeu o suporte a context manager
    (NotImplementedError seria levantado). Instanciamos diretamente
    e chamamos get_tools() para obter as ferramentas disponíveis.
    """
    mcp_config = {
        "sobject-reads": {
            "url": f"{settings.sf_mcp_base_url}/sobject-reads",
            "transport": "streamable_http",
            "headers": {"Authorization": f"Bearer {access_token}"},
        },
        "sobject-mutations": {
            "url": f"{settings.sf_mcp_base_url}/sobject-mutations",
            "transport": "streamable_http",
            "headers": {"Authorization": f"Bearer {access_token}"},
        },
        "metadata-experts": {
            "url": f"{settings.sf_mcp_base_url}/metadata-experts",
            "transport": "streamable_http",
            "headers": {"Authorization": f"Bearer {access_token}"},
        },
        "salesforce-api-context": {
            "url": f"{settings.sf_mcp_base_url}/salesforce-api-context",
            "transport": "streamable_http",
            "headers": {"Authorization": f"Bearer {access_token}"},
        },
    }

    logger.info("Conectando aos MCP servers do Salesforce...")
    client = MultiServerMCPClient(mcp_config)
    tools = await client.get_tools()
    logger.info("Ferramentas carregadas: %d tools disponíveis", len(tools))

    llm = ChatOpenAI(
        model="gpt-4o",
        temperature=0,
        api_key=settings.openai_api_key,
    )

    agent = create_react_agent(llm, tools, prompt=SYSTEM_PROMPT)
    return agent
