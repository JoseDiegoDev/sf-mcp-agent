"""
CLI principal do Salesforce MCP Agent.

Uso:
    python -m src.main
    python -m src.main --debug
"""

import asyncio
import logging
import sys

import typer
from langchain_core.messages import HumanMessage
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt

from src.agent import build_agent
from src.auth import get_access_token

app = typer.Typer(add_completion=False)
console = Console()


def _setup_logging(debug: bool) -> None:
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # silencia logs verbosos de libs externas em modo normal
    if not debug:
        for lib in ("httpx", "httpcore", "openai", "langchain", "urllib3"):
            logging.getLogger(lib).setLevel(logging.WARNING)


async def _chat_loop(agent) -> None:
    """Loop principal do REPL — lê input, invoca agente, imprime resposta."""
    history: list = []

    console.print(
        Panel(
            "[bold green]Salesforce MCP Agent[/bold green]\n"
            "Conectado aos MCP servers do Salesforce.\n"
            "Digite [bold]sair[/bold] ou [bold]exit[/bold] para encerrar.",
            title="Bem-vindo",
            border_style="green",
        )
    )

    while True:
        try:
            user_input = Prompt.ask("\n[bold cyan]Você[/bold cyan]")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Encerrando...[/dim]")
            break

        if user_input.strip().lower() in {"sair", "exit", "quit", "q"}:
            console.print("[dim]Até logo![/dim]")
            break

        if not user_input.strip():
            continue

        history.append(HumanMessage(content=user_input))

        with console.status("[bold yellow]Consultando Salesforce...[/bold yellow]"):
            try:
                result = await agent.ainvoke({"messages": history})
            except Exception as exc:
                console.print(f"[bold red]Erro:[/bold red] {exc}")
                history.pop()  # descarta a mensagem que causou erro
                continue

        ai_messages = result.get("messages", [])
        if not ai_messages:
            console.print("[dim]Sem resposta do agente.[/dim]")
            continue

        last_message = ai_messages[-1]
        history = ai_messages  # mantém histórico completo (inclui tool calls)

        console.print()
        console.print("[bold blue]Agente[/bold blue]")
        console.print(Markdown(last_message.content))


@app.command()
def main(
    debug: bool = typer.Option(False, "--debug", help="Ativa logs detalhados"),
) -> None:
    """Salesforce MCP Agent — chatbot interativo conectado ao Salesforce via MCP."""
    _setup_logging(debug)

    console.print(
        Panel(
            "[yellow]PRIVACIDADE[/yellow]\n"
            "Este agente pode ler e modificar dados do Salesforce.\n"
            "Nunca compartilhe o access_token gerado — ele expira em ~1h.\n"
            "Pressione [bold]Enter[/bold] para continuar ou [bold]Ctrl+C[/bold] para cancelar.",
            border_style="yellow",
        )
    )
    try:
        input()
    except (KeyboardInterrupt, EOFError):
        console.print("[dim]Cancelado.[/dim]")
        sys.exit(0)

    console.print("[dim]Iniciando autenticação OAuth 2.0 + PKCE...[/dim]")
    try:
        access_token = get_access_token()
    except RuntimeError as exc:
        console.print(f"[bold red]Falha na autenticação:[/bold red] {exc}")
        sys.exit(1)

    console.print("[green]Autenticado com sucesso.[/green]")

    try:
        agent = asyncio.run(_build_and_run(access_token))
    except KeyboardInterrupt:
        pass


async def _build_and_run(access_token: str) -> None:
    agent = await build_agent(access_token)
    await _chat_loop(agent)


if __name__ == "__main__":
    app()
