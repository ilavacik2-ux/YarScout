#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
exec "${YARSCOUT_PYTHON:-./.venv/bin/python}" -m bot.main --web-only
