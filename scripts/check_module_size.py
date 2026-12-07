#!/usr/bin/env python3
"""Verifica o tamanho dos módulos do Pulse (SDD Geral §6.1, SPEC-09).

Percorre o repositório a partir da raiz, conta as linhas físicas totais
de cada arquivo de código-fonte (`.py`, `.js`, `.html`, `.css`) e falha
com código 1 se qualquer arquivo passar de 500 linhas. Arquivos entre
400 e 500 linhas são listados como aviso (vigilância, SDD §6.1 MOD-02).

Exclusões (SDD §6.1.1): arquivos gerados (relatórios de cobertura,
lockfiles, artefatos minificados), documentação, dados de configuração,
fixtures de teste e migrações geradas. A lista vive aqui — nada é
excluído "na mão".

Uso:
    python scripts/check_module_size.py [--root DIR] [--limit N]
"""

import argparse
import sys
from pathlib import Path

DEFAULT_LIMIT = 500
WATCH_LIMIT = 400

# Extensões contadas como código-fonte.
COUNTED_SUFFIXES = {".py", ".js", ".html", ".css"}

# Diretórios ignorados em qualquer nível (dependências, VCS, caches).
EXCLUDED_ANY_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
}

# Diretórios ignorados só na raiz do repositório (dados gerados em runtime).
EXCLUDED_ROOT_DIRS = {
    "uploads",
    "bin",
    "logs",
    "posts",
    "models",
}

# Arquivos ignorados (gerados, cobertura, lockfiles, minificados, dados).
EXCLUDED_FILES = {
    ".coverage",
    "requirements.lock",
    "package-lock.json",
    "poetry.lock",
    "Pipfile.lock",
}

EXCLUDED_SUFFIXES = {".min.js", ".min.css", ".lock"}


def _is_excluded(path: Path, root: Path) -> bool:
    """True se o arquivo não deve entrar na medição."""
    if path.name in EXCLUDED_FILES:
        return True
    if any(path.name.endswith(suffix) for suffix in EXCLUDED_SUFFIXES):
        return True
    parts = path.relative_to(root).parts[:-1]
    if parts and parts[0] in EXCLUDED_ROOT_DIRS:
        return True
    return any(part in EXCLUDED_ANY_DIRS for part in parts)


def collect_files(root: Path) -> list[Path]:
    """Todos os arquivos de código-fonte do repositório, sem os excluídos."""
    found = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix not in COUNTED_SUFFIXES:
            continue
        if _is_excluded(path, root):
            continue
        found.append(path)
    return found


def count_lines(path: Path) -> int:
    """Linhas físicas totais do arquivo (cada quebra de linha = 1 linha)."""
    with open(path, "rb") as f:
        return sum(1 for _ in f)


def check(root: Path, limit: int) -> int:
    """Mede os arquivos e imprime o relatório. Retorna 1 se houver violação."""
    files = collect_files(root)
    measured = [(count_lines(path), path.relative_to(root)) for path in files]
    measured.sort(key=lambda item: item[0], reverse=True)

    over_limit = [(n, p) for n, p in measured if n > limit]
    watch = [(n, p) for n, p in measured if WATCH_LIMIT <= n <= limit]

    print(f"Arquivos medidos: {len(measured)} (limite: {limit} linhas)")
    print(f"{'linhas':>6}  arquivo")
    for lines, path in measured[:15]:
        flag = "  <-- ACIMA DO LIMITE" if lines > limit else ""
        print(f"{lines:>6}  {path}{flag}")

    if watch:
        print(f"\nVigilância ({WATCH_LIMIT}–{limit} linhas, dividir na próxima mudança):")
        for lines, path in watch:
            print(f"  {lines:>6}  {path}")

    if over_limit:
        print(f"\nFALHOU: {len(over_limit)} arquivo(s) acima de {limit} linhas:")
        for lines, path in over_limit:
            print(f"  {lines:>6}  {path}")
        return 1

    print("\nOK: nenhum arquivo acima do limite.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Raiz do repositório (padrão: pai do diretório scripts/).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help=f"Limite rígido de linhas (padrão: {DEFAULT_LIMIT}).",
    )
    args = parser.parse_args(argv)
    return check(args.root.resolve(), args.limit)


if __name__ == "__main__":
    sys.exit(main())
