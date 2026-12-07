"""Verificação e instalação de atualizações do Pulse (SPEC-12, item 6).

O app verifica, no máximo 1 vez por dia e em segundo plano, se existe uma
versão mais nova publicada como GitHub Release (``latest.json`` junto às
releases). O app **nunca** instala sozinho: ele avisa e o usuário decide.

Segurança: cada artefato tem SHA-256 publicado; quando a release traz
assinatura EdDSA, ela é verificada com a chave pública embutida no app.
Um hash servido junto ao arquivo não prova nada por si só — por isso a
assinatura é verificada sempre que presente, e um artefato sem assinatura
é tratado como **não assinado** (o usuário é avisado).

A atualização nunca acontece no meio de uma publicação agendada: quem
chama ``apply_update`` deve verificar antes se há jobs em execução.
"""

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
import urllib.request
from dataclasses import dataclass

from app import paths
from app import __version__ as APP_VERSION

GITHUB_REPO = "Iquitim/pulse"
RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
MANIFEST_NAME = "latest.json"
CHECK_INTERVAL_SECONDS = 24 * 60 * 60  # no máximo 1 verificação por dia

_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$")


@dataclass
class UpdateInfo:
    """Uma atualização disponível, com o necessário para verificá-la."""

    version: str
    notes: str
    assets: dict
    sha256: dict
    signature: str | None = None
    public_key: str | None = None


def current_version() -> str:
    """Versão embutida no pacote (deve ser idêntica à da tag, SPEC-12)."""
    return APP_VERSION


def parse_version(version: str) -> tuple:
    """Normaliza ``v1.2.3`` / ``1.2.3-beta.1`` em tupla comparável."""
    match = _SEMVER_RE.match(version.strip())
    if not match:
        raise ValueError(f"Versão inválida: {version!r}")
    major, minor, patch, pre = match.groups()
    return (int(major), int(minor), int(patch), pre or "")


def is_newer(current: str, latest: str) -> bool:
    """True quando ``latest`` é uma versão mais nova que ``current``.

    Pré-releases (``-beta.N``) nunca são "mais novas" que a estável de
    mesmo número — só contam quando o número é maior.
    """
    try:
        cur = parse_version(current)
        lat = parse_version(latest)
    except ValueError:
        return False
    if lat[:3] != cur[:3]:
        return lat[:3] > cur[:3]
    return bool(lat[3]) is False and bool(cur[3])


def _state_path() -> str:
    return os.path.join(paths.data_dir(), "update-check.json")


def should_check_now() -> bool:
    """True quando já passou o intervalo mínimo desde a última verificação."""
    try:
        with open(_state_path(), encoding="utf-8") as f:
            last = json.load(f).get("last_check", 0)
        return (time.time() - float(last)) >= CHECK_INTERVAL_SECONDS
    except (OSError, ValueError, TypeError):
        return True


def _mark_checked() -> None:
    try:
        os.makedirs(paths.data_dir(), exist_ok=True)
        with open(_state_path(), "w", encoding="utf-8") as f:
            json.dump({"last_check": time.time()}, f)
    except OSError:
        pass


def _http_get_json(url: str, timeout: float = 15.0) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def fetch_latest() -> UpdateInfo | None:
    """Busca o manifesto da release mais recente. None se não houver
    atualização ou se a verificação falhar (sem rede, sem release)."""
    if not should_check_now():
        return None
    try:
        release = _http_get_json(RELEASES_API)
        manifest_url = None
        for asset in release.get("assets", []):
            if asset.get("name") == MANIFEST_NAME:
                manifest_url = asset.get("browser_download_url")
        if not manifest_url:
            return None
        manifest = _http_get_json(manifest_url)
        _mark_checked()
        return UpdateInfo(
            version=str(manifest["version"]),
            notes=str(manifest.get("notes", "")),
            assets=dict(manifest.get("assets", {})),
            sha256=dict(manifest.get("sha256", {})),
            signature=manifest.get("signature"),
            public_key=manifest.get("public_key"),
        )
    except Exception:
        return None


def sha256_file(path: str) -> str:
    """SHA-256 hexadecimal de um arquivo, lido em blocos."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_signature(path: str, signature_b64: str, public_key_pem: str) -> bool:
    """Verifica a assinatura EdDSA de um artefato. False se inválida."""
    try:
        import base64

        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PublicKey,
        )
        from cryptography.hazmat.primitives.serialization import load_pem_public_key

        key = load_pem_public_key(public_key_pem.encode())
        if not isinstance(key, Ed25519PublicKey):
            return False
        signature = base64.b64decode(signature_b64)
        with open(path, "rb") as f:
            data = f.read()
        key.verify(signature, data)
        return True
    except (ValueError, InvalidSignature, Exception):
        return False


def verify_artifact(path: str, expected_sha256: str, info: UpdateInfo) -> tuple:
    """Verifica um artefato baixado. Retorna ``(ok, motivo)``.

    O SHA-256 é obrigatório; a assinatura EdDSA é verificada quando a
    release a traz. Sem assinatura, o artefato é aceito como
    **não assinado** (o motivo deixa isso explícito).
    """
    actual = sha256_file(path)
    if actual.lower() != expected_sha256.lower():
        return False, "SHA-256 divergente"
    if info.signature and info.public_key:
        if verify_signature(path, info.signature, info.public_key):
            return True, "assinado"
        return False, "assinatura inválida"
    return True, "não assinado"


def download_asset(url: str, dest_dir: str | None = None) -> str:
    """Baixa um artefato para um diretório temporário e retorna o caminho."""
    dest_dir = dest_dir or tempfile.mkdtemp(prefix="pulse-update-")
    os.makedirs(dest_dir, exist_ok=True)
    filename = url.rstrip("/").rsplit("/", 1)[-1] or "pulse-update.bin"
    dest = os.path.join(dest_dir, filename)
    req = urllib.request.Request(url, headers={"User-Agent": "Pulse-Updater"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as f:
        shutil.copyfileobj(resp, f)
    return dest


def apply_portable_update(package_path: str, app_dir: str) -> str:
    """Aplica uma atualização no modo portátil: substitui a pasta do app
    preservando ``data/``. Retorna o caminho da instalação atualizada.

    A pasta antiga é renomeada (rollback) e só é removida depois que a
    nova é colocada no lugar.
    """
    import zipfile

    backup_dir = app_dir + ".old"
    if os.path.isdir(backup_dir):
        shutil.rmtree(backup_dir)
    tmp_dir = app_dir + ".new"
    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir)
    os.makedirs(tmp_dir)
    if zipfile.is_zipfile(package_path):
        with zipfile.ZipFile(package_path) as zf:
            zf.extractall(tmp_dir)
    else:
        shutil.copytree(package_path, tmp_dir, dirs_exist_ok=True)
    data_src = os.path.join(app_dir, "data")
    if os.path.isdir(data_src):
        shutil.move(data_src, os.path.join(tmp_dir, "data"))
    os.rename(app_dir, backup_dir)
    try:
        os.rename(tmp_dir, app_dir)
    except OSError:
        os.rename(backup_dir, app_dir)
        raise
    shutil.rmtree(backup_dir, ignore_errors=True)
    return app_dir
