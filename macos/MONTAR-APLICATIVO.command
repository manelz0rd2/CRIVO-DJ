#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

clear
echo "CRIVO DJ por MANELZ0RD"
echo "Montagem do aplicativo para macOS"
echo

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 não foi encontrado."
  echo "Instale o Python 3.12 em https://www.python.org/downloads/macos/ e execute este arquivo novamente."
  read -r -p "Pressione Enter para fechar."
  exit 1
fi

chmod +x scripts/build_macos.sh
./scripts/build_macos.sh

echo
echo "PRONTO"
echo "Abra a pasta dist. O arquivo CRIVO-DJ-macOS.dmg está pronto para testar."
open "$ROOT/dist"
read -r -p "Pressione Enter para fechar."
