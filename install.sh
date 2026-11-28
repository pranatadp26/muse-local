#!/usr/bin/env bash
# muse-local installer: local agent CLI like Claude Code, powered by Muse via muse-cli.
# Usage: curl -fsSL https://raw.githubusercontent.com/pranatadp26/muse-local/main/install.sh | bash
set -u

REPO_URL="${MUSE_LOCAL_REPO:-https://github.com/pranatadp26/muse-local.git}"
BIN_NAME="muse-local"

fail() { echo "install failed: $1" >&2; exit 1; }

command -v curl >/dev/null || fail "curl not found"

if ! command -v uv >/dev/null; then
  echo "installing uv"
  curl -fsSL https://astral.sh/uv/install.sh | sh || fail "uv install failed"
  export PATH="$HOME/.local/bin:$PATH"
fi
command -v uv >/dev/null || fail "uv not found after install"

echo "installing $BIN_NAME with uv (from $REPO_URL)"
uv tool install --upgrade "git+$REPO_URL" || fail "uv tool install failed"

echo
echo "muse-local is installed. It needs a logged-in muse-cli first."
echo "  1. Install muse-cli from https://github.com/pranatadp26/muse-cli-ungoogled-chromium"
echo "  2. muse-cli auth export --browser ungoogled-chromium"
echo "  3. muse-cli status"
echo "Then:"
echo "  muse-local doctor"
echo "  muse-local run \"tambah fungsi greet() ke app.py dan buat testnya\""
echo "  muse-local bg \"jalanin test suite dan perbaiki yang gagal\""
echo "  muse-local jobs"
echo
echo "Full write-up: https://github.com/pranatadp26/muse-local"
