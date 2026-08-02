#!/bin/bash

# 启动儿童吃药换尿不湿提醒界面
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${SCRIPT_DIR}"

# 启动服务
echo "启动儿童吃药换尿不湿提醒界面..."
cd "${WORK_DIR}/childcare"
python3 -u web_ui.py --host 127.0.0.1 --port 8765
