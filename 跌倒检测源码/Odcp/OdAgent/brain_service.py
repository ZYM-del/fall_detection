import paho.mqtt.client as mqtt
import requests
import json
import time
import re
import os
import threading
import subprocess
from pathlib import Path

from medical_warning import ScheduleManager, ReminderService

# 配置
MQTT_BROKER = "127.0.0.1"
MQTT_PORT = 1883
LLAMA_API_URL = "http://127.0.0.1:8080/v1/chat/completions"
APLAY_DEVICE = "plughw:0,0"

print(f"DEBUG: Using LLAMA_API_URL = {LLAMA_API_URL}")

DEVICE_ID = os.getenv("AGENT_DEVICE_ID", "pi4-001")
TOPIC_EVT_ALL = "agent/evt/+/+"
TOPIC_STATE_ALL = "agent/state/+/+"
TOPIC_CMD_KWS = "agent/cmd/kws/{device_id}"
TOPIC_CMD_STT = "agent/cmd/stt/{device_id}"
TOPIC_CMD_TTS = "agent/cmd/tts/{device_id}"
TOPIC_EMERGENCY = "njjcw/emergency"
PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_FALL_SOUND_PATH = str(PROJECT_ROOT / "warning_tone" / "fallevent_handle.wav")
DEFAULT_CONFIRM_SOUND_PATH = str(PROJECT_ROOT / "warning_tone" / "emergency.wav")
DEFAULT_HELLO_SOUND_PATH = str(PROJECT_ROOT / "warning_tone" / "im_here.wav")
MEDICAL_STT_START_DELAY_SEC = float(os.getenv("MEDICAL_STT_START_DELAY_SEC", "0.6"))    # 等待释放时间


SYSTEM_PROMPT = """
你是一个服务儿童的AI守护助手。
请直接输出一句面向儿童的简短、温和、自然、有情绪价值的中文回复。
不要输出 JSON,不要解释,不要分点,不要加前缀。
回复尽量控制在1到30个汉字内。
"""

class LocalEmergencyRuleEngine:
    """
    本地紧急规则模块
    """
    def __init__(self):
        self.emergency_rules = [
            (r"心脏.{0,6}(疼|痛)|胸.{0,3}痛|心口.{0,3}痛|心跳.{0,4}快", "心脏疼"),
            (r"肚子.{0,4}(疼|痛)|腹.{0,3}(疼|痛)|胃.{0,3}(疼|痛)", "肚子疼"),
            (r"呼吸.{0,3}(困难|不上来|急促)|喘不过气|喘不上气|喘不上来|气短|憋气", "呼吸困难"),
            (r"头.{0,3}(晕|疼|痛)|后脑勺.{0,4}(疼|痛)|脑袋.{0,4}(疼|痛)|脑壳.{0,4}(疼|痛)|眩晕|天旋地转", "头晕头痛"),
            (r"昏迷|晕倒|昏厥|失去意识", "意识异常"),
            (r"说话.{0,3}(不清|含糊)|口齿不清|嘴歪|半边.{0,3}(麻|无力)|单侧.{0,3}(麻|无力)", "疑似中风"),
            (r"吐血|咳血|便血|黑便|大量出血|止不住血", "出血症状"),
            (r"高烧|发烧.{0,3}(39|40)|体温.{0,3}(39|40)", "高热"),
            (r"抽搐|癫痫", "抽搐"),
            (r"皮.{0,2}破|擦伤|流血|划伤|骨折|摔伤", "外伤"),
            (r"摔跤|摔倒|跌倒|滑倒|绊倒|失足|踩空|摔了一跤|摔了个跟头", "摔跤跌倒"),
            (r"起不来|站不起来|动不了|爬不起来|起不来了|站不起来了", "无法起身"),
            (r"疼|痛|难受|不舒服|疼痛|酸痛|胀痛|刺痛|隐痛|剧痛", "疼痛不适"),
            (r"腿.{0,3}(疼|痛|麻|无力)|脚.{0,3}(疼|痛|麻)|膝盖.{0,3}(疼|痛)", "下肢疼痛"),
            (r"腰.{0,3}(疼|痛)|背.{0,3}(疼|痛)|脊柱.{0,3}(疼|痛)", "腰背疼痛"),
            (r"全身.{0,2}疼|浑身.{0,2}疼|到处.{0,2}疼|身体.{0,2}疼", "全身疼痛"),
            (r"恶心|呕吐|想吐|干呕|反胃", "恶心呕吐"),
            (r"胸闷|气短|心慌|心悸|心跳.{0,4}快|心跳.{0,4}慢", "胸闷心慌"),
            (r"头晕眼花|眼花|耳鸣|听力.{0,3}下降", "头晕眼花"),
            (r"冷汗|出冷汗|盗汗|虚汗", "异常出汗"),
            (r"脸色.{0,2}(白|苍白|发青|发紫)", "面色异常"),
            (r"嘴唇.{0,2}(白|苍白|发紫|发青)", "唇色异常"),
            (r"四肢.{0,2}(冰冷|冰凉|发凉|麻木)", "四肢异常"),
            (r"走路.{0,3}(不稳|困难|摇晃)|站立.{0,3}(不稳|困难)", "行走困难"),
            (r"没力气|乏力|疲劳|虚弱|浑身无力", "身体虚弱"),
            (r"紧急|救命|快来人|快叫救护车|打120|需要帮助", "紧急求助")
        ]

    def match_symptom(self, text):
        if not text:
            return None
        normalized_text = text.strip()
        for pattern, symptom in self.emergency_rules:
            if re.search(pattern, normalized_text):
                return symptom
        return None

    def analyze_text(self, text, alarm_type=2, subject="儿童"):
        symptom = self.match_symptom(text)
        if not symptom:
            return None
        return {
            "intent": "紧急事件",
            "symptom": symptom,
            "payload": self.build_alarm_payload(
                symptom=symptom,
                alarm_type=alarm_type,
                subject=subject,
            ),
        }

    def build_alarm_payload(self, symptom=None, alarm_type=2, subject="儿童", fallback_symptom="身体不适"):
        return {
            "type": alarm_type,
            "text": f"{subject}疑似{symptom or fallback_symptom}，请尽快处理"
        }

    def dispatch(self, text, alarm_type=2, subject="儿童"):
        result = self.analyze_text(text, alarm_type=alarm_type, subject=subject)
        if not result:
            return False, text
        return True, (TOPIC_EMERGENCY, result["payload"])


