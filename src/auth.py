"""
OAuth 2.0 Authorization Code + PKCE flow para o Salesforce Hosted MCP Server.

Por que Authorization Code + PKCE e não Client Credentials?
O MCP Server do Salesforce requer contexto de usuário (sessão delegada),
então precisamos que o usuário autorize via browser. PKCE substitui o
client_secret em clientes públicos, impedindo ataques de interceptação
de authorization code (RFC 7636).
"""

import base64
import hashlib
import logging
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import requests

from src.config import settings

logger = logging.getLogger(__name__)

CALLBACK_PORT = 8765
CALLBACK_URL = f"http://localhost:{CALLBACK_PORT}/callback"


def generate_pkce_pair() -> tuple[str, str]:
    """
    Gera um par (code_verifier, code_challenge) conforme RFC 7636.

    Returns:
        code_verifier: string aleatória mantida apenas na memória local
        code_challenge: BASE64URL(SHA256(code_verifier)) sem padding '='
    """
    code_verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return code_verifier, code_challenge


def get_access_token() -> str:
    """
    Executa o fluxo OAuth 2.0 Authorization Code + PKCE completo.

    Lê instance_url e client_id diretamente de src.config.settings.

    Returns:
        access_token — tratar como segredo, nunca logar

    Raises:
        RuntimeError: se qualquer etapa do fluxo falhar
    """
    instance_url = settings.sf_instance_url.rstrip("/")
    client_id = settings.sf_client_id

    code_verifier, code_challenge = generate_pkce_pair()

    captured: dict[str, str] = {}
    code_received = threading.Event()

    class _CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path != "/callback":
                self._respond(404, "Not found")
                return

            params = parse_qs(parsed.query)

            if "error" in params:
                error = params["error"][0]
                desc = params.get("error_description", ["sem descrição"])[0]
                captured["error"] = f"{error}: {desc}"
                self._respond(400, f"Erro de autorização: {error}")
                code_received.set()
                return

            if "code" not in params:
                captured["error"] = "Callback recebido sem authorization code"
                self._respond(400, "authorization code ausente no callback")
                code_received.set()
                return

            captured["code"] = params["code"][0]
            self._respond(200, "Autorização concluída! Pode fechar esta aba.")
            code_received.set()

        def _respond(self, status: int, message: str) -> None:
            body = f"<html><body><h2>{message}</h2></body></html>".encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass  # suprime logs de acesso HTTP no console

    server = HTTPServer(("localhost", CALLBACK_PORT), _CallbackHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    auth_params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": CALLBACK_URL,
        "scope": "mcp_api refresh_token",
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    auth_url = f"{instance_url}/services/oauth2/authorize?{urlencode(auth_params)}"

    logger.info("Abrindo browser para autenticação Salesforce...")
    logger.info("Se não abrir automaticamente, acesse: %s", auth_url)
    webbrowser.open(auth_url)

    logger.info("Aguardando callback em %s (timeout: 120s)...", CALLBACK_URL)
    timed_out = not code_received.wait(timeout=120)
    server.shutdown()

    if timed_out:
        raise RuntimeError(
            "Timeout de 120s aguardando o authorization code. "
            "Verifique se completou o login no browser."
        )

    if "error" in captured:
        raise RuntimeError(f"Falha na autorização Salesforce: {captured['error']}")

    logger.info("Authorization code recebido. Trocando por access token...")

    token_response = requests.post(
        f"{instance_url}/services/oauth2/token",
        data={
            "grant_type": "authorization_code",
            "code": captured["code"],
            "redirect_uri": CALLBACK_URL,
            "client_id": client_id,
            "code_verifier": code_verifier,
        },
        timeout=30,
    )

    if not token_response.ok:
        raise RuntimeError(
            f"Token endpoint retornou HTTP {token_response.status_code}: "
            f"{token_response.text}"
        )

    token_data = token_response.json()

    if "access_token" not in token_data:
        raise RuntimeError(
            f"Resposta do token endpoint não contém access_token: {token_data}"
        )

    logger.info("Autenticação concluída com sucesso.")
    return token_data["access_token"]
