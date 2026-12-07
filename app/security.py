import base64
import os
import secrets
import jwt
import bcrypt
import logging
from typing import Optional
from datetime import datetime, timedelta
from cryptography.fernet import Fernet

logger = logging.getLogger(__name__)

# Ambiente de execução: "production" exige segredos configurados.
# Qualquer outro valor é tratado como desenvolvimento.
APP_ENV = os.getenv("PULSE_ENV", os.getenv("ENVIRONMENT", "development")).lower()

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60  # 1 hour token duration

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# SPEC-12: no modo empacotado o launcher aponta PULSE_ENV_FILE para o
# .env do diretório de dados do usuário (fora do pacote).
_ENV_FILE = os.getenv("PULSE_ENV_FILE") or os.path.join(_BASE_DIR, ".env")


def _read_env_file_value(key: str) -> Optional[str]:
    """Lê um valor do arquivo .env sem depender de outras partes do app."""
    try:
        with open(_ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                name, _, value = line.partition("=")
                if name.strip() == key:
                    return value.strip().strip('"').strip("'") or None
    except FileNotFoundError:
        return None
    except OSError:
        return None
    return None


def _persist_env_value(key: str, value: str) -> None:
    """Acrescenta um segredo gerado ao .env (desenvolvimento apenas)."""
    try:
        with open(_ENV_FILE, "a", encoding="utf-8") as f:
            f.write(f"\n{key}={value}\n")
    except OSError as e:
        logger.error(f"Não foi possível persistir {key} no .env: {e}")


def _require_secret(env_name: str, generate) -> str:
    """Obtém um segredo: variável de ambiente, .env ou geração.

    Em produção, segredo ausente impede a subida (falha rápida).
    Em desenvolvimento, gera um segredo aleatório e o persiste no .env
    para que a instância continue decifrando seus próprios dados.
    Nenhum segredo padrão fixo no código.
    """
    value = os.getenv(env_name) or _read_env_file_value(env_name)
    if value:
        return value
    if APP_ENV == "production":
        raise RuntimeError(
            f"{env_name} não definida. Defina-a no ambiente antes de subir "
            "o Pulse em produção (nunca use um valor padrão)."
        )
    value = generate()
    os.environ[env_name] = value
    _persist_env_value(env_name, value)
    logger.warning(
        f"{env_name} não encontrada. Gerada uma chave aleatória e salva no "
        ".env (desenvolvimento). Configure-a explicitamente em produção."
    )
    return value


def _generate_fernet_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode()


def _generate_jwt_secret() -> str:
    return secrets.token_hex(32)


# JWT settings — sem valor padrão fixo no código.
JWT_SECRET_KEY = _require_secret("JWT_SECRET_KEY", _generate_jwt_secret)

# Fernet encryption key — sem valor padrão fixo no código.
ENCRYPTION_KEY = _require_secret("ENCRYPTION_KEY", _generate_fernet_key)

fernet = Fernet(ENCRYPTION_KEY.encode())


# Password hashing
def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception as e:
        logger.error(f"Erro ao verificar senha: {e}")
        return False


# JWT tokens
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def verify_access_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.PyJWTError:
        return None


# Fernet encryption/decryption
def encrypt_value(value: str) -> str:
    return fernet.encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_value(encrypted_value: str) -> str:
    return fernet.decrypt(encrypted_value.encode("utf-8")).decode("utf-8")