local_emergency_rules = LocalEmergencyRuleEngine()

VALID_INTENTS = {"紧急事件", "闲聊"}
FALL_CONFIRM_WINDOW_SEC = 20
FALL_CONFIRM_RETRY_LIMIT = 1
FALL_HELP_KEYWORDS = (
    "需要帮助","救命","帮我","快来",
    "报警","不舒服","疼","需要",
    "哎呦"
)
FALL_CANCEL_KEYWORDS = (
    "没事","不用","不用了","误报",
    "不需要","很好","正常","不要"
)
pending_fall_confirmations = {}
medical_schedule_manager = None
medical_reminder_service = None
medical_confirmation_start_lock = threading.Lock()
medical_confirmation_stt_pending = set()

class VoiceAlert:
    def __init__(
        self,
        fall_sound_path=DEFAULT_FALL_SOUND_PATH,
        confirm_sound_path=DEFAULT_CONFIRM_SOUND_PATH,
        hello_sound_path=DEFAULT_HELLO_SOUND_PATH,
    ):
        self.fall_sound_path = fall_sound_path
        self.confirm_sound_path = confirm_sound_path
        self.hello_sound_path = hello_sound_path
        self.sound_lock = threading.Lock()
        self.sound_playing = False

    def _play_wav(self, wav_path, error_prefix):
        try:
            result = subprocess.run(
                ["aplay", "-D", APLAY_DEVICE, "-q", wav_path],
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                print(f"{error_prefix}: {result.stderr.strip()}")
        except Exception as e:
            print(f"{error_prefix}: {e}")

    def play_fall_sound(self, blocking=False):
        if not os.path.exists(self.fall_sound_path):
            print(f"跌倒提示文件不存在: {self.fall_sound_path}")
            return
        with self.sound_lock:
            if self.sound_playing:
                return
            self.sound_playing = True

        def _play():
            try:
                self._play_wav(self.fall_sound_path, "跌倒提示音播放失败")
            finally:
                with self.sound_lock:
                    self.sound_playing = False

        if blocking:
            _play()
        else:
            threading.Thread(target=_play, daemon=True).start()
    
    def play_confirm_sound(self, blocking=False):
        if not os.path.exists(self.confirm_sound_path):
            print(f"确认提示文件不存在: {self.confirm_sound_path}")
            return
        with self.sound_lock:
            if self.sound_playing:
                return
            self.sound_playing = True

        def _play():
            try:
                self._play_wav(self.confirm_sound_path, "确认提示音播放失败")
            finally:
                with self.sound_lock:
                    self.sound_playing = False

        if blocking:
            _play()
        else:
            threading.Thread(target=_play, daemon=True).start()

    def play_hello_sound(self, blocking=False):
        if not os.path.exists(self.hello_sound_path):
            print(f"问候提示文件不存在: {self.hello_sound_path}")
            return
        with self.sound_lock:
            if self.sound_playing:
                return
            self.sound_playing = True

        def _play():
            try:
                self._play_wav(self.hello_sound_path, "问候提示音播放失败")
            finally:
                with self.sound_lock:
                    self.sound_playing = False

        if blocking:
            _play()
        else:
            threading.Thread(target=_play, daemon=True).start()

voice_alert = VoiceAlert()

class ResourceArbiter:
    def __init__(self):
        self.mode = "NORMAL"
        self.speaker_owner = None
        self.mic_owner = "kws"
        self.foreground_session = None
        self.pending_fall_takeover = None

    def _set_mode(self, mode, session_id=None):
        self.mode = mode
        if session_id:
            self.foreground_session = session_id
        print(
            f"[Arbiter] mode={self.mode} speaker_owner={self.speaker_owner} "
            f"mic_owner={self.mic_owner} foreground_session={self.foreground_session}"
        )

    def begin_fall_confirming(self, session_id):
        self._set_mode("FALL_CONFIRMING", session_id)

    def begin_emergency(self, session_id=None):
        self._set_mode("EMERGENCY", session_id)

    def complete_session(self, session_id=None):
        if session_id is None or self.foreground_session == session_id:
            self.foreground_session = None
        self._maybe_reset_mode()

    def _maybe_reset_mode(self):
        if (
            self.pending_fall_takeover is None
            and self.foreground_session is None
            and self.speaker_owner is None
            and self.mic_owner in (None, "kws")
        ):
            self.mode = "NORMAL"

    def note_tts_started(self, owner, session_id=None):
        self.speaker_owner = owner
        if session_id:
            self.foreground_session = session_id

    def note_tts_finished(self):
        if self.speaker_owner == "tts":
            self.speaker_owner = None
        self._maybe_reset_mode()

    def note_alert_sound_start(self, session_id=None):
        self.speaker_owner = "alert"
        if session_id:
            self.foreground_session = session_id

    def note_alert_sound_finished(self):
        if self.speaker_owner == "alert":
            self.speaker_owner = None
        self._maybe_reset_mode()

    def note_stt_started(self, owner="stt", session_id=None):
        self.mic_owner = owner
        if session_id:
            self.foreground_session = session_id

    def note_stt_finished(self):
        if self.mic_owner == "stt":
            self.mic_owner = None
        self._maybe_reset_mode()

    def note_kws_started(self):
        self.mic_owner = "kws"
        self._maybe_reset_mode()

    def note_kws_stopped(self):
        if self.mic_owner == "kws":
            self.mic_owner = None

    def can_start_normal_tts(self):
        return self.mode == "NORMAL" and self.speaker_owner is None

    def can_start_normal_stt(self):
        return self.mode == "NORMAL" and self.mic_owner in (None, "kws")

    def queue_fall_takeover(self, pending):
        self.pending_fall_takeover = dict(pending)

    def has_pending_fall_takeover(self):
        return self.pending_fall_takeover is not None

    def pop_pending_fall_takeover(self):
        pending = self.pending_fall_takeover
        self.pending_fall_takeover = None
        return pending

arbiter = ResourceArbiter()

def format_arbiter_state():
    return (
        f"mode={arbiter.mode} "
        f"speaker_owner={arbiter.speaker_owner} "
        f"mic_owner={arbiter.mic_owner} "
        f"foreground_session={arbiter.foreground_session}"
    )

def find_emergency_symptom(text):
    return local_emergency_rules.match_symptom(text)

def publish_emergency_alert(client, symptom=None, alarm_type=2, subject="儿童", fallback_symptom="身体不适"):
    emergency_payload = local_emergency_rules.build_alarm_payload(
        symptom=symptom,
        alarm_type=alarm_type,
        subject=subject,
        fallback_symptom=fallback_symptom,
    )
    print(f"[Brain -> EMERGENCY] 发送告警到 {TOPIC_EMERGENCY}: {json.dumps(emergency_payload, ensure_ascii=False)}")
    client.publish(TOPIC_EMERGENCY, json.dumps(emergency_payload))
    return emergency_payload

def build_tts_message(intent, reply, symptom=None):
    if intent == "紧急事件":
        if symptom:
            return f"您先别着急，我已记录到您可能是{symptom}，正在为您联系帮助。"
        return "您先别着急，我已记录紧急情况，正在为您联系帮助。"
    if reply:
        return reply
    return "我在听，您可以继续说。"

def call_llm(user_text):
    """调用本地 llama-server"""
    try:
        payload = {
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_text}
            ],
            "temperature": 0.1,
            "max_tokens": 64,
            "stream": False,
        }
        
        response = requests.post(LLAMA_API_URL, json=payload, timeout=60)
        if response.status_code == 200:
            result = response.json()
            return result['choices'][0]['message']['content'].strip()
        else:
            print(f"LLM Error: {response.text}")
            return None
    except Exception as e:
        print(f"Request Error: {e}")
        return None

