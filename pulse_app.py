import os
import sys
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from app.database import User


def _ensure_utf8_console() -> None:
    """Garante que stdout/stderr aceitem UTF-8 (emoji, acentos).

    No Windows o console padrão usa cp1252 e um ``print`` com emoji
    (ex.: o banner das credenciais do admin no primeiro boot) levanta
    ``UnicodeEncodeError`` e derruba o startup do servidor — foi o que
    quebrou o smoke test do Windows no release v1.0.0 (run 47755265376).
    Reconfigurar para UTF-8 com ``errors="replace"`` torna os prints
    seguros em qualquer SO; no Linux/macOS já é UTF-8 e não muda nada.
    Falhas (stdout redirecionado, stream sem reconfigure) são ignoradas.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None:
                stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


_ensure_utf8_console()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

from app import config
from app import database
from app.routes import router as api_router
from app.scheduler import scheduler, sync_scheduler

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # O launcher pode trocar os streams depois da importação: garante
    # o UTF-8 de novo no início do startup (ver _ensure_utf8_console).
    _ensure_utf8_console()
    logger.info("Iniciando Pulse Backend (lifespan startup)...")

    # As chaves JWT/Fernet são validadas em app.security na importação:
    # em produção, a ausência delas impede a subida.

    # Inicializa as tabelas do banco de dados SQL
    database.init_db()

    # Semeia configurações de planos padrão (TierConfig) se a tabela estiver vazia
    from app.database import get_db_session, TierConfig, User, InviteCode, AgentConfig

    with get_db_session() as db:
        tier_count = db.query(TierConfig).count()
        if tier_count == 0:
            logger.info("Nenhuma configuração de tier encontrada. Semeando planos padrão...")
            free_tier = TierConfig(
                tier_name="free", max_themes=3, max_accounts=1, max_calendar_items=5, daily_post_limit=2
            )
            pro_tier = TierConfig(
                tier_name="pro", max_themes=15, max_accounts=3, max_calendar_items=50, daily_post_limit=10
            )
            desk_tier = TierConfig(
                tier_name="desk", max_themes=100, max_accounts=10, max_calendar_items=1000, daily_post_limit=50
            )
            db.add_all([free_tier, pro_tier, desk_tier])
            db.commit()
            logger.info("Planos padrão semeados com sucesso (free, pro, desk).")

    # Cria usuário administrador com senha aleatória caso o banco esteja zerado.
    # A senha é exibida UMA única vez no terminal do primeiro boot e nunca
    # vai para log; a troca é obrigatória no primeiro login.
    # Não existe mais convite mestre padrão: só é criado se a variável
    # PULSE_MASTER_INVITE_CODE estiver definida explicitamente.
    from app.database import get_db_session
    from app.security import hash_password
    import secrets

    with get_db_session() as db:
        admin_count = db.query(User).filter(User.role == "admin").count()
        if admin_count == 0:
            logger.info("Nenhum usuário administrador encontrado. Criando admin...")

            # Senha aleatória de primeiro boot — não há mais senha padrão.
            raw_password = secrets.token_urlsafe(16)

            admin_pwd = hash_password(raw_password)
            admin_user = User(
                email="admin@pulse.com",
                hashed_password=admin_pwd,
                role="admin",
                plan_tier="desk",
                must_change_password=True,
            )
            db.add(admin_user)
            db.flush()

            admin_config = AgentConfig(
                user_id=admin_user.id, is_active=False, requires_approval=False, interval_hours=6, tone="informativo"
            )
            db.add(admin_config)

            master_invite = os.getenv("PULSE_MASTER_INVITE_CODE")
            if master_invite:
                default_code = InviteCode(code=master_invite, plan_tier="desk", max_uses=100)
                db.add(default_code)
            db.commit()

            # Print em destaque no terminal (única exibição da senha)
            print("\n" + "=" * 80)
            print("🚀 CREDENCIAIS DO ADMINISTRADOR DO PULSE (primeiro boot) 🚀")
            print(" E-mail: admin@pulse.com")
            print(f" Senha:  {raw_password}")
            print(" Guarde esta senha: ela não será exibida novamente.")
            print(" A troca de senha é obrigatória no primeiro login.")
            print("=" * 80 + "\n")

            logger.info("🔑 Admin criado com senha aleatória de primeiro boot.")

    # Inicia o scheduler
    scheduler.start()
    # Sincroniza os jobs agendados ativos
    sync_scheduler()
    yield
    logger.info("Finalizando Pulse Backend (lifespan shutdown)...")
    # Graceful shutdown of scheduler
    scheduler.shutdown()


API_DESCRIPTION = """
## Pulse API — Agente Editorial Autônomo & Multiusuário

