#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then PY=python3; elif command -v python >/dev/null 2>&1; then PY=python; else
  echo "Python is not installed. Get it from https://www.python.org/downloads/"; exit 1; fi
"$PY" install.py --if-needed
"$PY" main.py --add "$@"
