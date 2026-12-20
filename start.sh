#!/bin/sh
# Instala o Node se faltar (macOS com Homebrew) e abre o app.
cd "$(dirname "$0")" || exit 1
if ! command -v npm >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then brew install node || exit 1
  else echo "Instale o Node.js 22.12+ (https://nodejs.org) e rode de novo."; exit 1; fi
fi
exec npm start
