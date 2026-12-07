#!/usr/bin/env bash
# Constrói o AppImage do Pulse (versão portátil Linux, SPEC-12).
# Uso (a partir da raiz do repo):
#   bash packaging/linux/build_appimage.sh [versão]
# Saída: Pulse-<versão>-x86_64.AppImage — marcar como executável e rodar.
# Baixa o appimagetool oficial na primeira execução (cache em /tmp).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="${1:-$(python3 -c "from app import __version__; print(__version__)")}"
APPDIR="$ROOT/build/Pulse.AppDir"
APPIMAGE="$ROOT/Pulse-${VERSION}-x86_64.AppImage"
TOOL=/tmp/appimagetool-x86_64.AppImage

cd "$ROOT"
if ! python3 -c "import PyInstaller" 2>/dev/null; then
  python3 -m pip install -q pyinstaller==6.22.0
fi
python3 -m PyInstaller pulse.spec --noconfirm --clean

if [ ! -x "$TOOL" ]; then
  echo "Baixando appimagetool..."
  curl -L -o "$TOOL" https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x "$TOOL"
fi

rm -rf "$APPDIR" && mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/applications"
cp -r "$ROOT/dist/Pulse/"* "$APPDIR/usr/bin/"
# Ícone 256x256 no topo do AppDir (+ .DirIcon): sem ele o appimagetool
# avisa que o AppImage sai sem ícone — e versões futuras recusam o build.
cp "$ROOT/packaging/linux/pulse.png" "$APPDIR/pulse.png"
cp "$APPDIR/pulse.png" "$APPDIR/.DirIcon"
cat > "$APPDIR/Pulse.desktop" << EOF
[Desktop Entry]
Name=Pulse
Comment=Agendamento e publicação em redes sociais com IA
Exec=Pulse
Icon=pulse
Terminal=false
Type=Application
Categories=Network;
EOF
cp "$APPDIR/Pulse.desktop" "$APPDIR/usr/share/applications/pulse.desktop"
cat > "$APPDIR/AppRun" << 'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/Pulse" "$@"
EOF
chmod +x "$APPDIR/AppRun"
touch "$APPDIR/usr/bin/portable"
mkdir -p "$APPDIR/usr/bin/data"

ARCH=x86_64 "$TOOL" "$APPDIR" "$APPIMAGE"
echo "AppImage gerado: $APPIMAGE ($(du -h "$APPIMAGE" | cut -f1))"