Documentação oficial da API RESTful do **Pulse**. O sistema gerencia a criação, revisão, agendamento e publicação automatizada de conteúdo multiplataforma (**Bluesky**, **Twitter/X** e **Meta Threads**) utilizando modelos de Inteligência Artificial (**Ollama local**, **Google Gemini** e APIs compatíveis com **OpenAI**).

---

### Dicionário de Termos

| Termo | Definição no Ecossistema |
|---|---|
| **Agente Editorial** | Robô inteligente responsável por ler diretrizes, gerar textos e agendar postagens. |
| **Tema (Theme)** | Tópico de discussão cadastrado pelo usuário utilizado pelo agente para gerar publicações. |
| **Persona** | Descrição da personalidade, tom de voz e biografia do autor que orienta a escrita da IA. |
| **Rascunho (Draft)** | Conteúdo gerado pela IA ou redigido manualmente aguardando aprovação ou agendamento. |
| **Plano / Cota (Plan Tier)** | Nível de recurso do usuário (`free`, `pro`, `desk`) que estabelece limites diários e conexões. |
| **App Password** | Senha de aplicativo gerada no Bluesky para conexão via protocolo ATProto. |
| **Score de Qualidade** | Indicador de 0 a 100 que avalia a especificidade do texto e previne clichês genéricos. |
| **Modo Recorrente vs. Personalizado** | Disparo automático por intervalo de horas vs. agendamento específico em data e hora. |

---

### Dicionário de Erros HTTP

| Código | Significado | Causa Comum |
|---|---|---|
| **`200 OK`** | Sucesso | Requisição processada com êxito. |
| **`400 Bad Request`** | Dados Inválidos | Limite do plano excedido, data no passado, e-mail duplicado ou convite inválido. |
| **`401 Unauthorized`** | Não Autorizado | Token JWT ausente, expirado ou credenciais incorretas. |
| **`403 Forbidden`** | Acesso Negado | Tentativa de acessar rotas administrativas sem permissão ou troca de senha pendente. |
| **`404 Not Found`** | Não Encontrado | Servidor LLM, post, item do calendário ou usuário inexistente. |
| **`422 Unprocessable Entity`** | Erro de Validação | Campos obrigatórios ausentes no JSON ou tipos incompatíveis. |
| **`500 Internal Error`** | Erro Interno | Falha de conexão com serviços externos de IA ou redes sociais. |

---

