import sys
import sherpa_onnx
import sounddevice as sd
import paho.mqtt.client as mqtt
import os
import threading
import time
import json
import queue
import numpy as np
from pathlib import Path

# ================= 配置区 =================
# KWS 模型路径
PROJECT_ROOT = Path(__file__).resolve().parent
MODEL_DIR = PROJECT_ROOT / "models" / "sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01"
ENCODER = str(MODEL_DIR / "encoder-epoch-12-avg-2-chunk-16-left-64.onnx")
DECODER = str(MODEL_DIR / "decoder-epoch-12-avg-2-chunk-16-left-64.onnx")
JOINER = str(MODEL_DIR / "joiner-epoch-12-avg-2-chunk-16-left-64.onnx")
TOKENS = str(MODEL_DIR / "tokens.txt")
KEYWORDS_FILE = str(MODEL_DIR / "keywords.txt")

# 音频参数
SAMPLE_RATE_MODEL = 16000  # 模型需要的采样率
SAMPLE_RATE_MIC = 48000    # 麦克风实际支持的采样率
MIC_DEVICE_ID = 0

# 麦克风灵敏度调整
MIC_GAIN = 3.0             # 麦克风增益 (提高到3.0倍)

# KWS模型灵敏度调整  
KEYWORDS_THRESHOLD = 0.01

# 实时处理优化
BLOCKSIZE_RATIO = 0.1
AUDIO_QUEUE_MAXSIZE = 8
DEBUG_AUDIO = False
AUTO_START_LISTENING = True

# MQTT 配置
MQTT_BROKER = "127.0.0.1"
MQTT_PORT = 1883
DEVICE_ID = os.getenv("AGENT_DEVICE_ID", "pi4-001")
TOPIC_KWS_CMD = f"agent/cmd/kws/{DEVICE_ID}"
TOPIC_KWS_EVT = f"agent/evt/kws/{DEVICE_ID}"
TOPIC_KWS_STATE = f"agent/state/kws/{DEVICE_ID}"


# ==========================================

