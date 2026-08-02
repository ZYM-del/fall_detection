# KWS (Keyword Spotting) 学习教程

## 目录
1. [KWS 概述](#1-kws-概述)
2. [技术架构](#2-技术架构)
3. [模型详解](#3-模型详解)
4. [代码结构](#4-代码结构)
5. [工作流程](#5-工作流程)
6. [配置参数](#6-配置参数)
7. [使用方法](#7-使用方法)
8. [调试技巧](#8-调试技巧)
9. [扩展定制](#9-扩展定制)
10. [常见问题](#10-常见问题)

---

## 1. KWS 概述

### 1.1 什么是 KWS？

**KWS (Keyword Spotting)**，即关键词识别，是一种**持续监听**的语音唤醒技术。

与 STT (语音识别) 不同：
- **STT**: 一直监听，用户说话后识别全部内容
- **KWS**: 一直监听，只识别特定的唤醒词

### 1.2 在 OdAgent 中的作用

KWS 是整个系统的**入口点**，负责：

```
┌─────────────────────────────────────────────────────────────┐
│                    用户唤醒流程                              │
└─────────────────────────────────────────────────────────────┘

用户说话 → KWS 监听 → 唤醒词命中 → 发布事件 → Brain 编排
                                    │
                                    ▼
                            ┌─────────────────┐
                            │   你好小安      │ → 播放问候音 + STT
                            └─────────────────┘
                                    │
                                    ▼
                            ┌─────────────────┐
                            │     救命啊      │ → 紧急报警 + STT
                            └─────────────────┘
```

### 1.3 核心特性

| 特性 | 说明 |
|------|------|
| **持续监听** | 始终在后台监听，随时准备响应唤醒 |
| **低功耗** | 专用模型优化，适合长时间运行 |
| **实时响应** | 识别延迟 < 500ms |
| **多唤醒词** | 支持同时识别多个唤醒词 |
| **离线运行** | 无需网络，本地运行 |

---

## 2. 技术架构

### 2.1 整体架构

```
┌─────────────────────────────────────────────────────────────┐
│                    KWS Service 架构                          │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│  音频输入层                                                  │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  麦克风 (48kHz) → 音频流 → 队列 → 处理线程            │  │
│  └───────────────────────────────────────────────────────┘  │
│                            │                                 │
│                            ▼                                 │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  预处理层                                              │  │
│  │  ├─ 音频重采样 (48kHz → 16kHz)                        │  │
│  │  ├─ 麦克风增益调整 (3.0倍)                            │  │
│  │  └─ 音频标准化                                          │  │
│  └───────────────────────────────────────────────────────┘  │
│                            │                                 │
│                            ▼                                 │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  模型推理层                                            │  │
│  │  sherpa_onnx.KeywordSpotter                          │  │
│  │  ├─ Encoder (编码器)                                  │  │
│  │  ├─ Decoder (解码器)                                  │  │
│  │  └─ Joiner (联合器)                                   │  │
│  └───────────────────────────────────────────────────────┘  │
│                            │                                 │
│                            ▼                                 │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  结果处理层                                            │  │
│  │  ├─ 唤醒词匹配                                         │  │
│  │  ├─ MQTT 事件发布                                      │  │
│  │  └─ 状态管理                                           │  │
│  └───────────────────────────────────────────────────────┘  │
│                            │                                 │
│                            ▼                                 │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  MQTT 通信层                                           │  │
│  │  ├─ 订阅命令主题 (agent/cmd/kws/+)                    │  │
│  │  └─ 发布事件主题 (agent/evt/kws/+)                    │  │
│  └───────────────────────────────────────────────────────┘  │
```

### 2.2 模块依赖关系

```python
# 核心依赖库
import sherpa_onnx      # ONNX 语音识别框架
import sounddevice      # 音频输入输出
import paho.mqtt        # MQTT 通信
import numpy            # 数值计算
import queue            # 线程间通信
import threading        # 多线程处理
```

### 2.3 数据流图

```
麦克风 (48kHz)
    │
    ▼
┌─────────────────┐
│  音频回调       │  ← 持续监听
│  audio_callback │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  队列缓冲       │  ← 防止数据丢失
│  audio_queue    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  处理线程       │  ← 后台处理
│  _process_audio │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  音频重采样     │  48kHz → 16kHz
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  模型推理       │  ONNX Runtime
│  KeywordSpotter │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  结果判断       │  是否命中唤醒词？
└────────┬────────┘
         │
    ┌────┴────┐
    │ 命中     │ 未命中
    ▼         ▼
发布事件   继续监听
```

---

## 3. 模型详解

### 3.1 模型文件结构

```
models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/
├── encoder-epoch-12-avg-2-chunk-16-left-64.onnx       # 编码器模型
├── decoder-epoch-12-avg-2-chunk-16-left-64.onnx       # 解码器模型
├── joiner-epoch-12-avg-2-chunk-16-left-64.onnx        # 联合器模型
├── tokens.txt                                          # 字符表
└── keywords.txt                                        # 唤醒词配置
```

### 3.2 模型文件说明

#### 3.2.1 Encoder (编码器)

```python
ENCODER = str(MODEL_DIR / "encoder-epoch-12-avg-2-chunk-16-left-64.onnx")
```

**作用**: 将音频特征编码为中间表示

**参数含义**:
- `epoch-12`: 训练 12 个 epoch
- `avg-2`: 使用最后 2 个 checkpoint 平均
- `chunk-16`: 处理 chunk 大小为 16
- `left-64`: 左侧上下文 64 帧

#### 3.2.2 Decoder (解码器)

```python
DECODER = str(MODEL_DIR / "decoder-epoch-12-avg-2-chunk-16-left-64.onnx")
```

**作用**: 从编码器输出中解码出文本

#### 3.2.3 Joiner (联合器)

```python
JOINER = str(MODEL_DIR / "joiner-epoch-12-avg-2-chunk-16-left-64.onnx")
```

**作用**: 将 encoder 和 decoder 的输出联合，生成最终结果

### 3.3 字符表 (tokens.txt)

```
<blk> 0
<sos/eos> 1
<unk> 2
A 3
B 4
...
n ǐ h ǎo x iǎo ān @你好小安
j iù m ìng a @救命啊
```

**格式**: `字符 索引`

**特殊标记**:
- `<blk>`: 空白符
- `<sos/eos>`: 句子开始/结束
- `<unk>`: 未知字符

### 3.4 唤醒词配置 (keywords.txt)

```
n ǐ h ǎo x iǎo ān @你好小安
j iù m ìng a @救命啊
```

**格式**: `拼音空格分隔 @中文唤醒词`

**说明**:
- 前面是拼音，用空格分隔
- `@` 后面是中文唤醒词
- 可以添加多个唤醒词

---

## 4. 代码结构

### 4.1 类结构

```python
class KWSService:
    def __init__(self):                    # 初始化
        self._init_kws()                   # 初始化 KWS 模型
        self._init_mqtt()                  # 初始化 MQTT
        self._resolve_mic_device()         # 解析麦克风设备
    
    def _init_kws(self):                   # 初始化模型
        self.spotter = KeywordSpotter(...)
    
    def _init_mqtt(self):                  # 初始化 MQTT
        self.client = mqtt.Client(...)
    
    def on_connect(self, ...):             # MQTT 连接回调
    def on_message(self, ...):             # MQTT 消息回调
    
    def _run_input_stream(self, ...):      # 音频输入流
    def _process_audio_loop(self):         # 音频处理循环
    def audio_callback(self, ...):         # 音频回调
    
    def _handle_detected_keyword(self, ...): # 处理唤醒词
    def _publish_wake_event(self, ...):    # 发布唤醒事件
    
    def run(self):                         # 主运行循环
```

### 4.2 核心方法详解

#### 4.2.1 初始化流程

```python
def __init__(self):
    # 1. 初始化 KWS 模型
    self._init_kws()
    
    # 2. 启动音频处理线程
    self.processing_thread = threading.Thread(
        target=self._process_audio_loop, 
        daemon=True
    )
    self.processing_thread.start()
    
    # 3. 解析麦克风设备
    self.mic_device = self._resolve_mic_device()
    
    # 4. 初始化 MQTT
    self._init_mqtt()
```

#### 4.2.2 音频处理循环

```python
def _process_audio_loop(self):
    while not self.shutdown_event.is_set():
        # 从队列获取音频数据
        samples = self.audio_queue.get(timeout=0.1)
        
        if not self.is_listening:
            continue
        
        # 预处理: 重采样 + 增益
        samples_16k = self._prepare_samples(samples)
        
        # 模型推理
        result = self._decode_samples(samples_16k)
        
        # 处理结果
        if result:
            self._handle_detected_keyword(result)
```

#### 4.2.3 音频回调

```python
def audio_callback(self, indata, frames, time, status):
    if not self.is_listening:
        return
    
    # 提取单通道音频数据
    samples = np.ascontiguousarray(indata[:, 0], dtype=np.float32).copy()
    
    # 放入队列
    self._enqueue_audio_frame(samples)
```

### 4.3 线程模型

```
主线程
  ├─ 运行主循环 (run)
  │
  └─ 音频处理线程 (daemon=True)
      ├─ 从队列获取音频
      ├─ 预处理
      ├─ 模型推理
      └─ 处理结果

音频输入线程 (sounddevice)
  ├─ 持续监听麦克风
  ├─ 回调 audio_callback
  └─ 放入队列
```

---

## 5. 工作流程

### 5.1 完整流程图

```
┌─────────────────────────────────────────────────────────────┐
│                    KWS 工作流程                              │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│  1. 启动阶段                                                 │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  1.1 加载模型 (Encoder/Decoder/Joiner)               │  │
│  │  1.2 创建 KeywordSpotter                             │  │
│  │  1.3 初始化音频队列                                    │  │
│  │  1.4 启动处理线程                                      │  │
│  │  1.5 连接 MQTT Broker                                 │  │
│  │  1.6 订阅命令主题                                      │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│  2. 监听阶段 (等待唤醒)                                       │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  2.1 麦克风持续采集音频                               │  │
│  │  2.2 音频回调放入队列                                  │  │
│  │  2.3 处理线程从队列获取音频                            │  │
│  │  2.4 音频重采样 (48kHz → 16kHz)                      │  │
│  │  2.5 模型推理 (KeywordSpotter)                       │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                    ┌───────┴───────┐
                    │ 唤醒词命中    │ 未命中
                    ▼               ▼
┌─────────────────────────────────────────────────────────────┐
│  3. 唤醒阶段 (命中唤醒词)                                     │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  3.1 停止当前监听会话                                  │  │
│  │  3.2 重置模型流                                        │  │
│  │  3.3 发布唤醒事件 (MQTT)                              │  │
│  │  3.4 等待 Brain 的下一步指令                           │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────┐
│  4. 交互阶段 (Brain 编排)                                     │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  4.1 Brain 订阅唤醒事件                               │  │
│  │  4.2 Brain 发送 STT 命令                             │  │
│  │  4.3 KWS 接收命令并执行                                │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### 5.2 详细步骤

#### 步骤 1: 模型初始化

```python
def _init_kws(self):
    self.spotter = sherpa_onnx.KeywordSpotter(
        tokens=TOKENS,                    # 字符表
        encoder=ENCODER,                  # 编码器模型
        decoder=DECODER,                  # 解码器模型
        joiner=JOINER,                    # 联合器模型
        num_threads=1,                    # 使用 1 个线程
        max_active_paths=4,               # 最多 4 个活跃路径
        keywords_file=KEYWORDS_FILE,      # 唤醒词文件
        keywords_score=1.0,               # 唤醒词分数
        keywords_threshold=0.01,          # 唤醒词阈值
        num_trailing_blanks=1,            # 尾部空白帧数
        provider="cpu",                   # 使用 CPU
    )
    self.stream = self.spotter.create_stream()
```

#### 步骤 2: 音频采集

```python
def _run_input_stream(self, block_size):
    with sd.InputStream(
        device=self.mic_device,
        channels=1,                       # 单声道
        dtype="float32",                  # 32位浮点
        samplerate=SAMPLE_RATE_MIC,       # 48kHz
        blocksize=block_size,             # 块大小
        callback=self.audio_callback      # 回调函数
    ):
        while not self.stop_listening_event.is_set():
            sd.sleep(50)
```

#### 步骤 3: 音频处理

```python
def _process_audio_loop(self):
    while not self.shutdown_event.is_set():
        # 从队列获取音频
        samples = self.audio_queue.get(timeout=0.1)
        
        if not self.is_listening:
            continue
        
        # 预处理
        samples_16k = self._prepare_samples(samples)
        
        # 模型推理
        result = self._decode_samples(samples_16k)
        
        # 处理结果
        if result:
            self._handle_detected_keyword(result)
```

#### 步骤 4: 唤醒事件发布

```python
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
```

---

## 6. 配置参数

### 6.1 音频参数

```python
# 模型需要的采样率
SAMPLE_RATE_MODEL = 16000  # 16kHz

# 麦克风实际支持的采样率
SAMPLE_RATE_MIC = 48000    # 48kHz

# 麦克风设备 ID
MIC_DEVICE_ID = 0

# 麦克风增益 (提高灵敏度)
MIC_GAIN = 3.0

# 块大小 (10% 秒)
BLOCKSIZE_RATIO = 0.1
block_size = int(SAMPLE_RATE_MIC * BLOCKSIZE_RATIO)  # 4800
```

### 6.2 模型参数

```python
# 最多活跃路径
max_active_paths = 4

# 唤醒词阈值
KEYWORDS_THRESHOLD = 0.01

# 尾部空白帧数
num_trailing_blanks = 1

# 使用线程数
num_threads = 1
```

### 6.3 队列参数

```python
# 队列最大大小
AUDIO_QUEUE_MAXSIZE = 8
```

### 6.4 MQTT 参数

```python
# Broker 地址
MQTT_BROKER = "127.0.0.1"

# Broker 端口
MQTT_PORT = 1883

# 设备 ID
DEVICE_ID = os.getenv("AGENT_DEVICE_ID", "pi4-001")
```

---

## 7. 使用方法

### 7.1 启动服务

#### 方法 1: 使用启动脚本

```bash
cd /Odcp/OdAgent
./run_OdAgent.sh
```

#### 方法 2: 手动启动

```bash
cd /Odcp/OdAgent
python3 kws_service.py
```

#### 方法 3: 后台运行

```bash
cd /Odcp/OdAgent
nohup python3 kws_service.py > kws_service.log 2>&1 &
```

### 7.2 测试唤醒

#### 方法 1: 语音唤醒

```
说: "你好小安"
或
说: "救命啊"
```

#### 方法 2: MQTT 命令

```bash
# 启动监听
mosquitto_pub -h 127.0.0.1 -p 1883 \
  -t "agent/cmd/kws/pi4-001" \
  -m '{"action":"start","session_id":"test","trace_id":"test"}'

# 停止监听
mosquitto_pub -h 127.0.0.1 -p 1883 \
  -t "agent/cmd/kws/pi4-001" \
  -m '{"action":"stop"}'
```

#### 方法 3: 订阅事件

```bash
# 订阅 KWS 事件
mosquitto_sub -h 127.0.0.1 -p 1883 \
  -t "agent/evt/kws/#" -v

# 订阅所有事件
mosquitto_sub -h 127.0.0.1 -p 1883 \
  -t "agent/evt/+/+" -v
```

### 7.3 查看日志

```bash
# 查看 KWS 日志
tail -f /Odcp/OdAgent/kws_service.log

# 查看 MQTT 日志
mosquitto_sub -h 127.0.0.1 -p 1883 -t "$SYS/#" -v
```

---

## 8. 调试技巧

### 8.1 启用调试模式

```python
# 在 kws_service.py 中添加
DEBUG_AUDIO = True  # 启用音频调试
```

### 8.2 检查麦克风

```python
# 检查麦克风设备
python3 -c "import sounddevice as sd; print(sd.query_devices())"

# 测试麦克风录音
arecord -D plughw:0,0 -d 5 test.wav
```

### 8.3 检查模型

```python
# 检查模型文件
ls -lh /Odcp/OdAgent/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/

# 检查模型加载
python3 -c "
import sherpa_onnx
spotter = sherpa_onnx.KeywordSpotter(
    tokens='/Odcp/OdAgent/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/tokens.txt',
    encoder='/Odcp/OdAgent/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/encoder-epoch-12-avg-2-chunk-16-left-64.onnx',
    decoder='/Odcp/OdAgent/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/decoder-epoch-12-avg-2-chunk-16-left-64.onnx',
    joiner='/Odcp/OdAgent/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/joiner-epoch-12-avg-2-chunk-16-left-64.onnx',
    keywords_file='/Odcp/OdAgent/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/keywords.txt',
)
print('模型加载成功')
"
```

### 8.4 常见问题排查

#### 问题 1: 麦克风无法访问

```bash
# 检查麦克风设备
arecord -l

# 检查权限
ls -l /dev/snd/

# 测试录音
arecord -D plughw:0,0 -d 3 test.wav
```

#### 问题 2: 模型加载失败

```bash
# 检查模型文件
ls -lh /Odcp/OdAgent/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/*.onnx

# 检查文件完整性
file /Odcp/OdAgent/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/encoder-epoch-12-avg-2-chunk-16-left-64.onnx
```

#### 问题 3: MQTT 连接失败

```bash
# 检查 MQTT 服务
sudo systemctl status mosquitto

# 测试 MQTT 连接
mosquitto_sub -h 127.0.0.1 -p 1883 -t "test" -v &
mosquitto_pub -h 127.0.0.1 -p 1883 -t "test" -m "hello"
```

---

## 9. 扩展定制

### 9.1 添加新的唤醒词

#### 步骤 1: 编辑 keywords.txt

```bash
cd /Odcp/OdAgent/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/

# 添加新的唤醒词
echo "n ǐ h ǎo sh í ān @你好小安" >> keywords.txt
echo "x iǎo ān @小安" >> keywords.txt
```

#### 步骤 2: 重启服务

```bash
# 重启 KWS 服务
sudo systemctl restart mosquitto
python3 kws_service.py
```

#### 步骤 3: 测试

```bash
# 订阅事件
mosquitto_sub -h 127.0.0.1 -p 1883 -t "agent/evt/kws/#" -v

# 说新的唤醒词
# "你好小安" 或 "小安"
```

### 9.2 调整灵敏度

```python
# 降低阈值 (更敏感)
KEYWORDS_THRESHOLD = 0.005  # 从 0.01 降低到 0.005

# 提高阈值 (更保守)
KEYWORDS_THRESHOLD = 0.02   # 从 0.01 提高到 0.02
```

### 9.3 调整麦克风增益

```python
# 提高增益 (更灵敏)
MIC_GAIN = 5.0  # 从 3.0 提高到 5.0

# 降低增益 (更保守)
MIC_GAIN = 1.5  # 从 3.0 降低到 1.5
```

### 9.4 自定义音频处理

```python
def _prepare_samples(self, samples):
    prepared = samples
    
    # 自定义预处理
    # 1. 麦克风增益
    if MIC_GAIN != 1.0:
        prepared = prepared * MIC_GAIN
        max_val = np.max(np.abs(prepared))
        if max_val > 1.0:
            prepared = prepared / max_val
    
    # 2. 音频重采样
    prepared = self.resample_audio(prepared, SAMPLE_RATE_MIC, SAMPLE_RATE_MODEL)
    
    # 3. 自定义处理 (例如: 音量归一化)
    # prepared = self.normalize_volume(prepared)
    
    return prepared
```

### 9.5 添加唤醒词后处理

```python
def _handle_detected_keyword(self, result):
    print(f"\n识别到关键词: [{result}]")
    
    # 自定义后处理
    if result == "你好小安":
        print(">>> 检测到'你好小安'，准备播放问候音...")
        # 可以在这里添加自定义逻辑
    
    elif result == "救命啊":
        print(">>> 检测到'救命啊'，准备紧急报警...")
        # 可以在这里添加自定义逻辑
    
    # 停止监听
    self._stop_listening_session()
    self._publish_state("paused")
    
    # 发布事件
    self._publish_wake_event(result)
```

---

## 10. 常见问题

### 10.1 Q: KWS 一直不响应？

**A**: 检查以下几点:

1. 麦克风是否正常
   ```bash
   arecord -D plughw:0,0 -d 3 test.wav
   ```

2. MQTT 是否运行
   ```bash
   sudo systemctl status mosquitto
   ```

3. 模型文件是否存在
   ```bash
   ls -lh /Odcp/OdAgent/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/
   ```

4. 查看日志
   ```bash
   tail -f /Odcp/OdAgent/kws_service.log
   ```

### 10.2 Q: 误唤醒太多？

**A**: 调整阈值

```python
# 提高阈值
KEYWORDS_THRESHOLD = 0.02  # 从 0.01 提高到 0.02
```

### 10.3 Q: 唤醒太慢？

**A**: 优化参数

```python
# 减少尾部空白帧数
num_trailing_blanks = 0  # 从 1 减少到 0

# 减少活跃路径
max_active_paths = 2  # 从 4 减少到 2
```

### 10.4 Q: 如何测试唤醒词识别？

**A**: 使用 MQTT 命令

```bash
# 启动监听
mosquitto_pub -h 127.0.0.1 -p 1883 \
  -t "agent/cmd/kws/pi4-001" \
  -m '{"action":"start"}'

# 订阅事件
mosquitto_sub -h 127.0.0.1 -p 1883 \
  -t "agent/evt/kws/#" -v

# 说唤醒词
# "你好小安" 或 "救命啊"
```

### 10.5 Q: 如何查看当前状态？

**A**: 订阅状态主题

```bash
mosquitto_sub -h 127.0.0.1 -p 1883 \
  -t "agent/state/kws/#" -v
```

状态说明:
- `ready`: 就绪
- `listening`: 监听中
- `paused`: 已暂停

---

## 附录

### A. 完整配置示例

```python
# KWS 配置示例
MODEL_DIR = "models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01"
ENCODER = f"{MODEL_DIR}/encoder-epoch-12-avg-2-chunk-16-left-64.onnx"
DECODER = f"{MODEL_DIR}/decoder-epoch-12-avg-2-chunk-16-left-64.onnx"
JOINER = f"{MODEL_DIR}/joiner-epoch-12-avg-2-chunk-16-left-64.onnx"
TOKENS = f"{MODEL_DIR}/tokens.txt"
KEYWORDS_FILE = f"{MODEL_DIR}/keywords.txt"

# 音频参数
SAMPLE_RATE_MODEL = 16000
SAMPLE_RATE_MIC = 48000
MIC_DEVICE_ID = 0
MIC_GAIN = 3.0
BLOCKSIZE_RATIO = 0.1

# 模型参数
max_active_paths = 4
KEYWORDS_THRESHOLD = 0.01
num_trailing_blanks = 1
num_threads = 1

# 队列参数
AUDIO_QUEUE_MAXSIZE = 8

# MQTT 参数
MQTT_BROKER = "127.0.0.1"
MQTT_PORT = 1883
DEVICE_ID = "pi4-001"
```

### B. 性能指标

| 指标 | 数值 | 说明 |
|------|------|------|
| 识别延迟 | < 500ms | 从说话到识别完成 |
| CPU 占用 | ~10% | Raspberry Pi 4 |
| 内存占用 | ~100MB | 模型加载后 |
| 功耗 | ~1W | 持续运行 |

### C. 参考资料

- [sherpa-onnx 官方文档](https://k2-fsa.github.io/sherpa/onnx/)
- [ONNX Runtime](https://onnxruntime.ai/)
- [Paho MQTT](https://pypi.org/project/paho-mqtt/)

---

**教程版本**: v1.0  
**最后更新**: 2026-04-06  
**适用版本**: OdAgent v1.0

