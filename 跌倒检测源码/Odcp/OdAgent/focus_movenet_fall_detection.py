#!/usr/bin/env python3
import sys
SYSTEM_DIST_PACKAGES = '/usr/lib/python3/dist-packages'
if SYSTEM_DIST_PACKAGES not in sys.path:
    sys.path.append(SYSTEM_DIST_PACKAGES)

import signal
import os
import json
import time
import ctypes
from pathlib import Path
from collections import deque
from enum import Enum

import cv2
import numpy as np
import paho.mqtt.client as mqtt
import psutil
try:
    from tflite_runtime.interpreter import Interpreter
except ImportError:
    from tensorflow.lite.python.interpreter import Interpreter

try:
    from hobot_vio import libsrcampy as srcampy
except ImportError:
    from hobot_vio_rdkx5 import libsrcampy as srcampy

try:
    from hobot_dnn import pyeasy_dnn as dnn
except ImportError:
    from hobot_dnn_rdkx5 import pyeasy_dnn as dnn


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_MOVENET_MODEL_PATH = str(PROJECT_ROOT / "models" / "movenet_lightning.tflite")
DEFAULT_FOCUS_MODEL_PATH = os.getenv("FOCUS_MODEL_PATH", "/app/model/basic/fcos_512x512_nv12.bin")

SENSOR_WIDTH = 1920
SENSOR_HEIGHT = 1080
FOCUS_INPUT_SIZE = 512
PERSON_CLASS_NAME = "person"


class FallFsmState(Enum):
    NO_PERSON = "NO PERSON"
    MONITORING = "NORMAL"
    PRE_FALL = "PRE FALL"
    FALLING = "FALLING"
    ON_GROUND = "GROUND"
    FALL_CONFIRMED = "FALL"
    RECOVERY = "RECOVER"


class hbSysMem_t(ctypes.Structure):
    _fields_ = [
        ("phyAddr", ctypes.c_double),
        ("virAddr", ctypes.c_void_p),
        ("memSize", ctypes.c_int)
    ]


class hbDNNQuantiShift_yt(ctypes.Structure):
    _fields_ = [
        ("shiftLen", ctypes.c_int),
        ("shiftData", ctypes.c_char_p)
    ]


class hbDNNQuantiScale_t(ctypes.Structure):
    _fields_ = [
        ("scaleLen", ctypes.c_int),
        ("scaleData", ctypes.POINTER(ctypes.c_float)),
        ("zeroPointLen", ctypes.c_int),
        ("zeroPointData", ctypes.c_char_p)
    ]


class hbDNNTensorShape_t(ctypes.Structure):
    _fields_ = [
        ("dimensionSize", ctypes.c_int * 8),
        ("numDimensions", ctypes.c_int)
    ]


class hbDNNTensorProperties_t(ctypes.Structure):
    _fields_ = [
        ("validShape", hbDNNTensorShape_t),
        ("alignedShape", hbDNNTensorShape_t),
        ("tensorLayout", ctypes.c_int),
        ("tensorType", ctypes.c_int),
        ("shift", hbDNNQuantiShift_yt),
        ("scale", hbDNNQuantiScale_t),
        ("quantiType", ctypes.c_int),
        ("quantizeAxis", ctypes.c_int),
        ("alignedByteSize", ctypes.c_int),
        ("stride", ctypes.c_int * 8)
    ]


class hbDNNTensor_t(ctypes.Structure):
    _fields_ = [
        ("sysMem", hbSysMem_t * 4),
        ("properties", hbDNNTensorProperties_t)
    ]


class FcosPostProcessInfo_t(ctypes.Structure):
    _fields_ = [
        ("height", ctypes.c_int),
        ("width", ctypes.c_int),
        ("ori_height", ctypes.c_int),
        ("ori_width", ctypes.c_int),
        ("score_threshold", ctypes.c_float),
        ("nms_threshold", ctypes.c_float),
        ("nms_top_k", ctypes.c_int),
        ("is_pad_resize", ctypes.c_int)
    ]


libpostprocess = ctypes.CDLL('/usr/lib/libpostprocess.so')
get_postprocess_result = libpostprocess.FcosPostProcess
get_postprocess_result.argtypes = [ctypes.POINTER(FcosPostProcessInfo_t)]
get_postprocess_result.restype = ctypes.c_char_p


def get_tensor_layout(layout):
    if layout == "NCHW":
        return 2
    return 0


def get_hw(properties):
    if properties.layout == "NCHW":
        return properties.shape[2], properties.shape[3]
    return properties.shape[1], properties.shape[2]

# 边界保护,防止裁剪的时候坐标扩张到图像边界之外
def clamp_bbox(bbox, width, height):
    x1, y1, x2, y2 = bbox
    x1 = max(0, min(width - 1, int(round(x1))))
    y1 = max(0, min(height - 1, int(round(y1))))
    x2 = max(0, min(width, int(round(x2))))
    y2 = max(0, min(height, int(round(y2))))
    if x2 <= x1:
        x2 = min(width, x1 + 1)
    if y2 <= y1:
        y2 = min(height, y1 + 1)
    return [x1, y1, x2, y2]


def scale_bbox(bbox, input_w, input_h, output_w, output_h):
    scale_x = output_w / input_w
    scale_y = output_h / input_h
    x1 = int(bbox[0] * scale_x)
    y1 = int(bbox[1] * scale_y)
    x2 = int(bbox[2] * scale_x)
    y2 = int(bbox[3] * scale_y)
    return clamp_bbox([x1, y1, x2, y2], output_w, output_h)

def bbox_iou(box_a, box_b):
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)
    inter_w = max(0, inter_x2 - inter_x1)
    inter_h = max(0, inter_y2 - inter_y1)
    inter_area = inter_w * inter_h
    area_a = max(0, ax2 - ax1) * max(0, ay2 - ay1)
    area_b = max(0, bx2 - bx1) * max(0, by2 - by1)
    union_area = area_a + area_b - inter_area
    if union_area <= 0:
        return 0.0
    return float(inter_area / union_area)

# 外扩bbox
def expand_bbox(bbox, width, height, ratio):
    x1, y1, x2, y2 = bbox
    box_w = x2 - x1
    box_h = y2 - y1
    pad_w = int(box_w * ratio)
    pad_h = int(box_h * ratio)
    return clamp_bbox([x1 - pad_w, y1 - pad_h, x2 + pad_w, y2 + pad_h], width, height)


