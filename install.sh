#!/usr/bin/env bash
# CrewCut installer for macOS and Linux (beta). Run:  bash install.sh [options]
# It installs what is missing (Homebrew on macOS; apt, dnf or pacman on Linux), then runs install.py, which does the
# rest. Options are passed to install.py: --skills core|none, --with-earshot, --no-claude-md, --no-deps, --check,
# --uninstall. Safe to run again to update.
set -u
cd "$(dirname "$0")" || exit 1

have() { command -v "$1" >/dev/null 2>&1; }

find_python() {
  for c in python3.13 python3.12 python3.11 python3.10 python3; do
    if have "$c" && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
      echo "$c"; return 0
    fi
  done
  return 1
}

node_ok() {
  have node && node -e 'process.exit(parseInt(process.versions.node) >= 22 ? 0 : 1)' 2>/dev/null
}

echo "CrewCut for $(uname -s) (beta)"
echo
echo "== Programs"
missing=()
have git || missing+=(git)
node_ok || missing+=(node)
have ffmpeg || missing+=(ffmpeg)
PY="$(find_python)" || missing+=(python)

if [ ${#missing[@]} -gt 0 ]; then
  echo "   missing: ${missing[*]}"
  case "$(uname -s)" in
    Darwin)
      if ! have brew; then
        echo "   ! Install Homebrew first (https://brew.sh), then run this again."; exit 1
      fi
      pkgs=()
      for m in "${missing[@]}"; do
        case "$m" in python) pkgs+=(python@3.12) ;; *) pkgs+=("$m") ;; esac
      done
      brew install "${pkgs[@]}"
      if have node && ! node_ok; then brew upgrade node || true; fi
      ;;
    *)
      if have apt-get; then
        sudo apt-get update && sudo apt-get install -y git ffmpeg python3 python3-venv python3-pip nodejs npm
      elif have dnf; then
        sudo dnf install -y git ffmpeg python3 nodejs npm
      elif have pacman; then
        sudo pacman -S --needed --noconfirm git ffmpeg python nodejs npm
      else
        echo "   ! Install these with your package manager, then run this again: ${missing[*]}"; exit 1
      fi
      ;;
  esac
  hash -r
  PY="$(find_python)" || { echo "   ! Python 3.10 or newer is still missing."; exit 1; }
  node_ok || echo "   ! Node.js 22 or newer is needed (HyperFrames, the renderer). Your package manager may ship an older one:
     install the current LTS from https://nodejs.org or with nvm, then run this again."
else
  echo "   git, node $(node --version), ffmpeg, $PY: found"
fi

exec "$PY" install.py "$@"
