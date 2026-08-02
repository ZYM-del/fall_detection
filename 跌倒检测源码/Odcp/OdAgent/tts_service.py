import os
import sys
import sherpa_onnx
import sounddevice as sd
import paho.mqtt.client as mqtt
import numpy as np
import time
import queue
import threading
import json
import re
from pathlib import Path

# ================= 配置区 =================
# 模型路径
PROJECT_ROOT = Path(__file__).resolve().parent
MODEL_BASE = PROJECT_ROOT / "models" / "model_step_3"
ACOUSTIC_MODEL = str(MODEL_BASE / "model-steps-3.onnx")
VOCODER_MODEL = str(MODEL_BASE / "hifigan_v2.onnx")
LEXICON = str(MODEL_BASE / "lexicon.txt")
TOKENS = str(MODEL_BASE / "tokens.txt")
DICT_DIR = str(MODEL_BASE / "dict")
RULE_FSTS = ",".join([
    str(MODEL_BASE / "phone.fst"),
    str(MODEL_BASE / "date.fst"),
    str(MODEL_BASE / "number.fst"),
])

# MQTT 配置
MQTT_BROKER = "127.0.0.1"
MQTT_PORT = 1883
DEVICE_ID = os.getenv("AGENT_DEVICE_ID", "pi4-001")
TOPIC_TTS_CMD = f"agent/cmd/tts/{DEVICE_ID}"
TOPIC_TTS_EVT = f"agent/evt/tts/{DEVICE_ID}"
TOPIC_TTS_STATE = f"agent/state/tts/{DEVICE_ID}"

SPEAKER_DEVICE_ID = 0
OUTPUT_SAMPLE_RATE = 48000

# TTS 参数
SID = 0 # Matcha baker 模型通常是单说话人，所以 ID 是 0
SPEED = 1.0 # 语速 (1.0 为正常)
PAUSE_DURATION = 0.5 # 句间停顿 (秒)
DIRECT_PLAY_TEXT_LEN = 48
# ==========================================

