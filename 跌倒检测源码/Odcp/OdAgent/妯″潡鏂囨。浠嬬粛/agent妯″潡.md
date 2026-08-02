# brain_service.py 接口文档

## 1. 文件职责

`brain_service.py` 是整个 Agent 的编排中枢，负责：

- 订阅各微服务事件
- 在 KWS、STT、TTS、Vision 之间转发控制命令
- 调用 LLM 做意图识别与回复生成
- 管理跌倒确认流程
- 在紧急场景下向 `njjcw/emergency` 发布报警消息

它不是一个算法服务，而是一个“事件驱动编排器”。

---

## 2. MQTT 接口

## 2.1 订阅 Topic

- 事件订阅：`agent/evt/+/+`
- 状态订阅：`agent/state/+/+`

当前代码只真正处理事件 Topic，状态 Topic 会被直接忽略。

## 2.2 下发 Topic

- KWS 命令：`agent/cmd/kws/{device_id}`
- STT 命令：`agent/cmd/stt/{device_id}`
- TTS 命令：`agent/cmd/tts/{device_id}`
- 紧急报警：`njjcw/emergency`

## 2.3 Brain 没有自己的公开命令 Topic

Brain 当前没有：

- `agent/cmd/brain/{device_id}`
- `agent/evt/brain/{device_id}`
- `agent/state/brain/{device_id}`

因此它更像一个进程内 orchestrator，而不是对外提供独立 MQTT 服务接口的模块。

---

## 3. Brain 消费的上游事件

### 3.1 KWS 事件

#### `wake`

收到后：

- 识别唤醒词
- 播放对应提示音
- 直接启动 STT

当前设计中，KWS 在本地命中唤醒词后已经自行暂停，因此 Brain 不再为这个场景补发 `kws stop`。

### 3.2 STT 事件

#### `result`

收到后分三种路径：

- 如果当前处于跌倒确认流程，走跌倒确认专用处理
- 如果原始文本已命中本地紧急症状规则，直接报警并播报
- 否则调用 LLM 生成意图与回复，再驱动 TTS

### 3.3 TTS 事件

#### `done` / `stopped`

收到后：

- 如果当前设备还处于跌倒确认会话中，则再次启动 STT 做确认问答
- 否则恢复 KWS 监听

### 3.4 Vision 事件

#### `fall_detected`

收到后：

- 创建待确认会话
- 强制停止 KWS 让出麦克风
- 播放跌倒提示音
- 拉起 STT 进入确认问答

#### `standing_recovery`

收到后：

- 清理待确认会话
- 恢复 KWS

---

## 4. Brain 向下游发布的消息

### 4.1 KWS 命令

#### `start`

```json
{
  "action": "start"
}
```

语义：允许 KWS 恢复监听。

#### `stop`

```json
{
  "action": "stop"
}
```

语义：强制 KWS 让出麦克风。当前主要用于跌倒事件链路。

### 4.2 STT 命令

#### `start`

```json
{
  "action": "start",
  "wake_word": "你好蛋哥",
  "session_id": "s-001",
  "trace_id": "t-001"
}
```

语义：启动一次录音识别。

### 4.3 TTS 命令

#### `speak`

```json
{
  "action": "speak",
  "text": "我在这里陪着您。",
  "session_id": "s-001",
  "trace_id": "t-001"
}
```

语义：播报给用户。

### 4.4 紧急报警消息

Brain 向 `njjcw/emergency` 发布的消息格式如下：

```json
{
  "type": 1,
  "text": "检测到疑似跌倒，请尽快确认"
}
```

或：

```json
{
  "type": 2,
  "text": "老人疑似呼吸困难，请尽快处理"
}
```

当前约定：

- `type = 1`：跌倒相关报警
- `type = 2`：身体异常报警

---

## 5. LLM 接口

Brain 通过本地 HTTP 接口调用 LLM：

- URL：`http://127.0.0.1:8080/v1/chat/completions`

