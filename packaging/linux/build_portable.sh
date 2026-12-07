#!/usr/bin/env bash
# Constrói a versão portátil do Pulse para Linux (SPEC-12).
# Uso (a partir da raiz do repo):
#   bash packaging/linux/build_portable.sh [versão]
# Saída: Pulse-<versão>-linux-portable.zip (bundle + marcador `portable`
# + pasta data/ vazia). Sem internet na máquina do usuário: basta
# descompactar e rodar ./Pulse/Pulse.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="${1:-$(python3 -c "from app import __version__; print(__version__)")}"
DIST="$ROOT/dist/Pulse"
OUT="$ROOT/Pulse-${VERSION}-linux-portable.zip"

cd "$ROOT"
if ! python3 -c "import PyInstaller" 2>/dev/null; then
  python3 -m pip install -q pyinstaller==6.22.0
fi
python3 -m PyInstaller pulse.spec --noconfirm --clean

# Modo portátil: marcador + pasta data/ ao lado do executável.
touch "$DIST/portable"
mkdir -p "$DIST/data"

# Tamanho do pacote (SPEC-12, item 9: orçamento de 350 MB).
SIZE_MB=$(du -sm "$DIST" | cut -f1)
echo "Tamanho do bundle Linux: ${SIZE_MB} MB (orçamento: 350 MB)"
if [ "$SIZE_MB" -gt 350 ]; then
  echo "AVISO: bundle acima do orçamento de 350 MB — registrar o motivo na release."
fi

rm -f "$OUT"
(cd "$ROOT/dist" && zip -qr "$OUT" Pulse)
echo "Portátil Linux gerado: $OUT"
