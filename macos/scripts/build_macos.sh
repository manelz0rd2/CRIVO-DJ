#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PYINSTALLER_CONFIG_DIR="${PYINSTALLER_CONFIG_DIR:-$ROOT/.pyinstaller-cache}"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "Este build precisa ser executado no macOS." >&2
  exit 1
fi

PYTHON="${CRIVO_PYTHON:-python3}"
"$PYTHON" -c 'import sys; assert (3, 11) <= sys.version_info[:2] < (3, 13), "Use Python 3.11 ou 3.12"'
"$PYTHON" -m pip install -r requirements.txt pyinstaller
"$PYTHON" "$ROOT/scripts/prepare_deno.py"
DIST_DIR="${CRIVO_DIST_DIR:-$ROOT/dist}"
rm -rf build
mkdir -p "$DIST_DIR"

ICON_ARGS=()
if [[ -f "$ROOT/Assets/CRIVO-DJ.png" ]]; then
  mkdir -p "$ROOT/build"
  "$PYTHON" - "$ROOT/Assets/CRIVO-DJ.png" "$ROOT/build/CRIVO-DJ.icns" <<'PYICON'
import sys
from PIL import Image

with Image.open(sys.argv[1]) as icon:
    icon.convert("RGBA").save(sys.argv[2], format="ICNS")
PYICON
  ICON_ARGS=(--icon "$ROOT/build/CRIVO-DJ.icns")
fi

"$PYTHON" -m PyInstaller \
  --noconfirm \
  --clean \
  --onedir \
  --distpath "$DIST_DIR" \
  --name "crivo-spotdl-helper" \
  --collect-all spotdl \
  --collect-all pykakasi \
  --collect-all ytmusicapi \
  --collect-all yt_dlp \
  --collect-all imageio_ffmpeg \
  --collect-data crivo_dj \
  "$ROOT/spotdl_helper.py"

"$PYTHON" -m PyInstaller \
  --noconfirm \
  --clean \
  --windowed \
  --distpath "$DIST_DIR" \
  --name "CRIVO DJ" \
  --osx-bundle-identifier "com.manelz0rd.crivodj" \
  "${ICON_ARGS[@]}" \
  --add-data "$DIST_DIR/crivo-spotdl-helper:spotdl-runtime" \
  --add-data "$ROOT/src/crivo_dj/resources:crivo_dj/resources" \
  --add-binary "$ROOT/vendor/deno:imageio_ffmpeg/binaries" \
  --collect-all yt_dlp_ejs \
  --collect-all pyrekordbox \
  --collect-all sqlcipher3 \
  --collect-all mutagen \
  --collect-all yt_dlp \
  --collect-all imageio_ffmpeg \
  --paths "$ROOT/src" \
  "$ROOT/launcher.py"

"$PYTHON" - "$DIST_DIR/CRIVO DJ.app/Contents/Info.plist" <<'PYPLIST'
import plistlib
import sys
from pathlib import Path

path = Path(sys.argv[1])
info = plistlib.loads(path.read_bytes())
info.update(CFBundleShortVersionString="0.11.0-beta.2", CFBundleVersion="11", LSMinimumSystemVersion="14.0")
path.write_bytes(plistlib.dumps(info))
PYPLIST
codesign --force --deep --sign - "$DIST_DIR/CRIVO DJ.app"
codesign --verify --deep --strict "$DIST_DIR/CRIVO DJ.app"

DMG_ROOT="$ROOT/build/dmg"
rm -rf "$DMG_ROOT"
mkdir -p "$DMG_ROOT"
ditto "$DIST_DIR/CRIVO DJ.app" "$DMG_ROOT/CRIVO DJ.app"
ln -s /Applications "$DMG_ROOT/Applications"
rm -f "$DIST_DIR/CRIVO-DJ-macOS.dmg"
hdiutil create -volname "CRIVO DJ" -srcfolder "$DMG_ROOT" -ov -format UDZO "$DIST_DIR/CRIVO-DJ-macOS.dmg"

echo "Aplicativo criado em: $DIST_DIR/CRIVO DJ.app"
echo "Imagem de instalação criada em: $DIST_DIR/CRIVO-DJ-macOS.dmg"

