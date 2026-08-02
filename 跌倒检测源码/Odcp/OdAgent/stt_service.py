import sys
import sherpa_onnx
import sounddevice as sd
import paho.mqtt.client as mqtt
import json
import numpy as np
import time
import threading
import os
import subprocess
import wave
from pathlib import Path

# ================= 配置区 =================
# STT 模型路径
PROJECT_ROOT = Path(__file__).resolve().parent
MODEL_DIR = PROJECT_ROOT / "models" / "sherpa-onnx-paraformer-zh-2023-09-14"
PARAFORMER = str(MODEL_DIR / "model.int8.onnx")
TOKENS = str(MODEL_DIR / "tokens.txt")

# MQTT 配置
MQTT_BROKER = "127.0.0.1"
MQTT_PORT = 1883
DEVICE_ID = os.getenv("AGENT_DEVICE_ID", "pi4-001")
TOPIC_STT_CMD = f"agent/cmd/stt/{DEVICE_ID}"
TOPIC_STT_EVT = f"agent/evt/stt/{DEVICE_ID}"
TOPIC_STT_STATE = f"agent/state/stt/{DEVICE_ID}"
APLAY_DEVICE = "plughw:0,0"
SPEAKER_DEVICE_ID = 0
MIC_DEVICE_ID = 0

# 录音配置
SAMPLE_RATE = 48000      # USB设备支持的采样率
MODEL_SAMPLE_RATE = 16000 # STT模型需要的采样率
# IC_DEVICE_ID，通过 _resolve_mic_device 动态获取
VAD_THRESHOLD = 0.02  # 能量阈值 (与 stt_test.py 保持一致)
SILENCE_LIMIT = 1.5   # 静音多少秒后认为说话结束
MAX_RECORD_SECONDS = 10 # 最长录音时间
PROMPT_WAV = str(PROJECT_ROOT / "warning_tone" / "dengdeng.wav")
PRE_PROMPT_DELAY = 0.03
POST_PROMPT_DELAY = 0.03

# ==========================================

def resample_audio(samples, src_rate, target_rate):
    """音频重采样函数"""
    if src_rate == target_rate:
        return samples
    import numpy as np
    duration = len(samples) / src_rate
    target_len = int(duration * target_rate)
    indices = np.linspace(0, len(samples) - 1, target_len)
    resampled = np.interp(indices, np.arange(len(samples)), samples)
    return resampled.astype(np.float32)

