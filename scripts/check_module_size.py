"""Verifica o limite de modularidade do SDD Geral (MOD-01–MOD-03).

Nenhum arquivo de código-fonte pode ter mais de 500 linhas físicas
(linhas em branco e comentários contam, de propósito: a métrica é
reproduzível com ``wc -l``, sem ferramenta especial). Arquivos entre
400 e 500 linhas entram na lista de vigilância (aviso).

Uso:
    python scripts/check_module_size.py [--root DIR]

Saída: código 0 se tudo estiver dentro do limite; código 1 se algum
arquivo passar de 500 linhas.

Só biblioteca padrão — roda igual no CI e na máquina do dev.
"""

import argparse
import os
import sys

MAX_LINES = 500
WARN_LINES = 400
CHECK_EXTENSIONS = {".py", ".js", ".html", ".css"}

# Caminhos excluídos (SDD Geral §6.1.1): arquivos gerados, documentação,
# dados de configuração e fixtures de teste. Nada é excluído "na mão":
# a lista de exclusões vive aqui.
EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".pytest_cache",
    "uploads",
    "posts",
    # Saídas geradas do empacotamento (SPEC-12): o PyInstaller gera
    # milhares de arquivos (incl. HTML de 194 mil linhas) que não são
    # código-fonte do projeto.
    "build",
    "dist",
}
EXCLUDED_FILES = {
    ".coverage",
    "package-lock.json",
    "poetry.lock",
    "Pipfile.lock",
    "requirements.lock",
}
EXCLUDED_SUFFIXES = (".min.js", ".min.css")


def _is_excluded(path: str) -> bool:
    parts = path.replace(os.sep, "/").split("/")
    if any(part in EXCLUDED_DIRS for part in parts):
        return True
    name = parts[-1]
    if name in EXCLUDED_FILES:
        return True
    return name.endswith(EXCLUDED_SUFFIXES)


def _count_lines(path: str) -> int:
    with open(path, "rb") as f:
        return sum(1 for _ in f)


def check(root: str):
    """Percorre o repositório e retorna (violations, warnings, largest)."""
    violations = []
    warnings = []
    largest = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDED_DIRS]
        for filename in filenames:
            _, ext = os.path.splitext(filename)
            if ext not in CHECK_EXTENSIONS:
                continue
            path = os.path.join(dirpath, filename)
            rel = os.path.relpath(path, root)
            if _is_excluded(rel):
                continue
            lines = _count_lines(path)
            largest.append((lines, rel))
            if lines > MAX_LINES:
                violations.append((lines, rel))
            elif lines >= WARN_LINES:
                warnings.append((lines, rel))
    largest.sort(reverse=True)
    return violations, warnings, largest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Verifica o limite de 500 linhas por módulo (SDD Geral §6.1).")
    parser.add_argument(
        "--root",
        default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        help="Raiz do repositório (padrão: pai da pasta scripts/)",
    )
    args = parser.parse_args(argv)

    violations, warnings, largest = check(args.root)

    print(f"{'Linhas':>7}  Arquivo")
    print(f"{'------':>7}  {'-' * 40}")
    for lines, rel in largest[:15]:
        print(f"{lines:>7}  {rel}")

    if warnings:
        print(f"\nVigilância ({WARN_LINES}–{MAX_LINES} linhas — dividir na próxima mudança):")
        for lines, rel in sorted(warnings):
            print(f"  {lines}  {rel}")

    if violations:
        print(f"\nERRO: {len(violations)} arquivo(s) acima de {MAX_LINES} linhas:")
        for lines, rel in sorted(violations):
            print(f"  {lines}  {rel}")
        return 1

    print(f"\nOK: nenhum arquivo acima de {MAX_LINES} linhas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
