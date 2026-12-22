#!/bin/sh
set -eu
lab="${HOME:?}/CodeVerify-Lab"
if [ ! -x "$lab/.venv/bin/python" ] || [ ! -d "$lab/inbox" ] || [ -L "$lab/inbox" ] || [ -L "$lab" ] || [ -L "$lab/.venv" ]; then
  echo "请先在项目中运行 python3 -IB prepare.py 创建实验环境。" >&2
  exit 2
fi
exec "$lab/.venv/bin/python" -IB ./portable.py mcp
