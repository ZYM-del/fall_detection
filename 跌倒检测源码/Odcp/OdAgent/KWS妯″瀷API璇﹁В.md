# KWS 模型 API 详解

## 目录
1. [_init_kws 函数详解](#1-_init_kws-函数详解)
2. [KeywordSpotter 构造函数参数详解](#2-keywordspotter-构造函数参数详解)
3. [create_stream 方法详解](#3-create_stream-方法详解)
4. [模型推理流程详解](#4-模型推理流程详解)
5. [核心 API 总结](#5-核心-api-总结)

---

## 1. _init_kws 函数详解

### 1.1 函数位置

文件: [kws_service.py](file:///Odcp/OdAgent/kws_service.py#L148)  
行号: 148  
函数名: `_init_kws`

### 1.2 完整代码

```python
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
```

### 1.3 执行流程图

```
┌─────────────────────────────────────────────────────────────┐
│                    _init_kws 函数流程                        │
└─────────────────────────────────────────────────────────────┘

开始
  │
  ▼
┌─────────────────────────────────────────────────────────────┐
│  1. 打印日志                                                 │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  print("加载唤醒词模型...")                             │  │
│  └───────────────────────────────────────────────────────┘  │
  │
  ▼
┌─────────────────────────────────────────────────────────────┐
│  2. 创建 KeywordSpotter 实例                                │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  self.spotter = sherpa_onnx.KeywordSpotter(...)       │  │
│  │  - 加载模型文件                                         │  │
│  │  - 初始化配置参数                                       │  │
│  └───────────────────────────────────────────────────────┘  │
  │
  ▼
┌─────────────────────────────────────────────────────────────┐
│  3. 创建推理流                                               │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  self.stream = self.spotter.create_stream()           │  │
│  └───────────────────────────────────────────────────────┘  │
  │
  ▼
┌─────────────────────────────────────────────────────────────┐
│  4. 打印成功日志                                             │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  print("模型加载成功！")                                │  │
│  └───────────────────────────────────────────────────────┘  │
  │
  ▼
完成
```

### 1.4 异常处理

```python
except Exception as e:
    print(f"KWS 模型加载失败: {e}")
    sys.exit(1)
```

**异常类型**:
- `FileNotFoundError`: 模型文件不存在
- `ValueError`: 配置参数错误
- `RuntimeError`: 模型加载运行时错误

**处理策略**:
- 打印错误信息
- 退出程序 (`sys.exit(1)`)

---

## 2. KeywordSpotter 构造函数参数详解

### 2.1 参数总览

```python
self.spotter = sherpa_onnx.KeywordSpotter(
    tokens=TOKENS,                    # 词表文件
    encoder=ENCODER,                  # Encoder 模型
    decoder=DECODER,                  # Decoder 模型
    joiner=JOINER,                    # Joiner 模型
    num_threads=1,                    # 线程数
    max_active_paths=4,               # 最大活跃路径
    keywords_file=KEYWORDS_FILE,      # 唤醒词文件
    keywords_score=1.0,               # 唤醒词分数
    keywords_threshold=KEYWORDS_THRESHOLD,  # 唤醒阈值
    num_trailing_blanks=1,            # 尾部空白帧数
    provider="cpu",                   # 推理后端
)
```

### 2.2 模型文件参数

#### tokens (词表文件)

**参数**: `tokens=TOKENS`  
**值**: `"models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/tokens.txt"`

**文件内容**:
```
<blk> 0
<sos/eos> 1
<unk> 2
A 3
B 4
S 5
I 6
f 7
ù 8
ǔ 9
zh 10
y 11
ī 12
sh 13
ēng 14
uè 15
...
```

**作用**:
- 定义模型的词表
- 每行格式: `字符 索引`
- 包含拼音、声母、韵母等建模单元

**文件路径**:
```python
TOKENS = str(MODEL_DIR / "tokens.txt")
```

#### encoder (Encoder 模型)

**参数**: `encoder=ENCODER`  
**值**: `"models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/encoder-epoch-12-avg-2-chunk-16-left-64.onnx"`

**作用**:
- 编码器模型
- 将输入音频编码为特征向量
- 使用 Zipformer 架构

**文件命名规则**:
```
encoder-epoch-{epoch}-avg-{avg}-chunk-{chunk}-left-{left}.onnx
```

**参数说明**:
- `epoch-12`: 训练 12 个 epoch
- `avg-2`: 使用最后 2 个 epoch 的平均权重
- `chunk-16`: 处理块大小为 16
- `left-64`: 左侧上下文帧数为 64

**文件路径**:
```python
ENCODER = str(MODEL_DIR / "encoder-epoch-12-avg-2-chunk-16-left-64.onnx")
```

#### decoder (Decoder 模型)

**参数**: `decoder=DECODER`  
**值**: `"models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/decoder-epoch-12-avg-2-chunk-16-left-64.onnx"`

**作用**:
- 解码器模型
- 根据编码器特征生成预测
- 使用 CTC 解码

**文件路径**:
```python
DECODER = str(MODEL_DIR / "decoder-epoch-12-avg-2-chunk-16-left-64.onnx")
```

#### joiner (Joiner 模型)

**参数**: `joiner=JOINER`  
**值**: `"models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/joiner-epoch-12-avg-2-chunk-16-left-64.onnx"`

**作用**:
- Joiner 模型
- 将 encoder 和 decoder 的输出结合
- 生成最终的预测概率

**文件路径**:
```python
JOINER = str(MODEL_DIR / "joiner-epoch-12-avg-2-chunk-16-left-64.onnx")
```

### 2.3 唤醒词文件参数

#### keywords_file (唤醒词文件)

**参数**: `keywords_file=KEYWORDS_FILE`  
**值**: `"models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/keywords.txt"`

**文件内容**:
```
n ǐ h ǎo x iǎo ān @你好小安
j iù m ìng a @救命啊
```

**格式说明**:
- 每行一个唤醒词
- 格式: `拼音序列 @中文唤醒词`
- 拼音之间用空格分隔
- `@` 分隔拼音和中文

**唤醒词列表**:
1. `n ǐ h ǎo x iǎo ān` → `你好小安`
2. `j iù m ìng a` → `救命啊`

**文件路径**:
```python
KEYWORDS_FILE = str(MODEL_DIR / "keywords.txt")
```

### 2.4 推理配置参数

#### num_threads (线程数)

**参数**: `num_threads=1`  
**类型**: `int`  
**默认值**: 1

**作用**:
- 指定推理时使用的线程数
- 影响推理速度和 CPU 占用

**取值建议**:
- `1`: 低 CPU 占用，适合嵌入式设备
- `2-4`: 平衡性能和资源
- `>=8`: 高性能服务器

**当前配置**:
```python
num_threads=1  # 低资源占用
```

#### max_active_paths (最大活跃路径)

**参数**: `max_active_paths=4`  
**类型**: `int`  
**默认值**: 4

**作用**:
- CTC 解码时的最大活跃路径数
- 影响解码精度和速度

**取值说明**:
- `1`: 最快，但精度可能降低
- `4`: 平衡精度和速度 (当前配置)
- `8-16`: 更高精度，但速度较慢

**当前配置**:
```python
max_active_paths=4  # 平衡精度和速度
```

#### keywords_score (唤醒词分数)

**参数**: `keywords_score=1.0`  
**类型**: `float`  
**默认值**: 1.0

**作用**:
- 唤醒词的分数权重
- 提高或降低唤醒词的检测灵敏度

**取值说明**:
- `1.0`: 默认权重
- `>1.0`: 提高灵敏度 (更容易唤醒)
- `<1.0`: 降低灵敏度 (更严格)

**当前配置**:
```python
keywords_score=1.0  # 默认权重
```

#### keywords_threshold (唤醒阈值)

**参数**: `keywords_threshold=KEYWORDS_THRESHOLD`  
**值**: `0.01` (从配置文件)

**类型**: `float`  
**默认值**: 0.01

**作用**:
- 唤醒词检测的阈值
- 超过此阈值才认为命中唤醒词

**取值说明**:
- `0.01`: 低阈值，更容易唤醒 (当前配置)
- `0.05-0.1`: 高阈值，更严格
- `>0.2`: 非常严格，可能漏检

**当前配置**:
```python
KEYWORDS_THRESHOLD = 0.01  # 低阈值，高灵敏度
```

#### num_trailing_blanks (尾部空白帧数)

**参数**: `num_trailing_blanks=1`  
**类型**: `int`  
**默认值**: 1

**作用**:
- 尾部空白帧数
- 影响唤醒词结束的判断

**取值说明**:
- `1`: 最少空白帧 (当前配置)
- `2-3`: 更多空白帧，更准确
- `>5`: 非常严格

**当前配置**:
```python
num_trailing_blanks=1  # 最少空白帧
```

#### provider (推理后端)

**参数**: `provider="cpu"`  
**类型**: `str`  
**可选值**: `"cpu"`, `"cuda"`, `"directml"`, `"rocm"`

**作用**:
- 指定推理后端
- 影响推理速度和硬件要求

**可选值说明**:
- `"cpu"`: CPU 推理 (当前配置)
- `"cuda"`: GPU 推理 (需要 NVIDIA GPU)
- `"directml"`: Windows GPU 推理
- `"rocm"`: AMD GPU 推理

**当前配置**:
```python
provider="cpu"  # CPU 推理
```

---

## 3. create_stream 方法详解

### 3.1 方法调用

```python
self.stream = self.spotter.create_stream()
```

### 3.2 返回值

**类型**: `Stream` 对象  
**作用**: 用于音频数据的流式推理

### 3.3 Stream 对象功能

```python
# Stream 对象提供以下方法:
self.stream.accept_waveform(rate, samples)  # 接收音频波形
self.stream.decode()                          # 解码
self.stream.get_result()                      # 获取结果
self.stream.reset()                           # 重置流
```

### 3.4 创建时机

**在 `_init_kws` 中创建**:
```python
def _init_kws(self):
    self.spotter = sherpa_onnx.KeywordSpotter(...)
    self.stream = self.spotter.create_stream()  # 创建流
```

**在整个生命周期中复用**:
- 初始化时创建一次
- 后续每次唤醒词检测后重置流 (`reset_stream`)
- 不需要每次都重新创建

---

## 4. 模型推理流程详解

### 4.1 完整推理流程

```
┌─────────────────────────────────────────────────────────────┐
│                    模型推理完整流程                          │
└─────────────────────────────────────────────────────────────┘

步骤 1: 音频采集
  │
  ▼
┌─────────────────────────────────────────────────────────────┐
│  audio_callback(indata, frames, time, status)              │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  indata[:, 0]  # 提取单通道                            │  │
│  │  dtype: float32                                        │  │
│  │  shape: (frames,)                                      │  │
│  └───────────────────────────────────────────────────────┘  │
  │
  ▼
步骤 2: 队列缓冲
  │
  ▼
┌─────────────────────────────────────────────────────────────┐
│  _enqueue_audio_frame(samples)                              │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  audio_queue.put_nowait(samples)                      │  │
│  └───────────────────────────────────────────────────────┘  │
  │
  ▼
步骤 3: 处理线程获取音频
  │
  ▼
┌─────────────────────────────────────────────────────────────┐
│  _process_audio_loop()                                      │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  samples = audio_queue.get(timeout=0.1)               │  │
│  └───────────────────────────────────────────────────────┘  │
  │
  ▼
步骤 4: 音频预处理
  │
  ▼
┌─────────────────────────────────────────────────────────────┐
│  _prepare_samples(samples)                                  │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  1. samples * MIC_GAIN (3.0)                          │  │
│  │  2. 归一化 (max_val > 1.0)                            │  │
│  │  3. resample_audio(48kHz → 16kHz)                     │  │
│  └───────────────────────────────────────────────────────┘  │
  │
  ▼
步骤 5: 模型推理
  │
  ▼
┌─────────────────────────────────────────────────────────────┐
│  _decode_samples(samples_16k)                               │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  with spotter_lock:                                    │  │
│  │    stream.accept_waveform(16000, samples_16k)         │  │
│  │    while spotter.is_ready(stream):                    │  │
│  │      spotter.decode_stream(stream)                    │  │
│  │    result = spotter.get_result(stream)                │  │
│  └───────────────────────────────────────────────────────┘  │
  │
  ▼
步骤 6: 结果判断
  │
  ▼
┌─────────────────────────────────────────────────────────────┐
│  if result:                                                 │
│  ┌───────────────────────────────────────────────────────┐  │
│  │  reset_stream(stream)                                  │  │
│  │  handle_detected_keyword(result)                       │  │
│  └───────────────────────────────────────────────────────┘  │
```

### 4.2 推理 API 调用详解

#### 1. accept_waveform (接收波形)

```python
self.stream.accept_waveform(SAMPLE_RATE_MODEL, samples_16k)
```

**参数**:
- `SAMPLE_RATE_MODEL`: 采样率 (16000)
- `samples_16k`: 音频数据 (numpy.ndarray)

**作用**:
- 将音频数据送入流中
- 为解码做准备

#### 2. is_ready (检查是否可解码)

```python
while self.spotter.is_ready(self.stream):
```

**返回值**:
- `True`: 可以解码
- `False`: 还需要更多音频数据

**作用**:
- 检查流中是否有足够的数据进行解码
- 循环调用直到没有更多数据

#### 3. decode_stream (解码流)

```python
self.spotter.decode_stream(self.stream)
```

**作用**:
- 对流中的音频数据进行解码
- 更新内部状态

#### 4. get_result (获取结果)

```python
result = self.spotter.get_result(self.stream)
```

**返回值**:
- `str`: 唤醒词名称 (如 "你好小安")
- `None`: 未检测到唤醒词

**作用**:
- 获取解码结果
- 判断是否命中唤醒词

#### 5. reset_stream (重置流)

```python
self.spotter.reset_stream(self.stream)
```

**作用**:
- 重置流状态
- 清空内部缓冲
- 为下一次检测做准备

### 4.3 推理时序图

```
时间轴:

t=0ms    t=100ms   t=200ms   t=300ms   t=400ms
  │         │         │         │         │
  ▼         ▼         ▼         ▼         ▼
[音频块1]→[音频块2]→[音频块3]→[音频块4]→[音频块5]
  │         │         │         │         │
  ▼         ▼         ▼         ▼         ▼
accept    accept    accept    accept    accept
  │         │         │         │         │
  ▼         ▼         ▼         ▼         ▼
is_ready  is_ready  is_ready  is_ready  is_ready
  │         │         │         │         │
  ▼         ▼         ▼         ▼         ▼
decode    decode    decode    decode    decode
  │         │         │         │         │
  ▼         ▼         ▼         ▼         ▼
result    result    result    result    result
  │         │         │         │         │
  ▼         ▼         ▼         ▼         ▼
reset     reset     reset     reset     reset
```

---

## 5. 核心 API 总结

### 5.1 API 列表

| API | 说明 | 参数 | 返回值 |
|-----|------|------|--------|
| `KeywordSpotter(...)` | 创建 KeywordSpotter 实例 | 配置参数 | KeywordSpotter 对象 |
| `create_stream()` | 创建推理流 | 无 | Stream 对象 |
| `accept_waveform(rate, samples)` | 接收音频波形 | 采样率, 音频数据 | 无 |
| `is_ready(stream)` | 检查是否可解码 | Stream 对象 | bool |
| `decode_stream(stream)` | 解码流 | Stream 对象 | 无 |
| `get_result(stream)` | 获取结果 | Stream 对象 | str 或 None |
| `reset_stream(stream)` | 重置流 | Stream 对象 | 无 |

### 5.2 使用模式

```python
# 1. 初始化
spotter = sherpa_onnx.KeywordSpotter(...)
stream = spotter.create_stream()

# 2. 推理循环
while True:
    # 接收音频
    stream.accept_waveform(rate, samples)
    
    # 解码
    while spotter.is_ready(stream):
        spotter.decode_stream(stream)
    
    # 获取结果
    result = spotter.get_result(stream)
    
    # 重置流
    if result:
        spotter.reset_stream(stream)
```

### 5.3 线程安全

```python
# 使用线程锁保护模型访问
with self.spotter_lock:
    self.stream.accept_waveform(rate, samples)
    while spotter.is_ready(stream):
        spotter.decode_stream(stream)
    result = spotter.get_result(stream)
    if result:
        spotter.reset_stream(stream)
```

**锁的作用**:
- 防止多线程并发访问模型
- 保证数据一致性

### 5.4 配置参数总结

| 参数 | 当前值 | 说明 |
|------|--------|------|
| `num_threads` | 1 | 低 CPU 占用 |
| `max_active_paths` | 4 | 平衡精度和速度 |
| `keywords_score` | 1.0 | 默认权重 |
| `keywords_threshold` | 0.01 | 低阈值，高灵敏度 |
| `num_trailing_blanks` | 1 | 最少空白帧 |
| `provider` | "cpu" | CPU 推理 |

---

## 附录

### A. 模型文件结构

```
models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01/
├── encoder-epoch-12-avg-2-chunk-16-left-64.onnx    # Encoder 模型
├── decoder-epoch-12-avg-2-chunk-16-left-64.onnx    # Decoder 模型
├── joiner-epoch-12-avg-2-chunk-16-left-64.onnx     # Joiner 模型
├── tokens.txt                                       # 词表文件
├── keywords.txt                                     # 唤醒词文件
└── README.md                                        # 模型说明
```

### B. 唤醒词格式

```
拼音序列 @中文唤醒词
```

**示例**:
```
n ǐ h ǎo x iǎo ān @你好小安
j iù m ìng a @救命啊
```

### C. 常见问题

**Q: 为什么使用 onnx 模型？**

A:
- 跨平台兼容性好
- 推理速度快
- 支持多种硬件后端

**Q: 为什么需要重置流？**

A:
- 清空内部缓冲
- 避免上一次检测影响下一次
- 保证检测准确性

**Q: 如何调整灵敏度？**

A:
- 降低 `keywords_threshold` (如 0.005)
- 提高 `keywords_score` (如 1.5)
- 增加 `num_trailing_blanks` (如 2-3)

---

**KWS 模型 API 详解版本**: v1.0  
**最后更新**: 2026-04-06  
**适用版本**: OdAgent v1.0