class TTSService:
    def __init__(self):
        self.text_queue = queue.Queue()
        self.audio_queue = queue.Queue()
        self.is_running = True
        self.stop_requested = False
        self.current_session_id = None
        self.current_trace_id = None
        self.current_text = ""
        self.current_start_ts = 0
        self.output_device = self._resolve_output_device()
        
        # 标志位：当前是否有任务在处理中
        self.is_processing = False
        self.processing_lock = threading.Lock()

        self._init_tts()
        self._init_mqtt()

    def _resolve_output_device(self):
        try:
            devices = sd.query_devices()
            device = devices[SPEAKER_DEVICE_ID]
            print(f"[TTS] 使用固定扬声器设备: [{SPEAKER_DEVICE_ID}] {device['name']}")
            return SPEAKER_DEVICE_ID
        except Exception as e:
            print(f"[TTS] 查询扬声器设备出错: {e}")
        return SPEAKER_DEVICE_ID

    def _init_tts(self):
        print("正在加载 TTS 模型...")
        if not os.path.exists(ACOUSTIC_MODEL):
            print(f"错误: 找不到tts模型文件 {ACOUSTIC_MODEL}")
            sys.exit(1)
        if not os.path.exists(VOCODER_MODEL):
            print(f"错误: 找不到声码器模型文件 {VOCODER_MODEL}")
            sys.exit(1)
            
        try:
            offline_tts_config = sherpa_onnx.OfflineTtsConfig(
                model=sherpa_onnx.OfflineTtsModelConfig(
                    matcha=sherpa_onnx.OfflineTtsMatchaModelConfig(
                        acoustic_model=ACOUSTIC_MODEL,
                        vocoder=VOCODER_MODEL,
                        lexicon=LEXICON,
                        tokens=TOKENS,
                        dict_dir=DICT_DIR,
                    ),
                    provider="cpu",
                    debug=False,
                    num_threads=2 # Matcha 比较轻量，可以尝试 2 线程加速
                ),
                rule_fsts=RULE_FSTS, 
                max_num_sentences=1,
            )
            self.tts = sherpa_onnx.OfflineTts(offline_tts_config)
            print("TTS 模型加载成功！")
        except Exception as e:
            print(f"TTS 模型加载失败: {e}")
            sys.exit(1)

    def _resample_audio(self, samples, src_rate, target_rate):
        if src_rate == target_rate:
            return samples
        duration = len(samples) / src_rate
        target_len = int(duration * target_rate)
        indices = np.linspace(0, len(samples) - 1, target_len)
        resampled = np.interp(indices, np.arange(len(samples)), samples)
        return resampled.astype(np.float32)

    def _init_mqtt(self):
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="tts_service")
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        try:
            self.client.connect(MQTT_BROKER, MQTT_PORT, 60)
            self.client.loop_start()
            print("TTS 服务已连接到 MQTT Broker")
        except Exception as e:
            print(f"MQTT 连接失败: {e}")
            sys.exit(1)

    def _publish_state(self, status):
        payload = {
            "module": "tts",
            "device_id": DEVICE_ID,
            "status": status,
            "session_id": self.current_session_id,
            "trace_id": self.current_trace_id,
            "queue_len": self.text_queue.qsize(),
            "ts": int(time.time() * 1000),
        }
        self.client.publish(TOPIC_TTS_STATE, json.dumps(payload))

    def _publish_event(self, event, **kwargs):
        payload = {
            "event": event,
            "module": "tts",
            "device_id": DEVICE_ID,
            "session_id": self.current_session_id,
            "trace_id": self.current_trace_id,
            "ts": int(time.time() * 1000),
        }
        payload.update(kwargs)
        self.client.publish(TOPIC_TTS_EVT, json.dumps(payload))

    def _clear_queue(self, q):
        while True:
            try:
                q.get_nowait()
            except queue.Empty:
                break

    def on_connect(self, client, userdata, flags, reason_code, properties=None):
        if reason_code == 0:
            client.subscribe(TOPIC_TTS_CMD)
            print(f"已订阅主题: {TOPIC_TTS_CMD}")
            self._publish_state("ready")

    def on_message(self, client, userdata, msg):
        if msg.topic != TOPIC_TTS_CMD:
            return
        try:
            payload_raw = msg.payload.decode("utf-8", errors="ignore").strip()
            payload = json.loads(payload_raw)
            if not isinstance(payload, dict):
                print(f"[TTS] 非法命令载荷: {payload_raw}")
                return
            action = payload.get("action")
            if action == "speak":
                text = self._normalize_tts_text(payload.get("text", ""))
                if not text:
                    print("[TTS] speak 命令缺少 text")
                    return
                self.current_session_id = payload.get("session_id")
                self.current_trace_id = payload.get("trace_id")
                self.current_text = text
                self.current_start_ts = int(time.time() * 1000)
                self.stop_requested = False
                print(f"\n[收到TTS请求]: {text}")
                chunks = self._split_text(text)
                for chunk in chunks:
                    self.text_queue.put(chunk)
                self.text_queue.put(None)
                self._publish_state("playing")
            elif action == "stop":
                self.stop_requested = True
                self._clear_queue(self.text_queue)
                self._clear_queue(self.audio_queue)
                self.audio_queue.put(None)
                self._publish_state("stopping")
        except Exception as e:
            print(f"消息解析错误: {e}")
            self._publish_event("error", message=str(e))

    def _split_text(self, text):
        text = (text or "").strip()
        if not text:
            return []
        if len(text) <= DIRECT_PLAY_TEXT_LEN:
            return [text]
        pattern = r'([。？！?!；;])'
        parts = re.split(pattern, text)
        chunks = []
        current_chunk = ""
        for part in parts:
            if re.match(pattern, part):
                current_chunk += part
                chunks.append(current_chunk)
                current_chunk = ""
            else:
                current_chunk += part
        if current_chunk:
            chunks.append(current_chunk)
        return [c.strip() for c in chunks if c.strip()]

    def _normalize_tts_text(self, text):
        return (text or "").replace("：", "点").replace(":", "点")

    def worker_generate(self):
        """生成线程：从文本队列取字，生成音频"""
        while self.is_running:
            try:
                text = self.text_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if text is None:
                # 句子结束标记
                self.audio_queue.put(None)
                continue

            # print(f"  正在生成: '{text}' ...")
            try:
                if self.stop_requested:
                    continue
                start = time.time()
                audio = self.tts.generate(text, sid=SID, speed=SPEED)
                # print(f"  生成耗时: {time.time()-start:.3f}s")
                
                if len(audio.samples) > 0:
                    # 强制转换为 float32
                    samples_f32 = np.array(audio.samples, dtype=np.float32)
                    
                    # 关键修复：检查并归一化音频数值范围
                    # 如果模型输出的数值范围远大于 1.0 (比如 32767级别)，必须将其缩放到 [-1.0, 1.0]
                    # 否则 sounddevice (float32模式) 播放时会产生严重削峰和噪声
                    max_val = np.max(np.abs(samples_f32))
                    if max_val > 1.0:
                        # 使用 32768.0 进行缩放，或者直接除以 max_val 来最大化音量
                        # 这里为了防止破音，除以最大值或者 32768.0 都可以，我们采用安全的 32768.0
                        samples_f32 = samples_f32 / 32768.0
                    # 将采样率和音频数据一起放入队列
                    output_sample_rate = OUTPUT_SAMPLE_RATE
                    if audio.sample_rate != output_sample_rate:
                        samples_f32 = self._resample_audio(samples_f32, audio.sample_rate, output_sample_rate)
                    self.audio_queue.put((output_sample_rate, samples_f32))
            except Exception as e:
                print(f"  生成失败: {e}")

    def worker_play(self):
        """播放线程：从音频队列取音频，播放"""
        # 初始化流变量
        current_stream = None
        current_sample_rate = None

        while self.is_running:
            try:
                # 阻塞等待队列中的音频数据
                item = self.audio_queue.get(timeout=0.5)
            except queue.Empty:
                continue

            if item is None:
                if current_stream is not None:
                    current_stream.stop()
                    current_stream.close()
                    current_stream = None
                    current_sample_rate = None
                if self.stop_requested:
                    self.stop_requested = False
                    self._publish_event("stopped")
                    self._publish_state("idle")
                    continue
                played_ms = 0
                if self.current_start_ts:
                    played_ms = int(time.time() * 1000) - self.current_start_ts
                print("-> [TTS] 播放完毕")
                self._publish_event(
                    "done",
                    text=self.current_text,
                    played_ms=played_ms,
                )
                self._publish_state("idle")
                continue

            sample_rate, audio_data = item

            try:
                # 如果流不存在，重开流
                if current_stream is None or current_sample_rate != sample_rate or not current_stream.active:
                    if current_stream is not None:
                        current_stream.close()
                    
                    current_sample_rate = sample_rate
                    # 尝试打开音频流
                    current_stream = sd.OutputStream(
                        device=self.output_device,
                        samplerate=current_sample_rate,
                        channels=1,
                        dtype='float32',
                        blocksize=4096,
                    )
                    current_stream.start()
                    print(f"音频输出流已就绪 (采样率: {current_sample_rate}Hz)")

                # 播放音频
                current_stream.write(audio_data)
                
                # 句间停顿 (生成静音数据)
                silence = np.zeros(int(current_sample_rate * PAUSE_DURATION), dtype=np.float32)
                current_stream.write(silence)
                
            except Exception as e:
                print(f"播放音频时出错 (可能是设备被占用): {e}")
                self._publish_event("error", message=str(e))
                if current_stream is not None:
                    current_stream.close()
                    current_stream = None
                time.sleep(1) # 出错后稍微休息一下再继续处理队列

    def run(self):
        # 启动工作线程
        t_gen = threading.Thread(target=self.worker_generate, daemon=True)
        t_play = threading.Thread(target=self.worker_play, daemon=True)
        t_gen.start()
        t_play.start()

        print("TTS 服务运行中...")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n停止 TTS 服务")
            self.is_running = False
            self.client.loop_stop()
            self.client.disconnect()

if __name__ == "__main__":
    service = TTSService()
    service.run()
