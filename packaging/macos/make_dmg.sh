#!/usr/bin/env bash
# Cria o .app e o .dmg do Pulse no macOS (SPEC-12).
# Uso (a partir da raiz do repo, num Mac):
#   bash packaging/macos/make_dmg.sh [versão]
# Saída: Pulse-<versão>.dmg (arrastar Pulse.app para Aplicativos) e
# Pulse-<versão>-mac.zip (versão portátil, com o .app).
# Assinatura/notarização (quando houver certificado Developer ID):
#   export APPLE_DEVELOPER_ID="Developer ID Application: ..."
#   export APPLE_NOTARY_PROFILE="pulse-notary"   # perfil do notarytool
# Sem certificado, o app sai sem assinatura e a release é marcada
# como "não assinada" — nunca se finge que está assinado.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="${1:-$(python3 -c "from app import __version__; print(__version__)")}"
APP_DIR="$ROOT/dist/Pulse.app"
DMG="$ROOT/Pulse-${VERSION}.dmg"
ZIP="$ROOT/Pulse-${VERSION}-mac.zip"

if [ "$(uname)" != "Darwin" ]; then
  echo "make_dmg.sh só roda no macOS." >&2
  exit 1
fi

cd "$ROOT"
if ! python3 -c "import PyInstaller" 2>/dev/null; then
  python3 -m pip install -q pyinstaller==6.22.0
fi
# O identificador do bundle vai no Info.plist abaixo (CFBundleIdentifier):
# passá-lo como --osx-bundle-identifier junto com o pulse.spec faz o
# PyInstaller recusar ("makespec options not valid when a .spec file
# is given") e quebra o build no macOS.
python3 -m PyInstaller pulse.spec --noconfirm --clean

# Monta o .app a partir do bundle onedir.
rm -rf "$APP_DIR"
mkdir -p "$APP_DIR/Contents/MacOS" "$APP_DIR/Contents/Resources"
cp -r "$ROOT/dist/Pulse/"* "$APP_DIR/Contents/MacOS/"
cp "$APP_DIR/Contents/MacOS/Pulse" "$APP_DIR/Contents/MacOS/Pulse-bin" 2>/dev/null || true
cat > "$APP_DIR/Contents/Info.plist" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Pulse</string>
  <key>CFBundleDisplayName</key><string>Pulse</string>
  <key>CFBundleIdentifier</key><string>com.iquitim.pulse</string>
  <key>CFBundleVersion</key><string>${VERSION}</string>
  <key>CFBundleShortVersionString</key><string>${VERSION}</string>
  <key>CFBundleExecutable</key><string>Pulse</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
</dict>
</plist>
EOF

# Assinatura + notarização (só com certificado configurado).
if [ -n "${APPLE_DEVELOPER_ID:-}" ]; then
  echo "Assinando com Developer ID..."
  find "$APP_DIR" -type f -perm +111 -exec codesign --force --options runtime --sign "$APPLE_DEVELOPER_ID" {} \; || true
  codesign --force --deep --options runtime --sign "$APPLE_DEVELOPER_ID" "$APP_DIR"
  codesign --verify --verbose "$APP_DIR"
fi

# DMG (arrastar para Aplicativos).
STAGE="$(mktemp -d)"
cp -r "$APP_DIR" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f "$DMG"
hdiutil create -volname "Pulse ${VERSION}" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
rm -rf "$STAGE"

if [ -n "${APPLE_NOTARY_PROFILE:-}" ]; then
  echo "Notarizando..."
  xcrun notarytool submit "$DMG" --keychain-profile "$APPLE_NOTARY_PROFILE" --wait
  xcrun stapler staple "$DMG"
fi

# Portátil: o .app num ZIP.
rm -f "$ZIP"
(cd "$ROOT/dist" && zip -qr "$ZIP" Pulse.app)
echo "DMG gerado: $DMG"
echo "Portátil macOS gerado: $ZIP"
