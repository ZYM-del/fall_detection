#!/bin/bash

# 设置工作目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${SCRIPT_DIR}"
ALARM_CLIENT="${WORK_DIR}/emergency/build/alarm_mqtt_client"
MEDICAL_WEB_UI_PORT="${MEDICAL_WEB_UI_PORT:-8767}"
FALL_ENABLE_DISPLAY=1

LIGHTDM_STOPPED=0
CLEANUP_DONE=0
CHILD_PIDS=()

register_pid() {
    local pid="$1"
    if [ -n "${pid}" ]; then
        CHILD_PIDS+=("${pid}")
    fi
}

start_background() {
    local log_file="$1"
    shift
    "$@" > "${log_file}" 2>&1 &
    register_pid "$!"
}

cleanup() {
    if [ "${CLEANUP_DONE}" -eq 1 ]; then
        return
    fi
    CLEANUP_DONE=1
    trap - EXIT SIGINT SIGTERM
    echo -e "\n[通知] 脚本正在退出，正在安全关闭所有服务..."
    if [ "${#CHILD_PIDS[@]}" -gt 0 ]; then
        kill "${CHILD_PIDS[@]}" 2>/dev/null
        sleep 2
        for pid in "${CHILD_PIDS[@]}"; do
            if kill -0 "${pid}" 2>/dev/null; then
                kill -9 "${pid}" 2>/dev/null
            fi
        done
        wait "${CHILD_PIDS[@]}" 2>/dev/null
    fi
    if [ "${LIGHTDM_STOPPED}" -eq 1 ]; then
        echo "[通知] 正在重启显示服务..."
        sudo systemctl start lightdm.service
    fi
}

handle_signal() {
    echo -e "\n[通知] 收到退出信号，准备退出脚本..."
    cleanup
    exit 130
}

trap cleanup EXIT
trap handle_signal SIGINT SIGTERM

if sudo systemctl stop lightdm.service; then
    LIGHTDM_STOPPED=0
fi

echo "[启动] 正在查看mosquitto是否运行..."
if ! sudo ss -tunl | grep -q ":1883 "; 
then
    echo "[通知] mosquitto未运行,正在启动..."
    sudo systemctl start mosquitto
else
    echo "[通知] mosquitto已经在运行。"
fi

echo "[启动] 正在启动 llama-server..."
start_background "${WORK_DIR}/llama_server.log" /Odcp/llama.cpp/build/bin/llama-server -m /Odcp/OdAgent/models/qwen2.5-0.5b-instruct-q5_0.gguf -c 1024 -ngl 0 -t 4 -tb 4 --threads-http 1 --reasoning off --reasoning-format none

echo "[等待] 等待 llama-server 加载模型 (10秒)..."
sleep 10

echo "[启动] 正在启动 KWS, STT, TTS, Brain、管理页面和跌倒检测服务..."
echo "  启动 KWS 服务..."
start_background "${WORK_DIR}/kws_service.log" python3 -u "${WORK_DIR}/kws_service.py"
sleep 3

echo "  启动 STT 服务..."
start_background "${WORK_DIR}/stt_service.log" python3 -u "${WORK_DIR}/stt_service.py"
sleep 3

echo "  启动 TTS 服务..."
start_background "${WORK_DIR}/tts_service.log" python3 -u "${WORK_DIR}/tts_service.py"
sleep 3

echo "  启动 Brain 服务..."
start_background "${WORK_DIR}/brain_service.log" python3 -u "${WORK_DIR}/brain_service.py"
sleep 5

echo "  启动医疗提醒管理页面..."
start_background "${WORK_DIR}/medical_warning_web_ui.log" python3 -u "${WORK_DIR}/medical_warning/web_ui.py" --host 0.0.0.0 --port "${MEDICAL_WEB_UI_PORT}"
sleep 2

echo "  启动报警器服务..."
if [ -x "${ALARM_CLIENT}" ]; then
    start_background "${WORK_DIR}/alarm_mqtt_client.log" "${ALARM_CLIENT}"
else
    echo "  报警器未启动: ${ALARM_CLIENT} 不存在或不可执行"
fi
sleep 3

echo "  启动跌倒检测服务..."
start_background "${WORK_DIR}/focus_movenet_fall_detection.log" env FALL_ENABLE_DISPLAY="${FALL_ENABLE_DISPLAY}" python3 -u "${WORK_DIR}/focus_movenet_fall_detection.py"
sleep 3

echo "[完成] 所有服务已在后台运行！"
echo "你可以使用 'tail -f ${WORK_DIR}/llama_server.log' 等命令查看各服务日志。"
echo "医疗提醒管理页面: http://127.0.0.1:${MEDICAL_WEB_UI_PORT}/"
echo "跌倒检测显示模式: FALL_ENABLE_DISPLAY=${FALL_ENABLE_DISPLAY}"
echo "按 Ctrl+C 可以一键停止所有服务。"

# 挂起主进程，等待子进程
wait
