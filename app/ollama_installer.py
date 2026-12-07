import os
import platform
import subprocess
import urllib.request
import threading
import time
import logging
import psutil

from app import paths as _paths
from app.ollama_hardware import (  # noqa: F401 — reexportado p/ compatibilidade
    detect_apple_silicon,
    detect_nvidia_gpu,
    get_hardware_report,
)

logger = logging.getLogger(__name__)

# Base directory for storing binaries
# SPEC-12: no modo empacotado, binários e logs do Ollama vivem no
# diretório de dados do usuário (fora do pacote).
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BIN_ROOT = _paths.app_root()
BIN_DIR = os.path.join(_BIN_ROOT, "bin")
LOGS_DIR = os.path.join(_BIN_ROOT, "logs")

# Ensure folders exist
os.makedirs(BIN_DIR, exist_ok=True)
os.makedirs(LOGS_DIR, exist_ok=True)

# Portability releases of Ollama (v0.30.10)
OLLAMA_RELEASES = {
    "Linux": "https://github.com/ollama/ollama/releases/download/v0.30.10/ollama-linux-amd64.tar.zst",
    "Darwin": "https://github.com/ollama/ollama/releases/download/v0.30.10/ollama-darwin.tgz",
    "Windows": "https://github.com/ollama/ollama/releases/download/v0.30.10/ollama-windows-amd64.zip",
}

# Global install state
install_state = {
    "status": "idle",  # idle, downloading, extracting, completed, failed
    "downloaded_bytes": 0,
    "total_bytes": 0,
    "percentage": 0,
    "error": None,
}

# Thread reference
_install_thread = None
_ollama_process = None


def get_install_state():
    return install_state


def check_local_ollama_running(url="http://localhost:11434"):
    import requests

    try:
        res = requests.get(url, timeout=2)
        return res.status_code == 200 or "Ollama is running" in res.text
    except Exception:
        return False


