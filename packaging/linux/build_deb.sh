#!/usr/bin/env bash
# Constrói o pacote .deb do Pulse para Ubuntu/Debian (SPEC-12).
# Uso (a partir da raiz do repo):
#   bash packaging/linux/build_deb.sh [versão]
# Saída: pulse_<versão>_amd64.deb — instala em /opt/pulse, com atalho
# no menu de aplicativos e o comando `pulse` no PATH.
# Requer: dpkg-deb (presente em qualquer Ubuntu/Debian).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="${1:-$(python3 -c "from app import __version__; print(__version__)")}"
STAGE="$ROOT/build/deb-stage"
DEB="$ROOT/pulse_${VERSION}_amd64.deb"

cd "$ROOT"
if ! python3 -c "import PyInstaller" 2>/dev/null; then
  python3 -m pip install -q pyinstaller==6.22.0
fi
python3 -m PyInstaller pulse.spec --noconfirm --clean

rm -rf "$STAGE" && mkdir -p "$STAGE/opt/pulse" "$STAGE/usr/share/applications" "$STAGE/usr/bin" "$STAGE/DEBIAN"
cp -r "$ROOT/dist/Pulse/"* "$STAGE/opt/pulse/"

cat > "$STAGE/DEBIAN/control" << EOF
Package: pulse
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: amd64
Maintainer: Pulse Open Source <https://github.com/Iquitim/pulse>
Description: Pulse — agendamento e publicação em redes sociais com IA
 Plataforma self-hosted para gerar, agendar e publicar posts em
 Bluesky, Twitter/X e Threads, com modelos locais (Ollama) ou remotos.
EOF

cat > "$STAGE/usr/share/applications/pulse.desktop" << EOF
[Desktop Entry]
Name=Pulse
Comment=Agendamento e publicação em redes sociais com IA
Exec=/opt/pulse/Pulse
Icon=/opt/pulse/_internal/static/img/favicon.ico
Terminal=false
Type=Application
Categories=Utility;Network;
EOF

cat > "$STAGE/usr/bin/pulse" << EOF
#!/bin/sh
exec /opt/pulse/Pulse "\$@"
EOF
chmod +x "$STAGE/usr/bin/pulse"

# Permissões do pacote (dpkg-deb exige o diretório DEBIAN com 0755;
# o umask do ambiente pode criar diretórios com 0770).
find "$STAGE" -type d -exec chmod 755 {} +
find "$STAGE" -type f -exec chmod 644 {} +
chmod +x "$STAGE/usr/bin/pulse" "$STAGE/opt/pulse/Pulse"
find "$STAGE/opt/pulse" -type f -name "*.so*" -exec chmod 755 {} + 2>/dev/null || true

dpkg-deb --build "$STAGE" "$DEB"
echo ".deb gerado: $DEB ($(du -h "$DEB" | cut -f1))"
