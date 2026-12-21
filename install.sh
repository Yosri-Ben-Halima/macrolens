#!/usr/bin/env bash
# Install and run MacroLens on Linux without sudo: ./install.sh  (PORT=9000 ./install.sh for another port)
# Python 3.12 comes from uv; Node 22 is downloaded into .node/ when the system has none or an older one.
set -euo pipefail
cd "$(dirname "$0")"

export PATH="$HOME/.local/bin:$PWD/.node/bin:$PATH"

if ! command -v uv >/dev/null; then
  echo "Installing uv into ~/.local/bin ..."
  if command -v curl >/dev/null; then curl -LsSf https://astral.sh/uv/install.sh | sh
  elif command -v wget >/dev/null; then wget -qO- https://astral.sh/uv/install.sh | sh
  else echo "Please install curl or wget first (needed to download uv)." >&2; exit 1
  fi
fi

node_ok() {
  command -v node >/dev/null || return 1
  local major minor
  IFS=. read -r major minor _ <<<"$(node -v | tr -d v)"
  (( major > 22 || (major == 22 && minor >= 12) ))
}
if ! node_ok; then
  echo "Node 22.12+ not found; downloading Node 22 into .node/ ..."
  rm -rf .node
  uvx nodeenv --prebuilt --node=22.12.0 .node
  node_ok || { echo "Node setup failed." >&2; exit 1; }
fi

echo "Installing Python and frontend dependencies ..."
uv sync --locked --no-dev
npm --prefix apps/web ci --no-audit --no-fund
npm --prefix apps/web run build

[ -f .env ] || cp .env.example .env  # add OPENROUTER_API_KEY there to enable Ask

port="${PORT:-8000}"
echo "MacroLens is starting at http://127.0.0.1:$port (Ctrl+C to stop)"
# Open the default browser once the server accepts connections (desktop sessions only).
if command -v xdg-open >/dev/null && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
  ( for _ in $(seq 120); do
      sleep 1
      if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then xdg-open "http://127.0.0.1:$port" >/dev/null 2>&1; break; fi
    done ) &
fi
exec uv run --no-dev uvicorn apps.api.app.main:app --host 127.0.0.1 --port "$port"