def nv12_to_bgr(nv12_bytes, width, height):
    yuv = np.frombuffer(nv12_bytes, dtype=np.uint8).reshape((height * 3 // 2, width))
    return cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR_NV12)


def get_display_res():
    disp = srcampy.Display()
    disp_w_small = SENSOR_WIDTH
    disp_h_small = SENSOR_HEIGHT
    try:
        resolution_list = disp.get_display_res()
        if (SENSOR_WIDTH, SENSOR_HEIGHT) in resolution_list:
            return SENSOR_WIDTH, SENSOR_HEIGHT
        for res in resolution_list:
            if res[0] == 0 and res[1] == 0:
                break
            disp_w_small = res[0]
            disp_h_small = res[1]
            if res[0] <= SENSOR_WIDTH and res[1] <= SENSOR_HEIGHT:
                return int(res[0]), int(res[1])
        return int(disp_w_small), int(disp_h_small)
    finally:
        disp.close()


class FocusMoveNetFallDetectionService:
    def __init__(self, movenet_model_path=DEFAULT_MOVENET_MODEL_PATH, focus_model_path=DEFAULT_FOCUS_MODEL_PATH):
        # -------------------- 模型路径与基础配置 --------------------
        self.movenet_model_path = movenet_model_path
        self.focus_model_path = focus_model_path
        self.enable_display = os.getenv("FALL_ENABLE_DISPLAY", "0").lower() not in {"0", "false", "no", "off"}
        if self.enable_display:
            try:
                self.disp_w, self.disp_h = get_display_res()
            except Exception as e:
                print(f"显示初始化失败，自动切换为无显示模式: {e}")
                self.enable_display = False
                self.disp_w, self.disp_h = SENSOR_WIDTH, SENSOR_HEIGHT
        else:
            self.disp_w, self.disp_h = SENSOR_WIDTH, SENSOR_HEIGHT
        
        # -------------------- 硬件与模型实例资源 --------------------
        self.cam = None                # 摄像头实例
        self.disp = None               # 显示器实例
        self.focus_models = None       # Focus 检测模型实例列表 (可能包含多个网络)
        self.output_tensors = None     # Focus 模型的输出张量
        self.output_scale_refs = []    # Focus 模型的输出缩放比例引用
        self.fcos_postprocess_info = None # Focus 模型的后处理信息结构
        
        self.interpreter = None        # MoveNet 姿态模型的 TFLite 解释器
        self.input_details = None      # MoveNet 输入张量信息
        self.output_details = None     # MoveNet 输出张量信息
        
        # -------------------- 运行状态标志 --------------------
        self.model_loaded = False      # 模型是否已成功加载
        self.pose_model_disabled = False # 如果加载失败或内存不足，是否禁用姿态检测
        self.pose_model_error = ""     # 记录姿态模型加载失败的原因
        self.running = False           # 主循环运行标志
        
        # -------------------- 帧率与频率控制 --------------------
        self.frame_count = 0           # 处理的总帧数计数器
        self.last_pose_frame = 0       # 上一次运行姿态检测的帧号
        self.pose_num_threads = max(1, int(os.getenv("MOVENET_NUM_THREADS", str(min(4, os.cpu_count() or 1)))))
        self.base_detection_interval = max(1, int(os.getenv("POSE_DETECTION_INTERVAL", "1")))
        self.max_detection_interval = max(self.base_detection_interval, int(os.getenv("POSE_MAX_DETECTION_INTERVAL", "4")))
        self.detection_interval = self.base_detection_interval
        self.memory_usage_threshold = int(os.getenv("POSE_MEMORY_USAGE_THRESHOLD", "85"))
        
        # -------------------- 历史数据队列 (用于时序平滑与特征计算) --------------------
        self.keypoint_history = deque(maxlen=15)    # 历史关键点坐标，用于计算运动速度
        self.fall_score_history = deque(maxlen=5)   # 历史综合跌倒得分，用于平滑
        self.standing_history = deque(maxlen=3)     # 历史站立得分，用于恢复判定
        self.bbox_feature_history = deque(maxlen=12)# 主目标边界框(bbox)的宽高比和中心点历史，用于计算外框变化
        
        # -------------------- 跌倒状态机阈值配置 --------------------
        # 下面这组阈值不再只服务于“单帧是否跌倒”，而是服务于显式状态机。
        # 整体思路是：
        # 1. PRE_FALL:   风险刚开始抬头，先进入预警态；
        # 2. FALLING:    检测到明显下落或躯干快速转横；
        # 3. ON_GROUND:  已经出现“像是落地后的姿态”；
        # 4. FALL:       在地面状态持续一段时间后再正式报警。
        self.pose_fall_threshold = 0.30            # 姿态检测的单帧基础跌倒阈值
        self.cooldown_period = 15.0                # 报警后的冷却时间(秒)，期间不重复报警
        self.standing_threshold = 0.6              # 单帧判定为站立的最低得分
        
        # 状态机转移的得分阈值
        self.pre_fall_score_threshold = 0.38       # 超过此分进入 PRE_FALL 预警
        self.falling_score_threshold = 0.45        # 超过此分进入 FALLING 下落状态
        self.on_ground_score_threshold = 0.55      # 超过此分进入 ON_GROUND 落地观察状态
        self.recovery_standing_score_threshold = 0.72 # 确认恢复站立需要达到的高分阈值
        self.assisted_ground_pose_threshold = 0.22
        self.low_standing_score_threshold = 0.25
        
        # 状态机超时/持续时间阈值 (用于状态过期重置或确认推进)
        self.pre_fall_timeout_sec = 1.2            # 预警状态最长保持时间，超时回退 NORMAL
        self.falling_timeout_sec = 0.8             # 下落状态最长保持时间，超时回退 NORMAL
        self.on_ground_confirm_duration_sec = 0.4  # 在 GROUND 状态持续多久后，确认为真正的 FALL
        
        # -------------------- 运动与几何特征变化阈值 --------------------
        self.motion_downward_threshold = 0.04      # 髋部/肩部中心在垂直方向(Y轴)每帧下移的最小比例，用于判定"快速下落"
        self.motion_rotation_threshold_deg = 18.0  # 躯干主轴角度变化的阈值(度)，用于判定"快速倾倒"
        
        # -------------------- 告警与恢复布尔标志 --------------------
        self.waiting_for_standing = False          # 跌倒报警后，是否在等待用户重新站起
        self.standing_confirmed = False            # 是否已确认用户重新站起
        self.fall_confirmed = False                # 是否已正式确认并触发了跌倒报警
        self.last_fall_time = 0.0                  # 上一次触发跌倒报警的时间戳
        
        # -------------------- 目标检测(Focus)状态 --------------------
        self.human_present = False                 # 画面中是否存在目标人
        self.human_confidence = 0.0                # 目标人的检测置信度
        self.last_seen_ts = 0                      # 上次看到目标人的时间戳
        
        # -------------------- 姿态检测(MoveNet)最新结果 --------------------
        self.last_pose_result = False              # 上一帧的单帧跌倒判定结果 (旧逻辑遗留)
        self.last_pose_confidence = 0.0            # 上一帧计算出的跌倒置信度得分
        self.last_pose_keypoint_score = 0.0        # 上一帧所有关键点的平均置信度
        self.last_display_keypoints = {}           # 用于在 OSD 上绘制的最新关键点坐标
        
        # -------------------- 绘图与可视化配置 --------------------
        self.keypoint_score_threshold = 0.3        # 只有置信度大于该值的关键点才会被绘制
        self.display_keypoint_indices = list(range(17)) # 默认处理并绘制 MoveNet 的 17 个关键点
        self.display_skeleton_edges = [            # 骨架连线定义，连接相邻的关键点索引
            (0, 1), (0, 2), (1, 3), (2, 4),        # 头部五官
            (0, 5), (0, 6), (5, 6),                # 肩膀与头
            (5, 7), (7, 9), (6, 8), (8, 10),       # 手臂
            (5, 11), (6, 12), (11, 12),            # 躯干(肩到胯)
            (11, 13), (13, 15), (12, 14), (14, 16),# 腿部
        ]
        
        # -------------------- Focus 模型后处理与裁剪参数 --------------------
        self.primary_person_score_threshold = 0.5  # 作为"主目标"的最低检测得分
        self.focus_postprocess_score_threshold = 0.35 # Focus 检测框输出的过滤阈值
        self.focus_nms_threshold = 0.6             # Focus NMS(非极大值抑制) 的 IoU 阈值
        self.focus_nms_top_k = 10                  # NMS 保留的最多检测框数量
        self.crop_expand_ratio = 0.2               # 从检测框裁剪给 MoveNet 时，默认向外扩展 20%
        self.crop_expand_ratio_horizontal = 0.35   # 如果检测框呈横向(宽>高)，则水平方向额外扩展 35% 避免裁断手脚
        
        # -------------------- 外框特征判断阈值 --------------------
        self.horizontal_bbox_ratio_threshold = 1.15# 宽高比(w/h)大于此值认为检测框呈现"横向"
        self.horizontal_ground_ratio_threshold = 1.25
        self.turning_ratio_delta_threshold = 0.45  # 宽高比在短时间内突然增加超过此值，认为发生了"由竖变横"
        self.downward_center_delta_threshold = 0.08# 检测框中心 Y 坐标短时间内下降超过此比例，认为"中心坠落"
        self.ground_cumulative_center_drop_threshold = 0.06
        self.ground_horizontal_min_hits = 3
        
        # -------------------- 目标跟踪参数 --------------------
        self.primary_tracking_iou_weight = 0.35    # 选择主目标时，当前框与上一帧主目标框的 IoU 权重，倾向于稳定跟踪同一个人
        self.last_primary_bbox = None              # 上一帧主目标的边界框坐标
        
        # -------------------- 状态机与调试 --------------------
        self.last_fall_debug = {}                  # 记录最新一帧计算的各项得分与证据，用于 OSD 调试显示
        
        # 使用一个明确的有限状态机来驱动显示和报警，而不是依赖多个布尔值的隐式组合。
        self.fall_fsm_state = FallFsmState.NO_PERSON # 初始状态为无人
        self.fall_state_enter_ts = time.time()       # 记录进入当前状态的时间戳，用于超时计算
        self.last_fsm_reason = "service_init"        # 记录上一次状态转移的原因
        
        # -------------------- 性能统计 --------------------
        self.fps_window_start = time.time()        # FPS 统计窗口起始时间
        self.fps_frame_counter = 0                 # 窗口内处理的帧数
        self.performance_stats = {                 # 性能统计信息
            "fps": 0.0,
            "pose_detection_time": 0.0,
            "memory_usage": 0.0
        }
        self.color_red = 0xFFFF3030
        self.color_green = 0xFF30FF30
        self.color_yellow = 0xFFFFFF30
        self.color_gray = 0xFFC0C0C0
        self.device_id = os.getenv("AGENT_DEVICE_ID", "pi4-001")
        self.topic_vision_cmd = f"agent/cmd/vision/{self.device_id}"
        self.topic_vision_evt = f"agent/evt/vision/{self.device_id}"
        self.topic_vision_state = f"agent/state/vision/{self.device_id}"
        self.mqtt_host = "127.0.0.1"
        self.mqtt_port = 1883
        self.mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.mqtt_connected = False
        self._init_mqtt()

    def _init_mqtt(self):
        self.mqtt_client.on_connect = self.on_mqtt_connect
        self.mqtt_client.on_message = self.on_mqtt_message

    def on_mqtt_connect(self, client, userdata, flags, reason_code, properties=None):
        self.mqtt_connected = True
        client.subscribe(self.topic_vision_cmd)
        self.publish_state("ready")

    def on_mqtt_message(self, client, userdata, msg):
        if msg.topic != self.topic_vision_cmd:
            return
        payload_raw = msg.payload.decode("utf-8", errors="ignore").strip()
        try:
            payload = json.loads(payload_raw)
        except Exception:
            print(f"[Fall] 非法命令载荷: {payload_raw}")
            return
        if not isinstance(payload, dict):
            print(f"[Fall] 非法命令载荷: {payload_raw}")
            return
        action = payload.get("action")
        if action == "query_presence":
            self.publish_presence_result(payload.get("request_id"), payload.get("session_id"), payload.get("trace_id"))

    def connect_mqtt(self):
        try:
            self.mqtt_client.connect(self.mqtt_host, self.mqtt_port, 60)
            self.mqtt_client.loop_start()
        except Exception as e:
            print(f"MQTT 连接失败: {e}")

    def publish_event(self, event, **kwargs):
        payload = {
            "event": event,
            "module": "vision",
            "device_id": self.device_id,
            "ts": int(time.time() * 1000),
        }
        payload.update(kwargs)
        self.mqtt_client.publish(self.topic_vision_evt, json.dumps(payload))

    def publish_state(self, status):
        payload = {
            "module": "vision",
            "device_id": self.device_id,
            "status": status,
            "ts": int(time.time() * 1000),
        }
        try:
            self.mqtt_client.publish(self.topic_vision_state, json.dumps(payload))
        except Exception as e:
            print(f"[Fall] 状态发布失败: {e}")

    def publish_presence_result(self, request_id, session_id=None, trace_id=None):
        """响应外部查询当前跌倒检测状态"""
        self.publish_event(
            "presence_result",
            request_id=request_id,
            session_id=session_id,
            trace_id=trace_id,
            fall_state=self.current_fall_state.value,
            waiting_for_standing=self.waiting_for_standing,
            standing_confirmed=self.standing_confirmed,
            fall_confirmed=self.fall_confirmed,
            last_fall_time=self.last_fall_time,
        )

    def get_current_status(self):
        """获取当前状态信息，供内部使用"""
        return {
            "fall_state": self.current_fall_state.value,
            "waiting_for_standing": self.waiting_for_standing,
            "standing_confirmed": self.standing_confirmed,
            "fall_confirmed": self.fall_confirmed,
            "last_fall_time": self.last_fall_time,
            # 保留内部状态但不对外暴露
            "human_present": self.human_present,
            "human_confidence": self.human_confidence,
            "last_seen_ts": self.last_seen_ts,
        }

    def send_fall_event(self):
        try:
            self.publish_event(
                "fall_detected",
                text="检测到疑似跌倒，请尽快确认",
                human_present=self.human_present,
                human_confidence=self.human_confidence,
                last_seen_ts=self.last_seen_ts,
            )
            print(f"跌倒事件已发布到 MQTT Topic: {self.topic_vision_evt}")
        except Exception as e:
            print(f"MQTT 发布失败: {e}")

    def send_standing_recovery_event(self):
        try:
            self.publish_event(
                "standing_recovery",
                text="人已重新站立，跌倒检测已恢复",
                human_present=self.human_present,
                human_confidence=self.human_confidence,
                last_seen_ts=self.last_seen_ts,
            )
            print(f"站立恢复事件已发布到 MQTT Topic: {self.topic_vision_evt}")
        except Exception as e:
            print(f"MQTT 发布失败: {e}")

    def update_presence(self, primary_person):
        now_sec = time.time()
        present = primary_person is not None
        confidence = float(primary_person["score"]) if primary_person is not None else 0.0
        # 只更新内部状态，不再上报变化
        self.human_present = present
        self.human_confidence = confidence
        if present:
            self.last_seen_ts = int(now_sec * 1000)

    def load_pose_model(self):
        if self.model_loaded:
            return True
        if self.pose_model_disabled:
            return False
        try:
            memory_percent = psutil.virtual_memory().percent
            if memory_percent > self.memory_usage_threshold:
                print(f"内存使用率过高 ({memory_percent}%)，延迟加载 MoveNet")
                return False
            self.interpreter = Interpreter(model_path=self.movenet_model_path, num_threads=self.pose_num_threads)
            self.interpreter.allocate_tensors()
            self.input_details = self.interpreter.get_input_details()
            self.output_details = self.interpreter.get_output_details()
            self.model_loaded = True
            print(f"MoveNet 模型加载完成，threads={self.pose_num_threads}, interval={self.detection_interval}")
            return True
        except Exception as e:
            self.pose_model_disabled = True
            self.pose_model_error = str(e)
            print(f"MoveNet 模型加载失败: {e}")
            print(f"当前 NumPy 版本: {np.__version__}")
            print("检测到 MoveNet 运行时与 NumPy ABI 可能不兼容，通常需要 NumPy 1.23/1.24 或与当前 NumPy 匹配的 tflite-runtime。")
            print("已暂停姿态推理，避免重复刷屏。")
            return False

    def init_focus_model(self):
        self.focus_models = dnn.load(self.focus_model_path)
        self.fcos_postprocess_info = FcosPostProcessInfo_t()
        self.fcos_postprocess_info.height = FOCUS_INPUT_SIZE
        self.fcos_postprocess_info.width = FOCUS_INPUT_SIZE
        self.fcos_postprocess_info.ori_height = self.disp_h
        self.fcos_postprocess_info.ori_width = self.disp_w
        self.fcos_postprocess_info.score_threshold = self.focus_postprocess_score_threshold
        self.fcos_postprocess_info.nms_threshold = self.focus_nms_threshold
        self.fcos_postprocess_info.nms_top_k = self.focus_nms_top_k
        self.fcos_postprocess_info.is_pad_resize = 0
        self.output_tensors = (hbDNNTensor_t * len(self.focus_models[0].outputs))()
        self.output_scale_refs = []
        for i, output in enumerate(self.focus_models[0].outputs):
            self.output_tensors[i].properties.tensorLayout = get_tensor_layout(output.properties.layout)
            if len(output.properties.scale_data) == 0:
                self.output_tensors[i].properties.quantiType = 0
            else:
                self.output_tensors[i].properties.quantiType = 2
                scale_data_tmp = output.properties.scale_data.reshape(1, 1, 1, output.properties.shape[3])
                self.output_scale_refs.append(scale_data_tmp)
                self.output_tensors[i].properties.scale.scaleData = scale_data_tmp.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
            for j in range(len(output.properties.shape)):
                self.output_tensors[i].properties.validShape.dimensionSize[j] = output.properties.shape[j]
                self.output_tensors[i].properties.alignedShape.dimensionSize[j] = output.properties.shape[j]

    def init_camera_display(self):
        self.cam = srcampy.Camera()
        h, w = get_hw(self.focus_models[0].inputs[0].properties)
        self.cam.open_cam(0, -1, -1, [w, self.disp_w], [h, self.disp_h], SENSOR_HEIGHT, SENSOR_WIDTH)
        if not self.enable_display:
            print("跌倒检测已启用无显示模式")
            return
        self.disp = srcampy.Display()
        self.disp.display(0, self.disp_w, self.disp_h)
        srcampy.bind(self.cam, self.disp)
        self.disp.display(3, self.disp_w, self.disp_h)

    def preprocess_frame(self, frame):
        if not self.model_loaded:
            return None
        try:
            input_shape = self.input_details[0]['shape']
            height, width = input_shape[1], input_shape[2]
            source_h, source_w = frame.shape[:2]
            scale = min(width / max(source_w, 1), height / max(source_h, 1))
            resized_w = max(1, int(round(source_w * scale)))
            resized_h = max(1, int(round(source_h * scale)))
            resized = cv2.resize(frame, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR)
            canvas = np.zeros((height, width, 3), dtype=np.uint8)
            pad_x = (width - resized_w) // 2
            pad_y = (height - resized_h) // 2
            canvas[pad_y:pad_y + resized_h, pad_x:pad_x + resized_w] = resized
            input_dtype = self.input_details[0]['dtype']
            if input_dtype == np.uint8:
                input_tensor = np.expand_dims(canvas, axis=0).astype(np.uint8)
            else:
                normalized = canvas.astype(np.float32) / 255.0
                input_tensor = np.expand_dims(normalized, axis=0)
            return input_tensor, {
                "input_width": width,
                "input_height": height,
                "source_width": source_w,
                "source_height": source_h,
                "scale": scale,
                "pad_x": pad_x,
                "pad_y": pad_y,
            }
        except Exception as e:
            print(f"图像预处理失败: {e}")
            return None

    def remap_keypoints_from_letterbox(self, keypoints, transform):
        remapped = np.array(keypoints, dtype=np.float32, copy=True)
        if transform is None:
            return remapped
        input_width = max(1.0, float(transform["input_width"]))
        input_height = max(1.0, float(transform["input_height"]))
        source_width = max(1.0, float(transform["source_width"]))
        source_height = max(1.0, float(transform["source_height"]))
        scale = max(float(transform["scale"]), 1e-6)
        pad_x = float(transform["pad_x"])
        pad_y = float(transform["pad_y"])
        for index in range(len(remapped)):
            kp_y, kp_x, kp_score = remapped[index]
            pixel_x = float(kp_x) * input_width
            pixel_y = float(kp_y) * input_height
            source_x = (pixel_x - pad_x) / scale
            source_y = (pixel_y - pad_y) / scale
            remapped[index][1] = float(np.clip(source_x / source_width, 0.0, 1.0))
            remapped[index][0] = float(np.clip(source_y / source_height, 0.0, 1.0))
            remapped[index][2] = float(kp_score)
        return remapped

    def detect_keypoints(self, frame):
        if not self.model_loaded:
            return None
        try:
            start_time = time.time()
            preprocess_result = self.preprocess_frame(frame)
            if preprocess_result is None:
                return None
            input_tensor, transform = preprocess_result
            self.interpreter.set_tensor(self.input_details[0]['index'], input_tensor)
            self.interpreter.invoke()
            keypoints_with_scores = self.interpreter.get_tensor(self.output_details[0]['index'])
            self.performance_stats["pose_detection_time"] = time.time() - start_time
            return self.remap_keypoints_from_letterbox(keypoints_with_scores[0][0], transform)
        except Exception as e:
            print(f"关键点检测失败: {e}")
            return None

    def extract_body_axis_metrics(self, keypoints):
        # 这里提取的是状态机最关心的“人体主轴信息”。
        # 我们不直接依赖 17 个点全部稳定，而是优先使用肩、胯、膝这三组关键点，
        # 因为它们最能描述“人是竖着、斜着，还是横着”。
        if keypoints is None or len(keypoints) < 17:
            return None
        shoulder_y = float((keypoints[5][0] + keypoints[6][0]) / 2)
        shoulder_x = float((keypoints[5][1] + keypoints[6][1]) / 2)
        hip_y = float((keypoints[11][0] + keypoints[12][0]) / 2)
        hip_x = float((keypoints[11][1] + keypoints[12][1]) / 2)
        knee_y = float((keypoints[13][0] + keypoints[14][0]) / 2)
        shoulder_confidence = float((keypoints[5][2] + keypoints[6][2]) / 2)
        hip_confidence = float((keypoints[11][2] + keypoints[12][2]) / 2)
        knee_confidence = float((keypoints[13][2] + keypoints[14][2]) / 2)
        dx = shoulder_x - hip_x
        dy = shoulder_y - hip_y
        torso_angle_deg = float(np.degrees(np.arctan2(abs(dy), max(abs(dx), 1e-6))))
        vertical_ratio = float(abs(dy) / max(abs(dx), 0.01))
        return {
            "shoulder_y": shoulder_y,
            "shoulder_x": shoulder_x,
            "hip_y": hip_y,
            "hip_x": hip_x,
            "knee_y": knee_y,
            "shoulder_confidence": shoulder_confidence,
            "hip_confidence": hip_confidence,
            "knee_confidence": knee_confidence,
            "torso_angle_deg": torso_angle_deg,
            "vertical_ratio": vertical_ratio,
        }

    def analyze_standing_pattern(self, keypoints):
        # 站立判定仍然保留“肩在膝上、胯在膝上、躯干偏竖直”这三个核心条件。
        # 但这里除了返回 bool，也返回 score，方便状态机决定：
        # 是真正恢复站立，还是只是短暂抬头/半蹲。
        metrics = self.extract_body_axis_metrics(keypoints)
        if metrics is None:
            return False, 0.0
        try:
            hip_y = metrics["hip_y"]
            knee_y = metrics["knee_y"]
            shoulder_y = metrics["shoulder_y"]
            hip_confidence = metrics["hip_confidence"]
            knee_confidence = metrics["knee_confidence"]
            shoulder_confidence = metrics["shoulder_confidence"]
            confidence_ok = hip_confidence > 0.3 and knee_confidence > 0.3 and shoulder_confidence > 0.3
            if not confidence_ok:
                return False, 0.0
            standing_score = 0.0
            if shoulder_y < knee_y:
                standing_score += 0.5
            if hip_y < knee_y:
                standing_score += 0.3
            hip_x = metrics["hip_x"]
            shoulder_x = metrics["shoulder_x"]
            if abs(hip_x - shoulder_x) < 0.1:
                vertical_ratio = abs(shoulder_y - hip_y) / max(abs(hip_x - shoulder_x), 0.01)
                if vertical_ratio > 2.0:
                    standing_score += 0.2
            return standing_score > self.standing_threshold, float(min(1.0, standing_score))
        except Exception as e:
            print(f"站立分析失败: {e}")
            return False, 0.0

    def compute_motion_evidence(self, current_metrics):
        # 跌倒是“过程事件”，所以必须引入速度/旋转信息。
        # 这里利用上一帧关键点来估算：
        # 1. hip/shoulder 是否快速下移；
        # 2. 躯干是否从竖直快速转向水平。
        if current_metrics is None or not self.keypoint_history:
            return {
                "downward_score": 0.0,
                "rotation_score": 0.0,
                "hip_drop": 0.0,
                "shoulder_drop": 0.0,
                "angle_delta_deg": 0.0,
            }
        previous_metrics = self.extract_body_axis_metrics(self.keypoint_history[-1])
        if previous_metrics is None:
            return {
                "downward_score": 0.0,
                "rotation_score": 0.0,
                "hip_drop": 0.0,
                "shoulder_drop": 0.0,
                "angle_delta_deg": 0.0,
            }
        hip_drop = current_metrics["hip_y"] - previous_metrics["hip_y"]
        shoulder_drop = current_metrics["shoulder_y"] - previous_metrics["shoulder_y"]
        angle_delta_deg = previous_metrics["torso_angle_deg"] - current_metrics["torso_angle_deg"]
        downward_motion = max(hip_drop, shoulder_drop)
        downward_score = float(
            np.clip((downward_motion - self.motion_downward_threshold) * 3.6, 0.0, 0.22)
        )
        rotation_score = float(
            np.clip((angle_delta_deg - self.motion_rotation_threshold_deg) / 100.0, 0.0, 0.18)
        )
        return {
            "downward_score": downward_score,
            "rotation_score": rotation_score,
            "hip_drop": float(hip_drop),
            "shoulder_drop": float(shoulder_drop),
            "angle_delta_deg": float(angle_delta_deg),
        }

    def get_recent_bbox_evidence(self):
        if not self.bbox_feature_history:
            return {
                "horizontal_score": 0.0,
                "transition_score": 0.0,
                "downward_score": 0.0,
                "persistence_score": 0.0,
                "ground_persistence_score": 0.0,
                "cumulative_drop_score": 0.0,
                "horizontal_hits": 0,
                "max_aspect_ratio": 0.0,
            }
        recent = list(self.bbox_feature_history)[-6:]
        horizontal_score = max(item["horizontal_score"] for item in recent)
        transition_score = max(item["transition_score"] for item in recent)
        downward_score = max(item["downward_score"] for item in recent)
        max_aspect_ratio = max(item["aspect_ratio"] for item in recent)
        horizontal_hits = sum(item["aspect_ratio"] >= self.horizontal_ground_ratio_threshold for item in recent)
        persistence_hits = sum(item["horizontal_score"] >= 0.12 or item["aspect_ratio"] >= self.horizontal_ground_ratio_threshold for item in recent)
        persistence_score = 0.12 if persistence_hits >= 2 else 0.0
        ground_persistence_score = float(np.clip((horizontal_hits - 1) * 0.06, 0.0, 0.18))
        cumulative_center_drop = max(0.0, recent[-1]["center_y"] - recent[0]["center_y"])
        cumulative_drop_score = float(
            np.clip((cumulative_center_drop - self.ground_cumulative_center_drop_threshold) * 1.6, 0.0, 0.18)
        )
        return {
            "horizontal_score": float(horizontal_score),
            "transition_score": float(transition_score),
            "downward_score": float(downward_score),
            "persistence_score": float(persistence_score),
            "ground_persistence_score": float(ground_persistence_score),
            "cumulative_drop_score": float(cumulative_drop_score),
            "horizontal_hits": int(horizontal_hits),
            "max_aspect_ratio": float(max_aspect_ratio),
        }

    def analyze_fall_pattern(self, keypoints):
        # 这个函数现在不再只回答“当前帧是不是跌倒”，
        # 而是产出状态机需要的一整组证据：
        # - pose_score:     静态姿态像不像倒地
        # - motion_score:   当前是不是在快速下落/转横
        # - bbox_score:     检测框是否从竖变横、中心是否下沉
        # - standing_score: 有没有明显恢复站立
        # 这些证据随后交给 update_fall_state_machine 做状态转移。
        metrics = self.extract_body_axis_metrics(keypoints)
        if metrics is None:
            return None
        try:
            hip_y = metrics["hip_y"]
            knee_y = metrics["knee_y"]
            shoulder_y = metrics["shoulder_y"]
            hip_confidence = metrics["hip_confidence"]
            knee_confidence = metrics["knee_confidence"]
            shoulder_confidence = metrics["shoulder_confidence"]
            confidence_ok = hip_confidence > 0.3 and knee_confidence > 0.3 and shoulder_confidence > 0.3
            pose_score = 0.0
            if shoulder_y > knee_y:
                pose_score += 0.35
            if hip_y > knee_y:
                pose_score += 0.25
            hip_x = metrics["hip_x"]
            shoulder_x = metrics["shoulder_x"]
            if abs(hip_x - shoulder_x) > 0.05:
                vertical_ratio = abs(shoulder_y - hip_y) / abs(hip_x - shoulder_x)
                if vertical_ratio < 1.0:
                    pose_score += 0.2
            if confidence_ok:
                pose_score += 0.1
            bbox_evidence = self.get_recent_bbox_evidence()
            motion_evidence = self.compute_motion_evidence(metrics)
            is_standing, standing_score = self.analyze_standing_pattern(keypoints)
            lying_axis_score = 0.0
            if metrics["vertical_ratio"] < 1.25:
                lying_axis_score += 0.18
            if bbox_evidence["max_aspect_ratio"] >= self.horizontal_ground_ratio_threshold:
                lying_axis_score += 0.14
            if standing_score <= self.low_standing_score_threshold:
                lying_axis_score += 0.08
            if confidence_ok:
                lying_axis_score += 0.06
            combined_score = min(
                1.0,
                pose_score
                + bbox_evidence["horizontal_score"]
                + bbox_evidence["transition_score"]
                + bbox_evidence["downward_score"]
                + bbox_evidence["persistence_score"]
                + bbox_evidence["ground_persistence_score"]
                + bbox_evidence["cumulative_drop_score"]
                + motion_evidence["downward_score"]
                + motion_evidence["rotation_score"]
            )
            pre_fall_score = min(
                1.0,
                pose_score * 0.45
                + bbox_evidence["transition_score"]
                + max(bbox_evidence["downward_score"], motion_evidence["downward_score"])
                + motion_evidence["rotation_score"]
            )
            falling_score = min(
                1.0,
                bbox_evidence["transition_score"]
                + max(bbox_evidence["downward_score"], motion_evidence["downward_score"])
                + motion_evidence["rotation_score"]
                + pose_score * 0.5
            )
            on_ground_score = min(
                1.0,
                pose_score
                + bbox_evidence["horizontal_score"]
                + bbox_evidence["persistence_score"]
                + bbox_evidence["ground_persistence_score"]
                + bbox_evidence["cumulative_drop_score"]
                + bbox_evidence["downward_score"] * 0.5
            )
            prefall_ready = pre_fall_score >= self.pre_fall_score_threshold
            falling_ready = falling_score >= self.falling_score_threshold
            assisted_ground_score = min(
                1.0,
                pose_score * 0.7
                + lying_axis_score
                + bbox_evidence["horizontal_score"]
                + bbox_evidence["persistence_score"]
                + bbox_evidence["ground_persistence_score"]
                + bbox_evidence["cumulative_drop_score"]
            )
            assisted_ground_ready = (
                assisted_ground_score >= self.on_ground_score_threshold
                and bbox_evidence["horizontal_hits"] >= self.ground_horizontal_min_hits
                and standing_score < self.standing_threshold
                and (
                    pose_score >= self.assisted_ground_pose_threshold
                    or lying_axis_score >= 0.22
                )
            )
            on_ground_ready = (
                on_ground_score >= self.on_ground_score_threshold and pose_score >= self.pose_fall_threshold
            ) or assisted_ground_ready
            self.last_fall_debug = {
                "pose_score": float(min(1.0, pose_score)),
                "lying_axis_score": float(min(1.0, lying_axis_score)),
                "horizontal_score": bbox_evidence["horizontal_score"],
                "bbox_transition_score": bbox_evidence["transition_score"],
                "bbox_downward_score": bbox_evidence["downward_score"],
                "persistence_score": bbox_evidence["persistence_score"],
                "ground_persistence_score": bbox_evidence["ground_persistence_score"],
                "cumulative_drop_score": bbox_evidence["cumulative_drop_score"],
                "motion_downward_score": motion_evidence["downward_score"],
                "motion_rotation_score": motion_evidence["rotation_score"],
                "standing_score": standing_score,
                "assisted_ground_score": float(assisted_ground_score),
                "horizontal_hits": int(bbox_evidence["horizontal_hits"]),
            }
            return {
                "metrics": metrics,
                "pose_score": float(min(1.0, pose_score)),
                "combined_score": float(combined_score),
                "pre_fall_score": float(pre_fall_score),
                "falling_score": float(falling_score),
                "on_ground_score": float(on_ground_score),
                "assisted_ground_score": float(assisted_ground_score),
                "prefall_ready": bool(prefall_ready),
                "falling_ready": bool(falling_ready),
                "assisted_ground_ready": bool(assisted_ground_ready),
                "on_ground_ready": bool(on_ground_ready),
                "standing": bool(is_standing),
                "standing_score": float(standing_score),
                "bbox_evidence": bbox_evidence,
                "motion_evidence": motion_evidence,
            }
        except Exception as e:
            print(f"跌倒分析失败: {e}")
            return None

    # 框选中主检测人
    def choose_primary_person(self, detections):
        best_person = None
        best_area = -1
        for det in detections:
            if det.get("name") != PERSON_CLASS_NAME: #检测当前是否有人
                continue
            score = float(det.get("score", 0.0))
            if score < self.primary_person_score_threshold:
                continue
            bbox = clamp_bbox(det.get("bbox", [0, 0, 0, 0]), FOCUS_INPUT_SIZE, FOCUS_INPUT_SIZE)
            area = max(0, bbox[2] - bbox[0]) * max(0, bbox[3] - bbox[1])
            area_ratio = area / float(FOCUS_INPUT_SIZE * FOCUS_INPUT_SIZE)
            tracking_iou = bbox_iou(bbox, self.last_primary_bbox) if self.last_primary_bbox is not None else 0.0
            ranking_score = score * 0.3 + area_ratio * 0.35 + tracking_iou * self.primary_tracking_iou_weight
            if ranking_score > best_area:
                best_area = ranking_score
                best_person = {
                    "bbox": bbox,
                    "score": score,
                    "area": area,
                    "name": PERSON_CLASS_NAME,
                    "aspect_ratio": float((bbox[2] - bbox[0]) / max(1, bbox[3] - bbox[1])),
                    "tracking_iou": tracking_iou,
                }
        return best_person

    def postprocess_focus_outputs(self, outputs):
        strides = [8, 16, 32, 64, 128]
        for i in range(len(strides)):
            if self.output_tensors[i].properties.quantiType == 0:
                self.output_tensors[i].sysMem[0].virAddr = ctypes.cast(outputs[i].ctypes.data_as(ctypes.POINTER(ctypes.c_float)), ctypes.c_void_p)
                self.output_tensors[i + 5].sysMem[0].virAddr = ctypes.cast(outputs[i + 5].ctypes.data_as(ctypes.POINTER(ctypes.c_float)), ctypes.c_void_p)
                self.output_tensors[i + 10].sysMem[0].virAddr = ctypes.cast(outputs[i + 10].ctypes.data_as(ctypes.POINTER(ctypes.c_float)), ctypes.c_void_p)
            else:
                self.output_tensors[i].sysMem[0].virAddr = ctypes.cast(outputs[i].ctypes.data_as(ctypes.POINTER(ctypes.c_int32)), ctypes.c_void_p)
                self.output_tensors[i + 5].sysMem[0].virAddr = ctypes.cast(outputs[i + 5].ctypes.data_as(ctypes.POINTER(ctypes.c_int32)), ctypes.c_void_p)
                self.output_tensors[i + 10].sysMem[0].virAddr = ctypes.cast(outputs[i + 10].ctypes.data_as(ctypes.POINTER(ctypes.c_int32)), ctypes.c_void_p)
            libpostprocess.FcosdoProcess(
                self.output_tensors[i],
                self.output_tensors[i + 5],
                self.output_tensors[i + 10],
                ctypes.pointer(self.fcos_postprocess_info),
                i
            )
        result_str = get_postprocess_result(ctypes.pointer(self.fcos_postprocess_info)).decode('utf-8')
        start_index = result_str.find('[')
        if start_index < 0:
            return []
        try:
            return json.loads(result_str[start_index:])
        except Exception as e:
            print(f"FOCUS 后处理解析失败: {e}")
            return []

    def should_run_pose(self):
        self.frame_count += 1
        if self.frame_count % 30 == 0:
            memory_percent = psutil.virtual_memory().percent
            self.performance_stats["memory_usage"] = memory_percent
            if memory_percent > self.memory_usage_threshold:
                self.detection_interval = min(self.max_detection_interval, self.detection_interval + 1)
                return False
            if self.detection_interval > self.base_detection_interval:
                self.detection_interval -= 1
        if self.frame_count - self.last_pose_frame < self.detection_interval:
            return False
        self.last_pose_frame = self.frame_count
        return True

    def set_fall_state(self, new_state, reason, now_sec=None):
        # 统一从这里切换状态，目的是：
        # 1. 让状态变更有单一入口，便于调试；
        # 2. 在切换时同步旧变量，兼容现有 MQTT / OSD / 逻辑字段；
        # 3. 让“为什么进入这个状态”被记录下来。
        if now_sec is None:
            now_sec = time.time()
        if new_state == self.fall_fsm_state:
            return
        self.fall_fsm_state = new_state
        self.fall_state_enter_ts = now_sec
        self.last_fsm_reason = reason
        self.fall_confirmed = new_state == FallFsmState.FALL_CONFIRMED
        self.waiting_for_standing = new_state == FallFsmState.RECOVERY
        if new_state != FallFsmState.RECOVERY:
            self.standing_history.clear()
        if new_state in (FallFsmState.MONITORING, FallFsmState.NO_PERSON):
            self.standing_confirmed = False
            self.fall_score_history.clear()
        if new_state == FallFsmState.NO_PERSON:
            self.keypoint_history.clear()
        print(f"[FallFSM] -> {new_state.value}: {reason}")

    def get_fall_state_elapsed(self, now_sec=None):
        if now_sec is None:
            now_sec = time.time()
        return now_sec - self.fall_state_enter_ts

    def update_fall_state_machine(self, primary_person, fall_analysis):
        # 这是当前文件最核心的部分：
        # 它把“单帧特征”变成“事件过程”。
        #
        # 状态流转如下：
        # NO_PERSON -> MONITORING -> PRE_FALL -> FALLING -> ON_GROUND -> FALL
        #                                               └-----------------> RECOVER -> MONITORING
        #
        # 设计原则：
        # - PRE_FALL：只表示可疑，不报警；
        # - FALLING：必须看见明显下落或转横；
        # - ON_GROUND：必须像是已经落地；
        # - FALL：必须在地面状态维持一段时间，避免把弯腰/坐下误判成跌倒。
        now_sec = time.time()
        if primary_person is None or fall_analysis is None:
            self.set_fall_state(FallFsmState.NO_PERSON, "no_person_or_no_pose", now_sec)
            return
        state = self.fall_fsm_state
        elapsed = self.get_fall_state_elapsed(now_sec)
        combined_score = fall_analysis["combined_score"]
        self.fall_score_history.append(combined_score)
        if state == FallFsmState.NO_PERSON:
            self.set_fall_state(FallFsmState.MONITORING, "person_detected", now_sec)
            state = self.fall_fsm_state
            elapsed = 0.0
        if state == FallFsmState.MONITORING:
            if fall_analysis["on_ground_ready"]:
                self.set_fall_state(FallFsmState.ON_GROUND, "direct_ground_pose", now_sec)
            elif fall_analysis["falling_ready"]:
                self.set_fall_state(FallFsmState.FALLING, "dynamic_falling_signal", now_sec)
            elif fall_analysis["prefall_ready"]:
                self.set_fall_state(FallFsmState.PRE_FALL, "risk_rising", now_sec)
            return
        if state == FallFsmState.PRE_FALL:
            if fall_analysis["standing"] and combined_score < 0.35:
                self.set_fall_state(FallFsmState.MONITORING, "standing_recovered_from_prefall", now_sec)
            elif fall_analysis["on_ground_ready"]:
                self.set_fall_state(FallFsmState.ON_GROUND, "prefall_to_ground", now_sec)
            elif fall_analysis["falling_ready"]:
                self.set_fall_state(FallFsmState.FALLING, "prefall_to_falling", now_sec)
            elif elapsed > self.pre_fall_timeout_sec and not fall_analysis["prefall_ready"]:
                self.set_fall_state(FallFsmState.MONITORING, "prefall_timeout", now_sec)
            return
        if state == FallFsmState.FALLING:
            if fall_analysis["on_ground_ready"]:
                self.set_fall_state(FallFsmState.ON_GROUND, "falling_to_ground", now_sec)
            elif fall_analysis["standing"] and combined_score < 0.4:
                self.set_fall_state(FallFsmState.MONITORING, "falling_cancelled", now_sec)
            elif elapsed > self.falling_timeout_sec and not fall_analysis["falling_ready"]:
                self.set_fall_state(FallFsmState.MONITORING, "falling_timeout", now_sec)
            return
        if state == FallFsmState.ON_GROUND:
            if fall_analysis["standing"] and combined_score < 0.45:
                self.set_fall_state(FallFsmState.MONITORING, "ground_pose_recovered", now_sec)
            elif elapsed >= self.on_ground_confirm_duration_sec and fall_analysis["on_ground_ready"]:
                if now_sec - self.last_fall_time > self.cooldown_period:
                    self.last_fall_time = now_sec
                    self.trigger_fall_alert()
                self.set_fall_state(FallFsmState.FALL_CONFIRMED, "ground_duration_confirmed", now_sec)
            elif not fall_analysis["prefall_ready"] and combined_score < 0.35:
                self.set_fall_state(FallFsmState.MONITORING, "ground_signal_lost", now_sec)
            return
        if state == FallFsmState.FALL_CONFIRMED:
            if fall_analysis["standing"] and fall_analysis["standing_score"] >= self.recovery_standing_score_threshold:
                self.standing_history.append(True)
                self.set_fall_state(FallFsmState.RECOVERY, "standing_after_fall", now_sec)
            return
        if state == FallFsmState.RECOVERY:
            if fall_analysis["standing"] and fall_analysis["standing_score"] >= self.recovery_standing_score_threshold:
                self.standing_history.append(True)
                if len(self.standing_history) >= 3 and sum(self.standing_history) >= 3:
                    self.standing_confirmed = True
                    self.send_standing_recovery_event()
                    self.set_fall_state(FallFsmState.MONITORING, "recovery_confirmed", now_sec)
            else:
                self.standing_history.clear()
                if fall_analysis["on_ground_ready"]:
                    self.set_fall_state(FallFsmState.FALL_CONFIRMED, "recovery_failed_back_to_ground", now_sec)

    def trigger_fall_alert(self):
        print("检测到跌倒！")
        self.send_fall_event()

    def update_person_tracking(self, primary_person):
        if primary_person is None:
            self.last_primary_bbox = None
            self.bbox_feature_history.clear()
            return
        bbox = primary_person["bbox"]
        width = max(1, bbox[2] - bbox[0])
        height = max(1, bbox[3] - bbox[1])
        feature = {
            "bbox": list(bbox),
            "aspect_ratio": float(width / height),
            "center_y": float((bbox[1] + bbox[3]) / 2 / FOCUS_INPUT_SIZE),
            "horizontal_score": 0.0,
            "transition_score": 0.0,
            "downward_score": 0.0,
        }
        feature["horizontal_score"] = float(
            np.clip((feature["aspect_ratio"] - self.horizontal_bbox_ratio_threshold) * 0.45, 0.0, 0.22)
        )
        if self.last_primary_bbox is not None:
            prev_bbox = self.last_primary_bbox
            prev_width = max(1, prev_bbox[2] - prev_bbox[0])
            prev_height = max(1, prev_bbox[3] - prev_bbox[1])
            prev_aspect_ratio = prev_width / prev_height
            prev_center_y = (prev_bbox[1] + prev_bbox[3]) / 2 / FOCUS_INPUT_SIZE
            aspect_delta = feature["aspect_ratio"] - prev_aspect_ratio
            center_delta = feature["center_y"] - prev_center_y
            if (
                prev_aspect_ratio < 0.9
                and feature["aspect_ratio"] > self.horizontal_bbox_ratio_threshold
                and aspect_delta > self.turning_ratio_delta_threshold
            ):
                feature["transition_score"] = float(np.clip(0.12 + aspect_delta * 0.18, 0.0, 0.25))
            if center_delta > self.downward_center_delta_threshold:
                feature["downward_score"] = float(np.clip(center_delta * 1.8, 0.0, 0.18))
        self.bbox_feature_history.append(feature)
        self.last_primary_bbox = list(bbox)

    def build_pose_crop_bbox(self, bbox, frame_width, frame_height):
        width = max(1, bbox[2] - bbox[0])
        height = max(1, bbox[3] - bbox[1])
        aspect_ratio = width / height
        expand_ratio = self.crop_expand_ratio_horizontal if aspect_ratio > 1.0 else self.crop_expand_ratio
        expanded_bbox = expand_bbox(bbox, frame_width, frame_height, expand_ratio)
        expanded_width = max(1, expanded_bbox[2] - expanded_bbox[0])
        expanded_height = max(1, expanded_bbox[3] - expanded_bbox[1])
        side_length = max(expanded_width, expanded_height)
        center_x = (expanded_bbox[0] + expanded_bbox[2]) / 2.0
        center_y = (expanded_bbox[1] + expanded_bbox[3]) / 2.0
        square_bbox = [
            center_x - side_length / 2.0,
            center_y - side_length / 2.0,
            center_x + side_length / 2.0,
            center_y + side_length / 2.0,
        ]
        return clamp_bbox(square_bbox, frame_width, frame_height)

    # 裁剪出被检测人所在的框
    def crop_primary_person(self, frame_bgr, bbox):
        crop_bbox = self.build_pose_crop_bbox(bbox, frame_bgr.shape[1], frame_bgr.shape[0])
        x1, y1, x2, y2 = crop_bbox
        crop = frame_bgr[y1:y2, x1:x2]
        if crop.size == 0:
            return None, crop_bbox
        return crop, crop_bbox

    def encode_text(self, text):
        return text.encode("gb2312", errors="ignore")

    def map_keypoints_to_display(self, keypoints, crop_bbox):
        display_keypoints = {}
        crop_x1, crop_y1, crop_x2, crop_y2 = crop_bbox
        crop_width = max(1, crop_x2 - crop_x1)
        crop_height = max(1, crop_y2 - crop_y1)
        for index in self.display_keypoint_indices:
            if index >= len(keypoints):
                continue
            kp_y, kp_x, kp_score = keypoints[index]
            kp_score = float(kp_score)
            if kp_score < self.keypoint_score_threshold:
                continue
            source_x = crop_x1 + float(kp_x) * crop_width
            source_y = crop_y1 + float(kp_y) * crop_height
            display_x = int(round(source_x * self.disp_w / FOCUS_INPUT_SIZE))
            display_y = int(round(source_y * self.disp_h / FOCUS_INPUT_SIZE))
            display_keypoints[index] = (
                max(0, min(self.disp_w - 1, display_x)),
                max(0, min(self.disp_h - 1, display_y)),
                kp_score,
            )
        return display_keypoints

    def draw_point_marker(self, x, y, color):
        marker_half = 5
        x1 = max(0, x - marker_half)
        y1 = max(0, y - marker_half)
        x2 = min(self.disp_w - 1, x + marker_half)
        y2 = min(self.disp_h - 1, y + marker_half)
        self.disp.set_graph_rect(x1, y1, x2, y2, 2, 0, color)

    def draw_segment_markers(self, start_point, end_point, color):
        x1, y1 = start_point
        x2, y2 = end_point
        distance = max(abs(x2 - x1), abs(y2 - y1))
        steps = max(2, min(12, distance // 18 if distance > 0 else 2))
        for step in range(steps + 1):
            alpha = step / steps
            x = int(round(x1 + (x2 - x1) * alpha))
            y = int(round(y1 + (y2 - y1) * alpha))
            self.draw_point_marker(x, y, color)

    def draw_core_skeleton(self, color):
        for start_index, end_index in self.display_skeleton_edges:
            if start_index not in self.last_display_keypoints or end_index not in self.last_display_keypoints:
                continue
            start_point = self.last_display_keypoints[start_index][:2]
            end_point = self.last_display_keypoints[end_index][:2]
            self.draw_segment_markers(start_point, end_point, color)
        for index in self.display_keypoint_indices:
            if index not in self.last_display_keypoints:
                continue
            x, y, _ = self.last_display_keypoints[index]
            self.draw_point_marker(x, y, color)

    def clear_osd_layer(self):
        if self.disp is None:
            return
        self.disp.set_graph_rect(0, 2, 1, 3, 1, 1, self.color_gray)

    def get_osd_state_style(self):
        # OSD 现在直接显示状态机状态，这样屏幕上看到的文字就和内部逻辑一致。
        if self.fall_fsm_state == FallFsmState.NO_PERSON:
            return FallFsmState.NO_PERSON.value, self.color_gray
        if self.fall_fsm_state == FallFsmState.MONITORING:
            return FallFsmState.MONITORING.value, self.color_green
        if self.fall_fsm_state == FallFsmState.PRE_FALL:
            return FallFsmState.PRE_FALL.value, self.color_yellow
        if self.fall_fsm_state == FallFsmState.FALLING:
            return FallFsmState.FALLING.value, self.color_yellow
        if self.fall_fsm_state == FallFsmState.ON_GROUND:
            return FallFsmState.ON_GROUND.value, self.color_yellow
        if self.fall_fsm_state == FallFsmState.RECOVERY:
            return FallFsmState.RECOVERY.value, self.color_green
        return FallFsmState.FALL_CONFIRMED.value, self.color_red

    def draw_osd(self, primary_person):
        if self.disp is None:
            return
        if primary_person is None:
            self.last_display_keypoints = {}
            self.clear_osd_layer()
            status_text = self.encode_text(f"{FallFsmState.NO_PERSON.value} FPS:{self.performance_stats['fps']:.1f}")
            self.disp.set_graph_word(20, 30, status_text, 3, 0, self.color_gray)
            return
        display_bbox = scale_bbox(primary_person["bbox"], FOCUS_INPUT_SIZE, FOCUS_INPUT_SIZE, self.disp_w, self.disp_h)
        state, color = self.get_osd_state_style()
        header_text = self.encode_text(
            f"{state} P:{primary_person['score']:.2f} F:{self.last_pose_keypoint_score:.2f} FPS:{self.performance_stats['fps']:.1f}"
        )
        person_text = self.encode_text(f"person {primary_person['score']:.2f}")
        self.disp.set_graph_rect(display_bbox[0], display_bbox[1], display_bbox[2], display_bbox[3], 3, 1, color)
        self.disp.set_graph_word(20, 30, header_text, 3, 0, color)
        self.draw_core_skeleton(color)
        self.disp.set_graph_word(display_bbox[0], max(2, display_bbox[1] - 2), person_text, 3, 0, color)

    def update_performance_stats(self):
        self.fps_frame_counter += 1
        now = time.time()
        elapsed = now - self.fps_window_start
        if elapsed >= 1.0:
            self.performance_stats["fps"] = self.fps_frame_counter / elapsed
            self.fps_window_start = now
            self.fps_frame_counter = 0

    def run_pose_on_primary(self, primary_person, nv12_bytes):
        # 整个姿态分支的顺序是：
        # 1. 用 Focus 找到主目标；
        # 2. 对目标做正方形扩框裁剪；
        # 3. 跑 MoveNet 拿关键点；
        # 4. 提取姿态 / 运动 / bbox 时序特征；
        # 5. 更新跌倒状态机；
        # 6. 最后再把当前关键点存入历史，供下一帧计算速度。
        if primary_person is None:
            self.set_fall_state(FallFsmState.NO_PERSON, "no_primary_person")
            self.last_pose_result = False
            self.last_pose_keypoint_score = 0.0
            self.last_display_keypoints = {}
            self.last_fall_debug = {}
            return
        if self.fall_fsm_state == FallFsmState.NO_PERSON:
            self.set_fall_state(FallFsmState.MONITORING, "person_visible_before_pose")
        if not self.should_run_pose():
            return
        if not self.load_pose_model():
            return
        frame_bgr = nv12_to_bgr(nv12_bytes, FOCUS_INPUT_SIZE, FOCUS_INPUT_SIZE)
        crop, crop_bbox = self.crop_primary_person(frame_bgr, primary_person["bbox"])
        if crop is None:
            self.last_display_keypoints = {}
            return
        keypoints = self.detect_keypoints(crop)
        if keypoints is None:
            self.last_display_keypoints = {}
            return
        self.last_display_keypoints = self.map_keypoints_to_display(keypoints, crop_bbox)
        keypoint_confidences = [float(item[2]) for item in keypoints]
        self.last_pose_confidence = float(np.mean(keypoint_confidences))
        fall_analysis = self.analyze_fall_pattern(keypoints)
        if fall_analysis is None:
            return
        self.last_pose_result = fall_analysis["prefall_ready"]
        self.last_pose_keypoint_score = fall_analysis["combined_score"]
        self.update_fall_state_machine(primary_person, fall_analysis)
        self.keypoint_history.append(np.array(keypoints, dtype=np.float32, copy=True))

    def start(self):
        self.init_focus_model()
        self.init_camera_display()
        self.connect_mqtt()
        self.publish_state("running")
        self.running = True

    def request_stop(self):
        self.running = False

    def stop(self):
        self.running = False
        self.publish_state("stopped")
        try:
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()
        except Exception:
            pass
        if self.cam is not None:
            try:
                self.cam.close_cam()
            except Exception:
                pass
        if self.disp is not None:
            try:
                self.disp.close()
            except Exception:
                pass

    def loop(self):
        while self.running:
            try:
                nv12_bytes = self.cam.get_img(2, FOCUS_INPUT_SIZE, FOCUS_INPUT_SIZE)
                if nv12_bytes is None:
                    if not self.running:
                        break
                    continue
                nv12_array = np.frombuffer(nv12_bytes, dtype=np.uint8)
                outputs = self.focus_models[0].forward(nv12_array)
                output_buffers = [item.buffer for item in outputs]
                detections = self.postprocess_focus_outputs(output_buffers)
                primary_person = self.choose_primary_person(detections)
                self.update_person_tracking(primary_person)
                self.update_presence(primary_person)
                self.run_pose_on_primary(primary_person, nv12_bytes)
                self.draw_osd(primary_person)
                self.update_performance_stats()
            except Exception as e:
                print(f"检测循环错误: {e}")
                time.sleep(0.1)

    def run(self):
        self.start()
        try:
            self.loop()
        finally:
            self.stop()


ACTIVE_SERVICE = None


def signal_handler(signum, frame):
    global ACTIVE_SERVICE
    if ACTIVE_SERVICE is not None:
        ACTIVE_SERVICE.request_stop()


def main():
    global ACTIVE_SERVICE
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    ACTIVE_SERVICE = FocusMoveNetFallDetectionService()
    ACTIVE_SERVICE.run()


if __name__ == "__main__":
    main()