class KWSService:
    def __init__(self):
        self.spotter = None
        self.stream = None
        self.is_listening = False
        self.session_id = None
        self.trace_id = None
        self.audio_queue = queue.Queue(maxsize=AUDIO_QUEUE_MAXSIZE)
        self.spotter_lock = threading.Lock()
        self.session_lock = threading.Lock()
        self.stop_listening_event = threading.Event()
        self.shutdown_event = threading.Event()
        self.stream_thread = None
        self.block_size = int(SAMPLE_RATE_MIC * BLOCKSIZE_RATIO)
        self._init_kws()
        self.processing_thread = threading.Thread(target=self._process_audio_loop, daemon=True)
        self.processing_thread.start()

        self.mic_device = self._resolve_mic_device()
        print(f"[KWS] 初始化完成，已绑定麦克风设备: {self.mic_device}")
        self._init_mqtt()

    def _resolve_mic_device(self):
        try:
            devices = sd.query_devices()
            device = devices[MIC_DEVICE_ID]
            print(f"[KWS] 使用固定麦克风设备: [{MIC_DEVICE_ID}] {device['name']}")
            return MIC_DEVICE_ID
        except Exception as e:
            print(f"[KWS] 查询麦克风设备出错: {e}")
        return MIC_DEVICE_ID

    def _publish_state(self, status):
        payload = {
            "module": "kws",
            "device_id": DEVICE_ID,
            "status": status,
            "ts": int(time.time() * 1000),
        }
        self.client.publish(TOPIC_KWS_STATE, json.dumps(payload))

    def _publish_wake_event(self, keyword):
        payload = {
            "event": "wake",
            "module": "kws",
            "device_id": DEVICE_ID,
            "keyword": keyword,
            "session_id": self.session_id,
            "trace_id": self.trace_id,
            "ts": int(time.time() * 1000),
        }
        self.client.publish(TOPIC_KWS_EVT, json.dumps(payload))

    def _init_mqtt(self):
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="kws_service")
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        try:
            self.client.connect(MQTT_BROKER, MQTT_PORT, 60)
            self.client.loop_start()
        except Exception as e:
            print(f"MQTT 连接失败: {e}")
            sys.exit(1)

    def on_connect(self, client, userdata, flags, reason_code, properties=None):
        if reason_code == 0:
            print("成功连接到 MQTT Broker!(KWS Service)")
            client.subscribe(TOPIC_KWS_CMD)
            self._publish_state("ready")
            if AUTO_START_LISTENING and not self.is_listening:
                self._handle_start_command(None, None)
        else:
            print(f"MQTT 连接失败,返回码: {reason_code}")

    def on_message(self, client, userdata, msg):
        if msg.topic != TOPIC_KWS_CMD:
            return
        payload_raw = msg.payload.decode("utf-8", errors="ignore").strip()
        try:
            payload = json.loads(payload_raw)
        except Exception:
            print(f"[KWS] 非法命令载荷: {payload_raw}")
            return

        if not isinstance(payload, dict):
            print(f"[KWS] 非法命令载荷: {payload_raw}")
            return

        action = payload.get("action")
        session_id = payload.get("session_id")
        trace_id = payload.get("trace_id")

        if action == "start":
            self._handle_start_command(session_id, trace_id)
        elif action == "stop":
            self._handle_stop_command()

    def _init_kws(self):
        print("加载唤醒词模型...")
        try:
            self.spotter = sherpa_onnx.KeywordSpotter(
                tokens=TOKENS,
                encoder=ENCODER,
                decoder=DECODER,
                joiner=JOINER,
                num_threads=1,
                max_active_paths=4,
                keywords_file=KEYWORDS_FILE,
                keywords_score=1.0,
                keywords_threshold=KEYWORDS_THRESHOLD,
                num_trailing_blanks=1,
                provider="cpu",
            )
            self.stream = self.spotter.create_stream()
            print("模型加载成功！")
        except Exception as e:
            print(f"KWS 模型加载失败: {e}")
            sys.exit(1)

    def resample_audio(self, samples, src_rate, target_rate):
        if src_rate == target_rate:
            return samples
        duration = len(samples) / src_rate
        target_len = int(duration * target_rate)
        indices = np.linspace(0, len(samples) - 1, target_len)
        resampled = np.interp(indices, np.arange(len(samples)), samples)
        return resampled.astype(np.float32)

    def _clear_audio_queue(self):
        while True:
            try:
                self.audio_queue.get_nowait()
            except queue.Empty:
                break

    def _prepare_listening_session(self):
        self._reset_stream()
        self._clear_audio_queue()

    def _start_listening_session(self):
        with self.session_lock:
            if self.stream_thread and self.stream_thread.is_alive():
                return False
            self._prepare_listening_session()
            self.stop_listening_event.clear()
            self.is_listening = True
            self.stream_thread = threading.Thread(
                target=self._run_input_stream,
                args=(self.block_size,),
                daemon=True,
            )
            self.stream_thread.start()
            return True

    def _stop_listening_session(self):
        with self.session_lock:
            stream_thread = self.stream_thread
            self.is_listening = False
            self.stop_listening_event.set()
        if stream_thread and stream_thread.is_alive() and stream_thread is not threading.current_thread():
            stream_thread.join(timeout=1.0)
        self._clear_audio_queue()
        self._reset_stream()

    def _handle_start_command(self, session_id, trace_id):
        self.session_id = session_id
        self.trace_id = trace_id
        print("\n[KWS] 收到开始监听信号")
        started = self._start_listening_session()
        if not started:
            print("[KWS] 已处于监听状态，忽略重复 start")
        self._publish_state("listening")

    def _handle_stop_command(self):
        print("\n[KWS] 收到暂停监听信号")
        self._stop_listening_session()
        self._publish_state("paused")

    def _reset_stream(self):
        if not self.stream:
            return
        with self.spotter_lock:
            self.spotter.reset_stream(self.stream)

    def _enqueue_audio_frame(self, samples):
        try:
            self.audio_queue.put_nowait(samples)
        except queue.Full:
            try:
                self.audio_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self.audio_queue.put_nowait(samples)
            except queue.Full:
                pass

    def _prepare_samples(self, samples):
        prepared = samples
        if MIC_GAIN != 1.0:
            prepared = prepared * MIC_GAIN
            max_val = np.max(np.abs(prepared))
            if max_val > 1.0:
                prepared = prepared / max_val
        return self.resample_audio(prepared, SAMPLE_RATE_MIC, SAMPLE_RATE_MODEL)

    def _decode_samples(self, samples_16k):
        with self.spotter_lock:
            self.stream.accept_waveform(SAMPLE_RATE_MODEL, samples_16k)
            while self.spotter.is_ready(self.stream):
                self.spotter.decode_stream(self.stream)
            result = self.spotter.get_result(self.stream)
            if result:
                self.spotter.reset_stream(self.stream)
            return result

    def _handle_detected_keyword(self, result):
        print(f"\n识别到关键词: [{result}]")
        print(">>> 检测到唤醒词，停止当前监听会话并释放麦克风...")
        self._stop_listening_session()
        self._publish_state("paused")
        self._publish_wake_event(result)

    def _run_input_stream(self, block_size):
        try:
            with sd.InputStream(
                device=self.mic_device,
                channels=1,
                dtype="float32",
                samplerate=SAMPLE_RATE_MIC,
                blocksize=block_size,
                callback=self.audio_callback
            ):
                while not self.stop_listening_event.is_set():
                    sd.sleep(50)
        except Exception as e:
            print(f"[KWS] 麦克风流发生异常: {e}")
        finally:
            with self.session_lock:
                if self.stream_thread is threading.current_thread():
                    self.stream_thread = None
                self.is_listening = False
            print("[KWS] 麦克风已完全释放")

    def _process_audio_loop(self):
        while not self.shutdown_event.is_set():
            try:
                samples = self.audio_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            if not self.is_listening:
                continue

            samples_16k = self._prepare_samples(samples)
            result = self._decode_samples(samples_16k)
            if not result:
                continue

            self._handle_detected_keyword(result)

    def audio_callback(self, indata, frames, time, status):
        if not self.is_listening:
            return
        samples = np.ascontiguousarray(indata[:, 0], dtype=np.float32).copy()
        self._enqueue_audio_frame(samples)

    def run(self):
        print(f"KWS 服务运行中 (Mic: {SAMPLE_RATE_MIC} Hz -> Model: {SAMPLE_RATE_MODEL} Hz, BlockSize: {self.block_size})")
        print("按下 Ctrl+C 停止服务")

        try:
            while not self.shutdown_event.is_set():
                time.sleep(1)
        except KeyboardInterrupt:
            print("\n 停止监听。")
        finally:
            self.shutdown_event.set()
            self._stop_listening_session()
            self.processing_thread.join(timeout=1)
            self.client.loop_stop()
            self.client.disconnect()

if __name__ == "__main__":
    service = KWSService()
    service.run()