请求风格为 OpenAI 兼容格式，核心输出要求是：

```text
用户意图: <紧急事件|情绪安抚|闲聊>
回复消息: <中文回复>
```

Brain 会解析这两个字段，并根据意图决定：

- 是否报警
- 是否做安抚播报
- 是否直接走普通闲聊播报

---

## 6. Brain 的状态机

Brain 没有显式对外发布自己的状态，但内部其实有一套很清晰的“隐式状态机”。

## 6.1 正常语音链路状态机

```text
待唤醒 -> 已唤醒 -> STT中 -> 理解/决策中 -> TTS中 -> 恢复KWS -> 待唤醒
```

### 状态说明

#### `待唤醒`

- KWS 正常监听
- Brain 等待 `wake`

#### `已唤醒`

- 收到 KWS 的 `wake`
- 立即转入 STT 启动逻辑

#### `STT中`

- Brain 等待 STT 的 `result`

#### `理解/决策中`

- 先走本地紧急规则快速判断
- 否则调用 LLM
- 最终生成 TTS 播报文本

#### `TTS中`

- 等待 `done/stopped`

#### `恢复KWS`

- 普通对话结束后给 KWS 发 `start`

## 6.2 跌倒确认链路状态机

```text
正常状态 -> 收到 fall_detected -> 停KWS/播提示音 -> STT确认
        -> 用户确认需要帮助 -> 报警并播报 -> 恢复或结束
        -> 用户确认没事 -> 取消并恢复KWS
        -> 未听清 -> 重试一次 -> 再次STT确认
        -> 收到 standing_recovery -> 直接结束并恢复KWS
```

这一条链路的核心状态载体是：

- `pending_fall_confirmations`

它是一个按 `device_id` 维护的待确认会话表，记录：

- `text`
- `session_id`
- `trace_id`
- `requested_at`
- `retry_count`

### 跌倒确认的判定结果

- 命中取消词
  - 清理待确认状态
  - 播报“已取消”
- 命中求助词
  - 发布跌倒报警
  - 播报“已发送告警”
- 空文本或模糊文本
  - 未超过重试上限时重试
  - 超过上限后按高风险自动报警

---

## 7. 与各服务的职责边界

### 7.1 Brain 与 KWS

- KWS 自己负责唤醒后的本地暂停
- Brain 负责何时恢复 `kws start`
- Brain 保留 `kws stop` 能力，用于跌倒等外部抢占场景

### 7.2 Brain 与 STT

- STT 只负责把语音转成文本
- Brain 负责理解文本并决定后续动作

### 7.3 Brain 与 TTS

- TTS 只负责说话
- Brain 负责决定说什么，以及说完后下一步做什么

### 7.4 Brain 与 Vision

- Vision 只负责检测和上报
- Brain 负责把视觉事件转成业务动作

### 7.5 Brain 与报警器

- Brain 只负责向 `njjcw/emergency` 发布统一报警消息
- 真正的外部通知发送由 `alarm_mqtt_client.c` 负责

---

## 8. 典型时序

### 8.1 普通唤醒对话

```text
KWS -> Brain: wake
Brain -> STT: start
STT -> Brain: result
Brain -> LLM: chat completion
Brain -> TTS: speak
TTS -> Brain: done
Brain -> KWS: start
```

### 8.2 跌倒确认

```text
Vision -> Brain: fall_detected
Brain -> KWS: stop
Brain -> STT: start
STT -> Brain: result
Brain -> TTS: speak
TTS -> Brain: done
Brain -> STT: start
```

---

## 9. 注意事项

- Brain 当前忽略所有 `agent/state/+/+` 消息，只消费事件消息
- Brain 的“状态机”是进程内隐式状态，不会通过 MQTT 对外发布
- 跌倒确认是按设备维度维护的，因此天然支持多设备并发，但当前仍需注意共享内存字典的线程安全扩展问题
