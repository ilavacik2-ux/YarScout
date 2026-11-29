#!/usr/bin/env bash
cd "$(dirname "$0")"
echo "⚡ Запуск YarScout WebApp на http://localhost:5055..."
python3 -m http.server 5055 --directory webapp
