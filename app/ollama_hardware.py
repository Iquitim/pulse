"""Detecção de hardware para o instalador do Ollama.

Responsabilidade única: descobrir o que a máquina oferece (GPU NVIDIA,
Apple Silicon, CPU/RAM) para o diagnóstico de hardware do Pulse.
Extraído de ``app/ollama_installer.py`` (SPEC-09) para manter cada
módulo abaixo de 500 linhas.
"""

import logging
import os
import platform
import shutil
import subprocess

import psutil

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def detect_nvidia_gpu():
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return None
    try:
        res = subprocess.run(
            [nvidia_smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
            timeout=5,
        )
        lines = res.stdout.strip().split("\n")
        if lines and lines[0]:
            parts = lines[0].split(",")
            gpu_name = parts[0].strip()
            vram_mb = float(parts[1].strip())
            return {"name": gpu_name, "vram_gb": round(vram_mb / 1024, 1)}
    except Exception as e:
        logger.error(f"Erro ao consultar nvidia-smi: {e}")
    return None


def detect_apple_silicon():
    return platform.system() == "Darwin" and platform.machine() == "arm64"


def get_hardware_report():
    system_os = platform.system()
    ram_gb = round(psutil.virtual_memory().total / (1024**3), 1)
    cpu_cores = psutil.cpu_count(logical=True)
    disk_free_gb = round(shutil.disk_usage(BASE_DIR).free / (1024**3), 1)

    gpu = detect_nvidia_gpu()
    is_mac_m1 = detect_apple_silicon()

    # Determine system tier
    if is_mac_m1:
        if ram_gb >= 16:
            tier = "Ultra"
            reason = "Apple Silicon com Memória Unificada ideal."
        else:
            tier = "High"
            reason = "Apple Silicon de 8GB. Excelente performance de GPU, mas RAM restrita."
    elif gpu:
        if gpu["vram_gb"] >= 8 and ram_gb >= 16:
            tier = "Ultra"
            reason = f"GPU dedicada NVIDIA {gpu['name']} com {gpu['vram_gb']}GB VRAM e RAM abundante."
        elif gpu["vram_gb"] >= 6:
            tier = "High"
            reason = f"GPU dedicada NVIDIA {gpu['name']} com {gpu['vram_gb']}GB VRAM."
        else:
            tier = "Mid"
            reason = f"GPU NVIDIA de entrada {gpu['name']} com {gpu['vram_gb']}GB VRAM."
    else:
        if ram_gb >= 16:
            tier = "Mid"
            reason = "Execução por CPU. Memória RAM ideal para rodar modelos leves."
        elif ram_gb >= 8:
            tier = "Low"
            reason = "Execução por CPU com RAM básica. Recomenda-se modelos ultraleves."
        else:
            tier = "Critico"
            reason = "Memória RAM extremamente baixa para IA local (menos de 8GB)."

    # Assess model compatibility
    models = [
        {
            "id": "qwen2:1.5b",
            "name": "Qwen 2 (1.5B)",
            "size": "900 MB",
            "required_ram": 4,
            "status": "excellent" if tier in ("Ultra", "High", "Mid") else "good",
            "status_label": "Excelente" if tier in ("Ultra", "High", "Mid") else "Bom",
            "speed_label": "🚀 Ultrarrápido (>30 tokens/s)"
            if tier in ("Ultra", "High")
            else "⚡ Rápido (~15 tokens/s)"
            if tier == "Mid"
            else "⚠️ Aceitável (~5-8 tokens/s)",
        },
        {
            "id": "phi3:3.8b",
            "name": "Phi 3 (3.8B)",
            "size": "2.2 GB",
            "required_ram": 6,
            "status": "excellent"
            if tier in ("Ultra", "High")
            else "good"
            if tier == "Mid"
            else "slow"
            if tier == "Low"
            else "unsupported",
            "status_label": "Excelente"
            if tier in ("Ultra", "High")
            else "Bom"
            if tier == "Mid"
            else "Lento"
            if tier == "Low"
            else "Não recomendado",
            "speed_label": "🚀 Ultrarrápido (>20 tokens/s)"
            if tier in ("Ultra", "High")
            else "⚡ Rápido (~5-10 tokens/s)"
            if tier == "Mid"
            else "⚠️ Lento (~2-4 tokens/s)"
            if tier == "Low"
            else "❌ Risco de travamento",
        },
        {
            "id": "llama3:latest",
            "name": "Llama 3 (8B)",
            "size": "4.7 GB",
            "required_ram": 12,
            "status": "excellent" if tier in ("Ultra", "High") else "slow" if tier == "Mid" else "unsupported",
            "status_label": "Excelente" if tier in ("Ultra", "High") else "Lento" if tier == "Mid" else "Incompatível",
            "speed_label": "🚀 Excelente (>15 tokens/s)"
            if tier in ("Ultra", "High")
            else "⚠️ Lento (~1-3 tokens/s)"
            if tier == "Mid"
            else "❌ Incompatível (Lentidão extrema)",
        },
        {
            "id": "gemma2:latest",
            "name": "Gemma 2 (9B)",
            "size": "5.5 GB",
            "required_ram": 14,
            "status": "excellent" if tier in ("Ultra", "High") else "slow" if tier == "Mid" else "unsupported",
            "status_label": "Excelente" if tier in ("Ultra", "High") else "Lento" if tier == "Mid" else "Incompatível",
            "speed_label": "🚀 Excelente (>12 tokens/s)"
            if tier in ("Ultra", "High")
            else "⚠️ Lento (~1-2 tokens/s)"
            if tier == "Mid"
            else "❌ Incompatível (Lentidão extrema)",
        },
    ]

    # Select best model recommendation
    if tier == "Ultra":
        recommended_model = "llama3:latest"
        recommended_reason = "Seu computador suporta perfeitamente o Llama 3 (8B) com aceleração gráfica."
    elif tier == "High":
        recommended_model = "phi3:3.8b"
        recommended_reason = "Seu setup tem excelente GPU mas RAM restrita, o Phi 3 (3.8B) rodará de forma impecável."
    elif tier == "Mid":
        recommended_model = "phi3:3.8b"
        recommended_reason = "Sem aceleração gráfica ideal. O Phi 3 em CPU apresenta ótimo equilíbrio de qualidade."
    else:
        recommended_model = "qwen2:1.5b"
        recommended_reason = "Recursos de RAM modestos. O modelo Qwen 2 (1.5B) é superleve e rápido."

    return {
        "os": system_os,
        "ram_gb": ram_gb,
        "cpu_cores": cpu_cores,
        "disk_free_gb": disk_free_gb,
        "gpu": gpu,
        "apple_silicon": is_mac_m1,
        "tier": tier,
        "reason": reason,
        "models": models,
        "recommended_model": recommended_model,
        "recommended_reason": recommended_reason,
    }