def extract_device_id_from_topic(topic):
    parts = topic.split("/")
    if len(parts) >= 4:
        return parts[3]
    return DEVICE_ID

def build_fall_session_id():
    return f"fall-confirm-{int(time.time() * 1000)}"

def build_medical_session_id():
    return f"medical-reminder-{int(time.time() * 1000)}"

def is_fall_confirmation_session(session_id):
    return isinstance(session_id, str) and session_id.startswith("fall-confirm-")

# 判断是否是跌倒确认消息
def get_active_fall_confirmation(device_id):
    pending = pending_fall_confirmations.get(device_id)
    if not pending:
        return None
    if time.time() - pending["requested_at"] > FALL_CONFIRM_WINDOW_SEC:
        print(
            f"[Brain] 跌倒确认会话超时失效: session_id={pending.get('session_id')} "
            f"elapsed={time.time() - pending['requested_at']:.2f}s"
        )
        expired = pending_fall_confirmations.pop(device_id, None)
        if expired:
            arbiter.complete_session(expired.get("session_id"))
        return None
    return pending

# 取消跌倒报警
def clear_fall_confirmation(device_id):
    cleared = pending_fall_confirmations.pop(device_id, None)
    if cleared:
        arbiter.complete_session(cleared.get("session_id"))
    return cleared

