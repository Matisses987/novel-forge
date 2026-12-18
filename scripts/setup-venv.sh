#!/usr/bin/env bash
set -euo pipefail

# Create an isolated Python virtual environment for Novel Forge outside the
# plugin directory so Antigravity's plugin watcher does not scan thousands of
# third-party package files.
SCRIPT_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
PLUGIN_DIR="$(cd -P "$SCRIPT_DIR/.." >/dev/null 2>&1 && pwd)"
REQ_FILE="$PLUGIN_DIR/requirements.txt"
VENV_DIR="${1:-${XDG_DATA_HOME:-$HOME/.local/share}/novel-forge/.venv}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required (Python 3.10+)." >&2
  exit 1
fi

mkdir -p "$(dirname "$VENV_DIR")"

if python3 -m venv "$VENV_DIR" 2>/dev/null; then
  "$VENV_DIR/bin/pip" install --upgrade pip
  "$VENV_DIR/bin/pip" install -r "$REQ_FILE"
else
  echo "Standard 'python3 -m venv' failed (often missing python3-venv on Debian/Ubuntu)."
  echo "Falling back to 'python3 -m venv --without-pip' + 'pip3 --python'..."
  rm -rf "$VENV_DIR"
  if ! command -v pip3 >/dev/null 2>&1; then
    echo "Error: pip3 not found. Install python3-venv or python3-pip and retry." >&2
    exit 1
  fi
  python3 -m venv --without-pip "$VENV_DIR"
  pip3 --python "$VENV_DIR/bin/python" install -r "$REQ_FILE"
fi

echo "Done. Virtualenv ready at: $VENV_DIR"
"$PLUGIN_DIR/bin/novel-forge" doctor