### Autenticação no Swagger UI
1. Execute o endpoint `POST /api/auth/login` na seção **Autenticação**.
2. Copie o `access_token` retornado no corpo da resposta.
3. Clique no botão **Authorize** no topo desta página, insira o token e confirme.
"""

openapi_tags = [
    {
        "name": "Autenticação",
        "description": "Endpoints para login, registro de usuários, dados da sessão (/me) e alteração de senha.",
    },
    {
        "name": "Status",
        "description": "Diagnóstico e telemetria em tempo real do estado de conexão dos modelos de IA, agendador e canais sociais.",
    },
    {
        "name": "Contas Sociais",
        "description": "CRUD de contas sociais vinculadas do usuário (Bluesky, Twitter/X e Threads) com validação de credenciais.",
    },
    {
        "name": "OAuth Twitter",
        "description": "Fluxo de autorização OAuth 2.0 PKCE do Twitter / X (login e processamento de callback).",
    },
    {
        "name": "OAuth Threads",
        "description": "Fluxo de autorização OAuth 2.0 do Meta Threads com troca de Short-Lived por Long-Lived Token (60 dias).",
    },
    {
        "name": "Servidores LLM",
        "description": "Configurações de agentes de IA, Prompts, Personas e CRUD de servidores de IA.",
    },
    {
        "name": "Postagens e Qualidade",
        "description": "Geração de rascunhos, histórico de publicações, avaliação de qualidade e métricas.",
    },
    {
        "name": "Calendário Editorial",
        "description": "Agendamento de posts no mural, edição de horários e alternância de modos.",
    },
    {
        "name": "Banco de Ideias",
        "description": "Captura de ideias brutas, conversão em rascunhos e insights analíticos.",
    },
    {"name": "Gerenciamento Ollama", "description": "Download, status e diagnósticos de hardware para o Ollama local."},
    {
        "name": "Galeria de Mídias",
        "description": "Upload, listagem e exclusão de arquivos de mídia (imagens/vídeos) e anexo em postagens do calendário.",
    },
    {
        "name": "Administração e Cotas",
        "description": "Controle de usuários, planos de cotas, códigos de convite, credenciais globais e logs de auditoria.",
    },
]

app = FastAPI(
    title="Pulse API",
    description=API_DESCRIPTION,
    version="1.0.0",
    openapi_tags=openapi_tags,
    contact={
        "name": "Pulse Open Source",
        "url": "https://github.com/Iquitim/pulse",
    },
    license_info={
        "name": "MIT License",
        "url": "https://opensource.org/licenses/MIT",
    },
    swagger_ui_parameters={"docExpansion": "list", "filter": True, "syntaxHighlight.theme": "monokai"},
    lifespan=lifespan,
)

# Mount static folders
# SPEC-12: no bundle PyInstaller os recursos ficam ao lado do executável
# (ou em sys._MEIPASS); em modo código-fonte, na raiz do repo.
from app import paths as _paths

app.mount("/static", StaticFiles(directory=_paths.resource_path("static")), name="static")

uploads_dir = _paths.uploads_dir()
os.makedirs(uploads_dir, exist_ok=True)


@app.get("/health", include_in_schema=False)
async def health():
    """Liveness do app (SPEC-12): o launcher aguarda este endpoint
    responder 200 antes de abrir o navegador. Não exige autenticação."""
    from app import __version__

    return {"status": "ok", "version": __version__}


@app.get("/uploads/{file_path:path}", include_in_schema=False)
async def serve_upload(file_path: str, request: Request):
    """Serve arquivos de upload apenas ao próprio dono.

    SPEC-07: /uploads não é mais estático público. O token pode vir do
    cabeçalho Authorization (fetch) ou do parâmetro ?token= (tags <img>,
    que não enviam cabeçalho). O usuário só acessa a própria pasta
    ``user_<id>/``; qualquer outro caminho é 403.
    """
    from fastapi.responses import FileResponse
    from app import security
    from app.database import get_db_session

    token = None
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        token = authorization[len("Bearer ") :].strip()
    if not token:
        token = request.query_params.get("token")

    payload = security.verify_access_token(token) if token else None
    if not payload or "sub" not in payload:
        raise HTTPException(status_code=401, detail="Não autorizado.")

    with get_db_session() as db:
        user = db.query(User).filter(User.email == payload["sub"]).first()
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="Não autorizado.")

        parts = [p for p in file_path.split("/") if p not in ("", ".")]
        if ".." in parts or len(parts) < 2 or parts[0] != f"user_{user.id}":
            raise HTTPException(status_code=403, detail="Acesso negado.")

        abs_path = os.path.join(uploads_dir, *parts)
        if not os.path.isfile(abs_path):
            raise HTTPException(status_code=404, detail="Arquivo não encontrado.")
        return FileResponse(abs_path)


# Include the routes from the routes module
app.include_router(api_router)


def create_app():
    """Fábrica da aplicação (SPEC-12): o launcher empacotado sobe o app
    com ``uvicorn`` a partir daqui, sem depender do ``__main__``."""
    return app


if __name__ == "__main__":
    import uvicorn

    logger.info(f"Iniciando servidor Pulse em http://{config.HOST}:{config.PORT}")
    uvicorn.run(app, host=config.HOST, port=config.PORT)