# 发布跌倒报警
def publish_fall_emergency(client, text):
    emergency_payload = {"type": 1, "text": text}
    client.publish(TOPIC_EMERGENCY, json.dumps(emergency_payload))
    

# 发起跌倒确认
def handle_fall_confirmation_reply(client, payload, device_id, user_text):

    pending = get_active_fall_confirmation(device_id)
    if not pending:
        return False
        
    normalized_text = user_text.strip()
    
    # 检查是否是"救命啊"触发的确认流程
    is_emergency_help = "儿童遇到突发意外" in pending.get("text", "")

     # 处理跌倒取消
    if any(keyword in normalized_text for keyword in FALL_CANCEL_KEYWORDS):
        clear_fall_confirmation(device_id)
        send_tts_speak(
            client,
            device_id,
            {
                "action": "speak",
                "text": "好的，已取消本次跌倒告警。您有需要随时叫我。",
                "session_id": pending["session_id"],
                "trace_id": pending["trace_id"],
            },
            purpose="normal",
        )
        return True
    
    # 处理跌倒确认 - 对"救命啊"触发的情况采用更宽松的确认策略
    if is_emergency_help:
        # 对于"救命啊"触发的情况，任何非取消的回答都视为确认需要帮助
        if normalized_text and not any(keyword in normalized_text for keyword in FALL_CANCEL_KEYWORDS):
            publish_fall_emergency(client, pending["text"])
            clear_fall_confirmation(device_id)
            arbiter.begin_emergency(pending["session_id"])
            send_tts_speak(
                client,
                device_id,
                {
                    "action": "speak",
                    "text": "已为您发送紧急求助告警，请保持通话并等待协助。",
                    "session_id": pending["session_id"],
                    "trace_id": pending["trace_id"],
                },
                purpose="emergency",
            )
            return True
    elif any(keyword in normalized_text for keyword in FALL_HELP_KEYWORDS):
        publish_fall_emergency(client, pending["text"])
        clear_fall_confirmation(device_id)
        arbiter.begin_emergency(pending["session_id"])
        send_tts_speak(
            client,
            device_id,
            {
                "action": "speak",
                "text": "已为您发送跌倒告警，请保持通话并等待协助。",
                "session_id": pending["session_id"],
                "trace_id": pending["trace_id"],
            },
            purpose="emergency",
        )
        return True

    if not normalized_text:
        # 对于"救命啊"触发的情况，第一次无回答就直接报警
        if is_emergency_help and pending["retry_count"] == 0:
            publish_fall_emergency(client, pending["text"])
            clear_fall_confirmation(device_id)
            arbiter.begin_emergency(pending["session_id"])
            send_tts_speak(
                client,
                device_id,
                {
                    "action": "speak",
                    "text": "未收到回复，已发送紧急求助告警。",
                    "session_id": pending["session_id"],
                    "trace_id": pending["trace_id"],
                },
                purpose="emergency",
            )
            return True
        elif pending["retry_count"] >= FALL_CONFIRM_RETRY_LIMIT:
            publish_fall_emergency(client, pending["text"])
            clear_fall_confirmation(device_id)
            arbiter.begin_emergency(pending["session_id"])
            send_tts_speak(
                client,
                device_id,
                {
                    "action": "speak",
                    "text": "未收到明确回复，已按高风险处理并发送告警。",
                    "session_id": pending["session_id"],
                    "trace_id": pending["trace_id"],
                },
                purpose="emergency",
            )
            return True
            
        pending["retry_count"] += 1
        pending["requested_at"] = time.time()
        send_tts_speak(
            client,
            device_id,
            {
                "action": "speak",
                "text": "我没有听清。需要帮助请说需要帮助，没事请说我没事。",
                "session_id": pending["session_id"],
                "trace_id": pending["trace_id"],
            },
            purpose="fall_confirmation",
        )
        return True

    # 对于"救命啊"触发的情况，降低重试次数限制
    retry_limit = 0 if is_emergency_help else FALL_CONFIRM_RETRY_LIMIT
    if pending["retry_count"] >= retry_limit:
        publish_fall_emergency(client, pending["text"])
        clear_fall_confirmation(device_id)
        if is_emergency_help:
            alert_text = "已发送紧急求助告警，请保持通话并等待协助。"
        else:
            alert_text = "未收到明确回复，已按高风险处理并发送告警。"
        arbiter.begin_emergency(pending["session_id"])
        send_tts_speak(
            client,
            device_id,
            {
                "action": "speak",
                "text": alert_text,
                "session_id": pending["session_id"],
                "trace_id": pending["trace_id"],
            },
            purpose="emergency",
        )
        return True

    pending["retry_count"] += 1
    pending["requested_at"] = time.time()
    send_tts_speak(
        client,
        device_id,
        {
            "action": "speak",
            "text": f"我听到您说的是{normalized_text}。需要帮助请说需要帮助，没事请说我没事。",
            "session_id": pending["session_id"],
            "trace_id": pending["trace_id"],
        },
        purpose="fall_confirmation",
    )
    return True