def _download_and_extract_thread():
    global install_state
    system_os = platform.system()
    if system_os not in OLLAMA_RELEASES:
        install_state["status"] = "failed"
        install_state["error"] = f"Sistema operacional {system_os} não é suportado pelo instalador portátil."
        return

    release_url = OLLAMA_RELEASES[system_os]
    ext = ".tar.zst" if system_os == "Linux" else (".tgz" if system_os == "Darwin" else ".zip")
    archive_path = os.path.join(BIN_DIR, f"ollama_archive{ext}")
    extract_dest = os.path.join(BIN_DIR, "ollama_extracted")

    try:
        # Step 1: Download
        install_state["status"] = "downloading"
        install_state["downloaded_bytes"] = 0
        install_state["percentage"] = 0
        logger.info(f"Iniciando download do Ollama portátil: {release_url}")

        req = urllib.request.Request(release_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req) as response:
            install_state["total_bytes"] = int(response.headers.get("content-length", 0))
            bytes_downloaded = 0
            chunk_size = 512 * 1024  # 512 KB chunks

            with open(archive_path, "wb") as f:
                while True:
                    chunk = response.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)
                    bytes_downloaded += len(chunk)
                    install_state["downloaded_bytes"] = bytes_downloaded
                    if install_state["total_bytes"] > 0:
                        install_state["percentage"] = int((bytes_downloaded / install_state["total_bytes"]) * 100)
                    else:
                        install_state["percentage"] = 0

        logger.info("Download concluído com sucesso. Iniciando extração...")
        install_state["status"] = "extracting"

        # Step 2: Extract
        os.makedirs(extract_dest, exist_ok=True)

        if ext == ".zip":
            import zipfile

            with zipfile.ZipFile(archive_path, "r") as zip_ref:
                zip_ref.extractall(extract_dest)
        elif ext == ".tgz":
            import tarfile

            with tarfile.open(archive_path, "r:gz") as tar_ref:
                tar_ref.extractall(extract_dest)
        elif ext == ".tar.zst":
            # For Linux, zstandard is not in standard library, so we invoke native system tar since we verified it is present.
            tar_cmd = ["tar", "--zstd", "-xf", archive_path, "-C", extract_dest]
            res = subprocess.run(tar_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            if res.returncode != 0:
                raise Exception(f"Erro ao extrair tar.zst via terminal: {res.stderr}")

        # Remove archive to save space
        if os.path.exists(archive_path):
            os.remove(archive_path)

        # Grant execution permissions for Linux/macOS
        if system_os in ("Linux", "Darwin"):
            binary_path = get_embedded_binary_path()
            if binary_path and os.path.exists(binary_path):
                os.chmod(binary_path, 0o755)

        logger.info("Extração concluída com sucesso.")
        install_state["status"] = "completed"
        install_state["percentage"] = 100

    except Exception as e:
        logger.error(f"Erro na instalação do Ollama portátil: {e}")
        install_state["status"] = "failed"
        install_state["error"] = str(e)


def start_install():
    global _install_thread, install_state
    if install_state["status"] == "downloading" or install_state["status"] == "extracting":
        return False
    install_state = {"status": "idle", "downloaded_bytes": 0, "total_bytes": 0, "percentage": 0, "error": None}
    _install_thread = threading.Thread(target=_download_and_extract_thread, daemon=True)
    _install_thread.start()
    return True


def get_embedded_binary_path():
    system_os = platform.system()
    extract_dest = os.path.join(BIN_DIR, "ollama_extracted")
    if system_os == "Windows":
        return os.path.join(extract_dest, "ollama.exe")
    elif system_os == "Darwin":
        # On macOS, it extracts to Ollamaapp structure or direct binary
        # Let's check typical binary path or search for 'ollama' executable inside.
        direct = os.path.join(extract_dest, "ollama")
        if os.path.exists(direct):
            return direct
        # In case it extracts Ollama.app
        app_bin = os.path.join(extract_dest, "Ollama.app", "Contents", "Resources", "ollama")
        if os.path.exists(app_bin):
            return app_bin
        return direct
    else:  # Linux
        # Typical tar.zst structure contains bin/ollama
        return os.path.join(extract_dest, "bin", "ollama")


def is_embedded_installed():
    binary = get_embedded_binary_path()
    return binary is not None and os.path.exists(binary)


def get_pid_file_path():
    return os.path.join(BIN_DIR, "ollama.pid")


def get_running_embedded_pid():
    pid_file = get_pid_file_path()
    if os.path.exists(pid_file):
        try:
            with open(pid_file, "r") as f:
                pid = int(f.read().strip())
                # Check if process is still running and is indeed ollama
                if psutil.pid_exists(pid):
                    proc = psutil.Process(pid)
                    if "ollama" in proc.name().lower():
                        return pid
        except Exception:
            pass
    return None


def start_embedded_ollama():
    global _ollama_process
    if check_local_ollama_running():
        logger.info("Ollama local já está rodando. Nenhuma necessidade de iniciar versão embutida.")
        return True

    binary = get_embedded_binary_path()
    if not binary or not os.path.exists(binary):
        logger.error("Binário do Ollama embutido não encontrado para execução.")
        return False

    running_pid = get_running_embedded_pid()
    if running_pid:
        logger.info(f"Ollama embutido já está rodando no processo PID: {running_pid}")
        return True

    log_file_path = os.path.join(LOGS_DIR, "ollama.log")
    logger.info(f"Iniciando Ollama embutido a partir de {binary} (Logs em {log_file_path})")

    try:
        log_file = open(log_file_path, "a")

        # Configure model storage folder locally in workspace
        # SPEC-12: no modo empacotado, os modelos vivem no diretório de dados.
        env = os.environ.copy()
        env["OLLAMA_MODELS"] = os.path.join(_BIN_ROOT, "models")
        os.makedirs(env["OLLAMA_MODELS"], exist_ok=True)

        # Start server subprocess
        _ollama_process = subprocess.Popen(
            [binary, "serve"],
            stdout=log_file,
            stderr=log_file,
            env=env,
            start_new_session=True,  # Separate process group so it lives on
        )

        # Write PID to file
        with open(get_pid_file_path(), "w") as f:
            f.write(str(_ollama_process.pid))

        # Wait for startup (up to 5 seconds)
        for _ in range(10):
            time.sleep(0.5)
            if check_local_ollama_running():
                logger.info("Ollama embutido iniciado e respondendo na porta 11434!")
                return True

        logger.warning("Ollama embutido iniciado, mas não respondeu na porta no tempo limite.")
        return False
    except Exception as e:
        logger.error(f"Erro ao iniciar processo Ollama: {e}")
        return False


def stop_embedded_ollama():
    global _ollama_process
    pid = get_running_embedded_pid()
    if not pid:
        logger.info("Nenhuma instância ativa do Ollama embutido encontrada para encerrar.")
        return False

    logger.info(f"Encerrando Ollama embutido no PID {pid}...")
    try:
        proc = psutil.Process(pid)
        proc.terminate()
        # Wait up to 3 seconds for clean exit
        for _ in range(6):
            time.sleep(0.5)
            if not psutil.pid_exists(pid):
                break
        else:
            proc.kill()

        # Clean PID file
        pid_file = get_pid_file_path()
        if os.path.exists(pid_file):
            os.remove(pid_file)

        logger.info("Ollama embutido encerrado.")
        return True
    except Exception as e:
        logger.error(f"Erro ao parar processo Ollama: {e}")
        return False
