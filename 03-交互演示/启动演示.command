#!/bin/zsh
set -eu
cd -- "${0:A:h:h}"
export GRADIO_ANALYTICS_ENABLED=False
if [[ ! -x .venv/bin/python ]]; then
  echo '未找到本项目的 Python 环境，请按 README 的环境准备步骤安装。'
  exit 1
fi
exec .venv/bin/python app.py --open