def publish_cmd(client, module, device_id, payload):
    if module == "kws":
        topic = TOPIC_CMD_KWS.format(device_id=device_id)
    elif module == "stt":
        topic = TOPIC_CMD_STT.format(device_id=device_id)
    elif module == "tts":
        topic = TOPIC_CMD_TTS.format(device_id=device_id)
    else:
        return
    print(f"[Brain -> {module.upper()}] 发送命令到 {topic}: {json.dumps(payload, ensure_ascii=False)}")
    client.publish(topic, json.dumps(payload))

def send_kws_start(client, device_id):
    arbiter.note_kws_started()
    publish_cmd(client, "kws", device_id, {"action": "start"})

def send_kws_stop(client, device_id):
    arbiter.note_kws_stopped()
    publish_cmd(client, "kws", device_id, {"action": "stop"})

def send_stt_start(client, device_id, payload, purpose="normal"):
    if purpose == "normal" and not arbiter.can_start_normal_stt():
        print(
            f"[Arbiter] 拒绝普通 STT 启动: "
            f"session_id={payload.get('session_id')} trace_id={payload.get('trace_id')} "
            f"wake_word={payload.get('wake_word')} {format_arbiter_state()}"
        )
        return False
    arbiter.note_stt_started("stt", payload.get("session_id"))
    print(
        f"[Arbiter] 允许 STT 启动: purpose={purpose} "
        f"session_id={payload.get('session_id')} trace_id={payload.get('trace_id')} "
        f"wake_word={payload.get('wake_word')} {format_arbiter_state()}"
    )
    publish_cmd(client, "stt", device_id, payload)
    return True

def send_tts_speak(client, device_id, payload, purpose="normal"):
    if purpose == "normal" and not arbiter.can_start_normal_tts():
        print(
            f"[Arbiter] 拒绝普通 TTS 启动: purpose={purpose} "
            f"session_id={payload.get('session_id')} trace_id={payload.get('trace_id')} "
            f"text={payload.get('text')} {format_arbiter_state()}"
        )
        return False
    if purpose in ("fall_confirmation", "emergency"):
        arbiter.note_tts_started("tts", payload.get("session_id"))
    else:
        arbiter.note_tts_started("tts", payload.get("session_id"))
    print(
        f"[Arbiter] 允许 TTS 启动: purpose={purpose} "
        f"session_id={payload.get('session_id')} trace_id={payload.get('trace_id')} "
        f"text={payload.get('text')} {format_arbiter_state()}"
    )
    publish_cmd(client, "tts", device_id, payload)
    return True

def send_tts_stop(client, device_id, session_id=None, trace_id=None):
    publish_cmd(
        client,
        "tts",
        device_id,
        {
            "action": "stop",
            "session_id": session_id,
            "trace_id": trace_id,
        },
    )

def send_medical_tts(text, metadata=None):
    if not text:
        return False
    metadata = metadata or {}
    active_session_id = metadata.get("session_id") or build_medical_session_id()
    active_trace_id = metadata.get("trace_id") or active_session_id
    return send_tts_speak(
        client,
        DEVICE_ID,
        {
            "action": "speak",
            "text": text,
            "session_id": active_session_id,
            "trace_id": active_trace_id,
            "medical_reminder_kind": metadata.get("kind"),
            "medical_task_key": metadata.get("task_key"),
        },
        purpose="normal",
    )

def schedule_medical_confirmation_stt_start(client, device_id, session_id, trace_id):
    if not session_id or medical_reminder_service is None:
        return False
    with medical_confirmation_start_lock:
        if session_id in medical_confirmation_stt_pending:
            print(f"[MedicalReminder] 跳过重复的服药确认 STT 启动: session_id={session_id} {format_arbiter_state()}")
            return False
        medical_confirmation_stt_pending.add(session_id)
        print(
            f"[MedicalReminder] 准备延迟启动服药确认 STT: session_id={session_id} "
            f"trace_id={trace_id} delay={MEDICAL_STT_START_DELAY_SEC}s {format_arbiter_state()}"
        )
    print(f"[MedicalReminder] 服药确认 STT 启动前停止 KWS: session_id={session_id} trace_id={trace_id}")
    send_kws_stop(client, device_id)

    def _delayed_start():
        try:
            time.sleep(MEDICAL_STT_START_DELAY_SEC)
            if medical_reminder_service is None:
                print(f"[MedicalReminder] reminder_service 不存在，取消服药确认 STT: session_id={session_id}")
                return
            if not medical_reminder_service.claim_confirmation_stt_start(session_id):
                print(f"[MedicalReminder] 服药确认 STT 已被其它路径启动或会话失效: session_id={session_id}")
                return
            print(f"[MedicalReminder] 开始发送服药确认 STT start: session_id={session_id} trace_id={trace_id}")
            send_stt_start(
                client,
                device_id,
                {
                    "action": "start",
                    "wake_word": "服药确认",
                    "session_id": session_id,
                    "trace_id": trace_id,
                },
                purpose="normal",
            )
        finally:
            with medical_confirmation_start_lock:
                medical_confirmation_stt_pending.discard(session_id)
            print(f"[MedicalReminder] 服药确认 STT 启动流程结束: session_id={session_id}")

    threading.Thread(target=_delayed_start, daemon=True).start()
    return True