class STTService:
    def __init__(self):
        self.is_listening = False
        self.should_stop = False
        self.session_id = None
        self.trace_id = None
        self.recognizer = None
        self.prompt_audio = None
        self.prompt_sample_rate = None
        self.speaker_device = self._resolve_speaker_device()
        self.mic_device = self._resolve_mic_device()
        self._init_model()
        self._init_prompt_audio()
        self._init_mqtt()
        print(f"[STT] 初始化完成，已绑定扬声器设备: {self.speaker_device}，麦克风设备: {self.mic_device}")

    def _resolve_speaker_device(self):
        try:
            devices = sd.query_devices()
            device = devices[SPEAKER_DEVICE_ID]
            print(f"[STT] 使用固定扬声器设备: [{SPEAKER_DEVICE_ID}] {device['name']}")
            return SPEAKER_DEVICE_ID
        except Exception as e:
            print(f"[STT] 查询扬声器设备出错: {e}")
        return SPEAKER_DEVICE_ID

    def _resolve_mic_device(self):
        try:
            devices = sd.query_devices()
            device = devices[MIC_DEVICE_ID]
            print(f"[STT] 使用固定麦克风设备: [{MIC_DEVICE_ID}] {device['name']}")
            return MIC_DEVICE_ID
        except Exception as e:
            print(f"[STT] 查询麦克风设备出错: {e}")
        return MIC_DEVICE_ID

    def _publish_state(self, status):
        payload = {
            "module": "stt",
            "device_id": DEVICE_ID,
            "status": status,
            "session_id": self.session_id,
            "trace_id": self.trace_id,
            "ts": int(time.time() * 1000),
        }
        self.client.publish(TOPIC_STT_STATE, json.dumps(payload))

    def _publish_event(self, event, **kwargs):
        payload = {
            "event": event,
            "module": "stt",
            "device_id": DEVICE_ID,
            "session_id": self.session_id,
            "trace_id": self.trace_id,
            "ts": int(time.time() * 1000),
        }
        payload.update(kwargs)
        self.client.publish(TOPIC_STT_EVT, json.dumps(payload))

    def _init_model(self):
        print("正在加载 STT 模型...")
        try:
            self.recognizer = sherpa_onnx.OfflineRecognizer.from_paraformer(
                paraformer=PARAFORMER,
                tokens=TOKENS,
                num_threads=1,
                sample_rate=MODEL_SAMPLE_RATE,
                feature_dim=80,
                decoding_method="greedy_search",
                debug=False,
            )
            print("STT 模型加载成功")
        except Exception as e:
            print(f"STT 模型加载失败: {e}")
            sys.exit(1)

    def _init_prompt_audio(self):
        if not os.path.exists(PROMPT_WAV):
            print(f"[STT] 提示音文件不存在: {PROMPT_WAV}")
            return

        try:
            with wave.open(PROMPT_WAV, "rb") as wav_file:
                channels = wav_file.getnchannels()
                sample_width = wav_file.getsampwidth()
                sample_rate = wav_file.getframerate()
                frame_count = wav_file.getnframes()
                raw_data = wav_file.readframes(frame_count)
        except Exception as e:
            print(f"[STT] 提示音加载失败: {e}")
            return

        if sample_width != 2:
            print(f"[STT] 提示音位深不支持: {sample_width * 8}bit")
            return

        audio_data = np.frombuffer(raw_data, dtype=np.int16).astype(np.float32) / 32768.0
        if channels > 1:
            audio_data = audio_data.reshape(-1, channels).mean(axis=1)

        self.prompt_audio = audio_data
        self.prompt_sample_rate = sample_rate

    def _init_mqtt(self):
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="stt_service")
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        try:
            self.client.connect(MQTT_BROKER, MQTT_PORT, 60)
            self.client.loop_start()
        except Exception as e:
            print(f"MQTT 连接失败: {e}")

    def on_connect(self, client, userdata, flags, reason_code, properties=None):
        print(f"STT Service Connected (rc={reason_code})")
        client.subscribe(TOPIC_STT_CMD)
        self._publish_state("ready")

    def on_message(self, client, userdata, msg):
        if msg.topic != TOPIC_STT_CMD:
            return
        payload_raw = msg.payload.decode("utf-8", errors="ignore").strip()
        try:
            payload = json.loads(payload_raw)
        except Exception:
            print(f"[STT] 非法命令载荷: {payload_raw}")
            return

        if not isinstance(payload, dict):
            print(f"[STT] 非法命令载荷: {payload_raw}")
            return

        action = payload.get("action")
        wake_word = payload.get("wake_word")
        session_id = payload.get("session_id")
        trace_id = payload.get("trace_id")

        if action == "start":
            self.handle_start(wake_word, session_id, trace_id)
        elif action == "stop":
            self.should_stop = True
            self._publish_state("stopping")

    def handle_start(self, wake_word, session_id, trace_id):
        if self.is_listening:
            print("[STT] 警告：当前正在录音，忽略重复唤醒")
            return

        self.session_id = session_id
        self.trace_id = trace_id
        self.should_stop = False
        print(f"\n[STT] 收到唤醒信号: {wake_word or 'unknown'}，准备录音...")
        self._publish_state("listening")
        threading.Thread(target=self.start_recording, args=(wake_word,), daemon=True).start()

    def play_prompt_wav(self, wav_path):
        if self.prompt_audio is not None and self.prompt_sample_rate is not None:
            print(f"[STT] 播放提示音: {wav_path}")
            sd.play(self.prompt_audio, self.prompt_sample_rate, device=self.speaker_device)
            sd.wait()
            return

        if os.path.exists(wav_path):
            print(f"[STT] 播放提示音(回退): {wav_path}")
            result = subprocess.run(["aplay", "-D", APLAY_DEVICE, "-q", wav_path], check=False)
            if result.returncode != 0:
                print(f"[STT] 提示音播放失败，退出码: {result.returncode}")
        else:
            print(f"[STT] 提示音文件不存在: {wav_path}")

    def start_recording(self, wake_word):
        self.is_listening = True
        wake_hint = f"，唤醒词: {wake_word}" if wake_word else ""
        print(f">>> 开始录音{wake_hint} (请说话)...")
        self._publish_state("recording")
        buffer = []
        silence_start_time = None
        speech_started = False
        stopped_by_request = False
        start_time = time.time()

        try:
            # 如果当前正在识别或麦克风无法获取，需要重试机制
            retry_count = 0
            max_retries = 10  # 增加重试次数
            while retry_count < max_retries:
                try:
                    # 尝试打开流以检查是否被占用
                    with sd.InputStream(device=self.mic_device, channels=1, dtype="float32", samplerate=SAMPLE_RATE):
                        pass
                    break
                except Exception as e:
                    err_str = str(e)
                    if "Device unavailable" in err_str or "Device or resource busy" in err_str or "-9985" in err_str:
                        retry_count += 1
                        print(f"[STT] 麦克风被占用，正在重试 ({retry_count}/{max_retries})...")
                        time.sleep(1.0) # 每次等待 1 秒，给 KWS 充分的时间关闭设备
                    else:
                        raise
            
            if retry_count == max_retries:
                print("[STT] 麦克风无法获取，取消本次 STT 识别。")
                self._publish_event("error", message="Microphone unavailable after retries")
                self.is_listening = False
                self.should_stop = False
                self._publish_state("idle")
                return

            with sd.InputStream(device=self.mic_device, channels=1, dtype="float32", samplerate=SAMPLE_RATE) as stream:
                while True:
                    if self.should_stop:
                        print("\n[STT] 收到停止录音信号")
                        stopped_by_request = True
                        break
                    # 1. 读取音频块
                    chunk, overflow = stream.read(int(SAMPLE_RATE * 0.1)) # 0.1s
                    if overflow:
                        print("!", end="", flush=True)
                    
                    audio_data = chunk[:, 0]
                    
                    # 2. 简单的能量 VAD
                    rms = np.sqrt(np.mean(audio_data**2))
                    
                    # 3. 状态机
                    current_time = time.time()
                    
                    # 超时强制结束
                    if current_time - start_time > MAX_RECORD_SECONDS:
                        print("\n[STT] 录音超时")
                        break

                    if rms > VAD_THRESHOLD:
                        if not speech_started:
                            print("[正在说话...]", end="", flush=True)
                            speech_started = True
                        buffer.append(audio_data)
                        silence_start_time = None # 重置静音计时
                    else:
                        # 静音中
                        if speech_started:
                            buffer.append(audio_data)
                            if silence_start_time is None:
                                silence_start_time = current_time
                            elif current_time - silence_start_time > SILENCE_LIMIT:
                                print(f"\n[STT] 检测到静音 {SILENCE_LIMIT}s,停止录音")
                                break
                        else:
                            # 还没开始说话，但如果等待太久也退出
                            if current_time - start_time > 5.0:
                                print("\n[STT] 未检测到语音")
                                break

            # 4. 识别
            duration_ms = int((time.time() - start_time) * 1000)

            if speech_started and buffer:
                time.sleep(PRE_PROMPT_DELAY)
                self.play_prompt_wav(PROMPT_WAV)
                time.sleep(POST_PROMPT_DELAY)
                print("正在识别...")
                full_audio = np.concatenate(buffer)
                
                # 重采样到模型需要的采样率
                if SAMPLE_RATE != MODEL_SAMPLE_RATE:
                    full_audio = resample_audio(full_audio, SAMPLE_RATE, MODEL_SAMPLE_RATE)
                
                s = self.recognizer.create_stream()
                s.accept_waveform(MODEL_SAMPLE_RATE, full_audio)
                self.recognizer.decode_stream(s)
                text = s.result.text.strip()
                
                print(f"识别结果: 【{text}】")
                self._publish_event(
                    "result",
                    text=text,
                    wake_word = wake_word,
                    final = True,
                    duration_ms = duration_ms,
                    empty = not bool(text),
                )
            elif not stopped_by_request:
                print("[STT] 本轮未检测到有效语音，跳过识别")
                self._publish_event(
                    "result",
                    text="",
                    wake_word=wake_word,
                    final=True,
                    duration_ms=duration_ms,
                    empty=True,
                )

        except Exception as e:
            print(f"录音出错: {e}")
            self._publish_event("error", message=str(e))
        finally:
            self.is_listening = False
            self.should_stop = False
            self._publish_state("idle")
            print("<<< 录音结束，释放麦克风")

if __name__ == "__main__":
    service = STTService()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Exiting...")
