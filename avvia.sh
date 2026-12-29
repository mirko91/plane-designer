#!/bin/sh
# Linux (experimental, not tested by the author): sh avvia.sh
cd "$(dirname "$0")" || exit 1
ENV="${XDG_DATA_HOME:-$HOME/.local/share}/plane-designer/env"
if [ ! -x "$ENV/bin/python" ] || ! cmp -s requirements.txt "$ENV/requirements.installed"; then
  PY=""
  for v in 3.13 3.12 3.11 3.14; do
    if command -v "python$v" >/dev/null 2>&1; then PY="python$v"; break; fi
  done
  if [ -z "$PY" ]; then echo "Python 3.11 to 3.14 is needed (with the venv module)."; exit 1; fi
  echo "First start: installing the libraries. This needs an internet connection and a few minutes."
  mkdir -p "$(dirname "$ENV")"
  "$PY" -m venv --clear "$ENV" && "$ENV/bin/python" -m pip install --upgrade pip -q && "$ENV/bin/python" -m pip install -r requirements.txt || { echo "Installation failed."; exit 1; }
  cp requirements.txt "$ENV/requirements.installed"
fi
exec "$ENV/bin/python" -m planedesigner