def try_handle_medical_voice_command(payload, device_id, user_text):
    if medical_reminder_service is None:
        return False
    if not medical_reminder_service.can_handle_voice_command(user_text):
        return False
    reply = medical_reminder_service.handle_voice_command(user_text)
    if not reply:
        return True
    session_id = payload.get("session_id") or build_medical_session_id()
    trace_id = payload.get("trace_id") or session_id
    send_tts_speak(
        client,
        device_id,
        {
            "action": "speak",
            "text": reply,
            "session_id": session_id,
            "trace_id": trace_id,
        },
        purpose="normal",
    )
    return True

def execute_fall_takeover(client, device_id, pending):
    session_id = pending["session_id"]
    trace_id = pending["trace_id"]
    arbiter.note_alert_sound_start(session_id)
    print("[Brain] 播放跌倒提示音(阻塞)...")
    voice_alert.play_fall_sound(blocking=True)
    arbiter.note_alert_sound_finished()
    print("[Brain] 提示音播放完毕，拉起 STT...")
    send_stt_start(
        client,
        device_id,
        {
            "action": "start",
            "wake_word": "跌倒确认",
            "session_id": session_id,
            "trace_id": trace_id,
            "fall_confirmation": True,
        },
        purpose="fall_confirmation",
    )

def on_connect(client, userdata, flags, reason_code, properties=None):
    print(f"Connected with result code {reason_code}")
    client.subscribe(TOPIC_EVT_ALL)
    client.subscribe(TOPIC_STATE_ALL)
    print(f"Listening on {TOPIC_EVT_ALL} and {TOPIC_STATE_ALL}...")
    if medical_reminder_service is not None:
        medical_reminder_service.start()

def handle_kws_event(client, event, payload, device_id):
    if event != "wake":
        return False
    wake_word = payload.get("keyword", "")
    print(f"\n[收到唤醒事件]: {wake_word}")
    
    if(wake_word == "救命啊"):
        print("[Brain] 检测到紧急求助'救命啊'，启动跌倒报警流程...")
        voice_alert.play_confirm_sound(blocking=True)
        session_id = build_fall_session_id()
        arbiter.begin_emergency(session_id)
        pending_fall_confirmations[device_id] = {
            "session_id": session_id,
            "trace_id": payload.get("trace_id"),
            "text": "儿童遇到突发意外，请立即查看",
            "requested_at": time.time(),
            "retry_count": 0,
        }
        print("[Brain] 确认音播放完毕，拉起 STT...")
        send_stt_start(
            client,
            device_id,
            {
                "action": "start",
                "wake_word": wake_word,
                "session_id": session_id,
                "trace_id": payload.get("trace_id"),
                "fall_confirmation": True,
            },
            purpose="fall_confirmation",
        )
        return True
    
    if arbiter.mode in ("FALL_CONFIRMING", "EMERGENCY"):
        print(f"[Arbiter] 当前模式为 {arbiter.mode}，忽略普通唤醒")
        return True

    if(wake_word == "你好小安"):
        voice_alert.play_hello_sound(blocking=True)
    
    send_stt_start(
        client,
        device_id,
        {
            "action": "start",
            "wake_word": wake_word,
            "session_id": payload.get("session_id"),
            "trace_id": payload.get("trace_id"),
        },
        purpose="normal",
    )
    return True

# stt事件回调
def handle_stt_event(client, event, payload, device_id):
    # STT 事件的入口统一在这里收口。
    # 当前最容易出问题的点是：
    # 1. 跌倒确认、服药确认、普通聊天共用同一条 STT 返回链路；
    # 2. 扬声器和麦克风可能挂在同一个 USB 声卡上；
    # 3. 如果 TTS 刚播完就立刻重复拉起 STT，或者 STT 启动失败后状态没回收，
    #    就会出现“麦克风被占用”“重复 start”“会话卡死”的问题。
    #
    # 所以这里的处理顺序必须非常保守：
    # - 先处理 STT error，及时回收 mic_owner 和确认会话状态；
    # - 再处理跌倒确认，因为这是最高优先级；
    # - 再处理“服药确认”这类已经进入追问会话的场景；
    # - 之后才进入普通语音理解流程；
    # - 普通流程里先看本地紧急症状，再看日程查询/确认，最后才交给 LLM 闲聊。
    if event == "error":
        # STT error 一般意味着录音设备没有成功拿到，或者底层录音流程异常退出。
        # 这里必须显式告诉仲裁器“STT 已结束”，否则 arbiter 还会认为麦克风被 stt 占着，
        # 后面新的 start 请求就会一直被拒绝，形成假死。
        arbiter.note_stt_finished()
        with medical_confirmation_start_lock:
            medical_confirmation_stt_pending.discard(payload.get("session_id"))

        # 如果当前这个 session_id 属于“服药确认”会话，
        # 则把这次确认视为失败一次，交给 reminder_service 决定是否稍后继续提醒。
        # 这样即使 USB 声卡还没完全释放，也不会把会话永远卡在 awaiting 状态。
        if medical_reminder_service is not None and medical_reminder_service.handle_confirmation_session_error(payload.get("session_id")):
            send_kws_start(client, device_id)
            return True

        # 非医疗提醒场景下，统一恢复 KWS，回到待唤醒状态。
        send_kws_start(client, device_id)
        return True
    if event != "result":
        return False

    user_text = payload.get("text", "")
    session_id = payload.get("session_id")

    # 只要 STT 有结果返回，不管结果是不是空文本，都先释放 mic_owner。
    # 否则后续 TTS done 之后再次拉 STT 时，arbiter 会误判“麦克风仍被 stt 占用”。
    arbiter.note_stt_finished()
    with medical_confirmation_start_lock:
        medical_confirmation_stt_pending.discard(session_id)

    # 跌倒确认使用独立会话前缀和显式标记，优先级最高。
    # 只要满足其中任意一个条件，都视为“当前结果属于跌倒确认链路”：
    # - 设备上仍有活跃的跌倒确认会话；
    # - STT payload 显式带了 fall_confirmation=True；
    # - session_id 命中了跌倒确认前缀。
    is_fall_confirm_result = (
        get_active_fall_confirmation(device_id) is not None
        or payload.get("fall_confirmation") is True
        or is_fall_confirmation_session(session_id)
    )

    if is_fall_confirm_result:
        # 跌倒确认必须优先消费，避免“需要帮助”“没事”这类结果被误送去聊天或日程模块。
        print(f"[Brain] 跌倒确认收到 STT 结果: {user_text or '<empty>'}")
        handled = handle_fall_confirmation_reply(client, payload, device_id, user_text)
        if handled:
            return True

        # 如果确认会话已经失效，说明这条结果回来得太晚了。
        # 这时直接恢复 KWS，不再把它送去 LLM，避免过期结果污染正常对话。
        print("[Brain] 跌倒确认会话已结束或已失效，忽略本次确认语音，不进入 LLM。")
        send_kws_start(client, device_id)
        return True

    # 服药确认属于“日程提醒派生出来的追问会话”，优先级仅次于跌倒确认。
    # 这里不是靠语义关键词判断，而是靠 session_id 精确匹配，
    # 这样可以避免一句普通的“吃了”被误当成随机某个提醒的确认结果。
    medical_confirmation_result = medical_reminder_service.handle_confirmation_session_result(
        payload.get("session_id"),
        user_text,
    ) if medical_reminder_service is not None else None
    if medical_confirmation_result and medical_confirmation_result.get("handled"):
        reply = medical_confirmation_result.get("reply")
        if reply:
            # 命中“吃过了/吃了/吃完了”等肯定答复时，数据库已经在 reminder_service 内完成写入；
            # 这里仅负责播报确认结果。
            send_tts_speak(
                client,
                device_id,
                {
                    "action": "speak",
                    "text": reply,
                    "session_id": payload.get("session_id") or build_medical_session_id(),
                    "trace_id": payload.get("trace_id") or payload.get("session_id") or build_medical_session_id(),
                },
                purpose="normal",
            )
        else:
            # 没收到有效确认时，不在这里立刻重试 STT。
            # 原因是 USB 声卡场景里，连续 start 很容易再次撞上设备释放窗口。
            # 因此这里只恢复 KWS，下一轮提醒由 reminder_service 的定时器负责触发。
            send_kws_start(client, device_id)
        return True

    if not user_text:
        # 普通 STT 结果为空，说明用户没说话或没识别到有效文本。
        # 这里直接恢复 KWS，不再往下走本地规则或 LLM。
        send_kws_start(client, device_id)
        return True

    print(f"\n[收到语音]: {user_text}")

    # 普通语音链路中，先走本地紧急症状规则。
    # 这样“胸口疼”“喘不过气”“救命”之类不会被日程查询和闲聊吞掉。
    fast_emergency = local_emergency_rules.analyze_text(user_text, alarm_type=2, subject="儿童")
    if fast_emergency:
        symptom_fast = fast_emergency["symptom"]
        publish_emergency_alert(client, symptom=symptom_fast, alarm_type=2, subject="儿童")
        feedback = build_tts_message(fast_emergency["intent"], None, symptom_fast)
        arbiter.begin_emergency(payload.get("session_id"))
        send_tts_speak(
            client,
            device_id,
            {
                "action": "speak",
                "text": feedback,
                "session_id": payload.get("session_id"),
                "trace_id": payload.get("trace_id"),
            },
            purpose="emergency",
        )
        return True

    # 紧急情况之后，再判断是否属于“日程提醒模块”能处理的明确指令：
    # 例如“今天什么时候吃药”“降压药吃过了吗”“我确认吃了降压药”。
    # 这类命令是结构化业务逻辑，优先于闲聊。
    if try_handle_medical_voice_command(payload, device_id, user_text):
        return True

    # 前面的本地规则都没命中，最后才交给 LLM 作为普通聊天处理。
    # 这样可以保证：
    # - 紧急事件优先；
    # - 业务指令优先；
    # - 闲聊兜底。
    start_time = time.time()
    ai_response = call_llm(user_text)
    print(f"[AI 思考耗时]: {time.time() - start_time:.2f}s")
    print(f"[LLM 原始返回]: {ai_response if ai_response else '<empty>'}")
    if not ai_response:
        reply = "我在听，您可以继续说。"
    else:
        reply = ai_response.strip()
        if not reply:
            reply = "我在听，您可以继续说。"
    print(f"[LLM 回复结果]: reply={reply}")
    tts_text = build_tts_message("闲聊", reply)
    purpose = "normal"
    send_tts_speak(
        client,
        device_id,
        {
            "action": "speak",
            "text": tts_text,
            "session_id": payload.get("session_id"),
            "trace_id": payload.get("trace_id"),
        },
        purpose=purpose,
    )
    return True


def handle_tts_event(client, event, payload, device_id):
    if event not in ("done", "stopped"):
        return False

    arbiter.note_tts_finished()
    if arbiter.has_pending_fall_takeover():
        pending_takeover = arbiter.pop_pending_fall_takeover()
        execute_fall_takeover(client, device_id, pending_takeover)
        return True

    pending = get_active_fall_confirmation(device_id)
    if pending and payload.get("session_id") == pending["session_id"]:
        pending["requested_at"] = time.time()
        send_stt_start(
            client,
            device_id,
            {
                "action": "start",
                "wake_word": "跌倒确认",
                "session_id": pending["session_id"],
                "trace_id": pending["trace_id"],
                "fall_confirmation": True,
            },
            purpose="fall_confirmation",
        )
        return True

    if event == "done" and medical_reminder_service is not None:
        medical_reminder_service.mark_initial_reminder_played(payload.get("session_id"))

    if event == "done" and medical_reminder_service is not None and medical_reminder_service.mark_confirmation_prompt_played(payload.get("session_id")):
        schedule_medical_confirmation_stt_start(
            client,
            device_id,
            payload.get("session_id"),
            payload.get("trace_id"),
        )
        return True
    arbiter.complete_session(payload.get("session_id"))
    send_kws_start(client, device_id)
    return True

# 处理视觉事件
def handle_vision_event(client, event, payload, device_id):
    print(f"[Brain] 收到视觉事件: {event}")
    if event == "standing_recovery":
        if get_active_fall_confirmation(device_id):
            print(f"[Brain] standing_recovery 已收到，但当前不再用它取消跌倒确认，避免抖动导致漏报，设备: {device_id}")
            return True
        return False
    if event != "fall_detected":
        return False

    print(f"[Brain] 检测到跌倒，开始跌倒确认流程，设备: {device_id}")
    
    text = payload.get("text", "检测到疑似跌倒，请尽快确认")
    session_id = payload.get("session_id") or build_fall_session_id()
    trace_id = payload.get("trace_id") or session_id
    pending = {
        "text": text,
        "session_id": session_id,
        "trace_id": trace_id,
        "requested_at": time.time(),
        "retry_count": 0,
    }

    pending_fall_confirmations[device_id] = pending
    arbiter.begin_fall_confirming(session_id)
    print("[Brain] 停止 KWS...")
    send_kws_stop(client, device_id)
    if arbiter.speaker_owner == "tts":
        print("[Arbiter] 检测到普通 TTS 正在占用扬声器，先打断 TTS 再进入跌倒确认")
        arbiter.queue_fall_takeover(pending)
        send_tts_stop(client, device_id, trace_id=trace_id)
        return True
    execute_fall_takeover(client, device_id, pending)
    
    return True

def on_message(client, userdata, msg):
    try:
        if msg.topic.startswith("agent/state/"):
            return

        if not msg.topic.startswith("agent/evt/"):
            return

        payload = json.loads(msg.payload.decode("utf-8", errors="ignore"))
        if not isinstance(payload, dict):
            return

        module = payload.get("module")
        event = payload.get("event")
        device_id = extract_device_id_from_topic(msg.topic)

        if module == "kws" and handle_kws_event(client, event, payload, device_id):
            return
        if module == "stt" and handle_stt_event(client, event, payload, device_id):
            return
        if module == "tts" and handle_tts_event(client, event, payload, device_id):
            return
        if module == "vision" and handle_vision_event(client, event, payload, device_id):
            return

    except Exception as e:
        print(f"Error processing message: {e}")

medical_schedule_manager = ScheduleManager()
medical_reminder_service = ReminderService(
    schedule_manager=medical_schedule_manager,
    tts_callback=send_medical_tts,
)

# 主函数
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = on_connect
client.on_message = on_message

try:
    client.connect(MQTT_BROKER, MQTT_PORT, 120)
    client.loop_forever()
except KeyboardInterrupt:
    print("Exiting...")
    if medical_reminder_service is not None:
        medical_reminder_service.stop()
    client.disconnect()
except ConnectionRefusedError:
    print("无法连接到 MQTT Broker,请检查 mosquitto 是否运行。")
