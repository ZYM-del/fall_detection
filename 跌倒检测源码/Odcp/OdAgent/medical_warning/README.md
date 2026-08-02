# 医疗提醒模块

这是一个专为儿童设计的医疗日程管理和提醒系统，集成语音交互功能。

## 功能特性

### 📅 日程管理
- **药品管理**：记录每日服药时间、剂量和说明
- **任务安排**：管理健身操、检查等日常活动
- **自动更新**：每日0点自动刷新任务列表
- **状态跟踪**：记录任务完成情况和时间

### 🗣️ 语音交互
- **智能查询**：支持自然语言查询任务状态
- **语音确认**：服药后可通过语音确认完成
- **实时提醒**：到点自动语音提醒
- **多轮对话**：支持追问和确认交互

### 🔔 智能提醒
- **定时提醒**：准确到分钟的定时提醒
- **语音播报**：清晰的语音提醒内容
- **确认机制**：服药后等待语音确认
- **状态同步**：实时更新任务状态

## 文件结构

```
medical_warning/
├── __init__.py                 # 模块初始化
├── schedule_manager.py         # 日程管理核心
├── voice_schedule_interface.py # 语音交互接口
├── reminder_service.py         # 提醒服务
├── example_usage.py           # 使用示例
├── README.md                  # 说明文档
└── schedules.db               # SQLite数据库（自动创建）
```

## 快速开始

### 1. 基本使用

```python
from medical_warning import ScheduleManager, ReminderService

# 创建日程管理器
schedule_manager = ScheduleManager()

# 添加药品日程
schedule_manager.add_medicine_schedule(
    medicine_name="降压药",
    time="08:30",
    dosage="1片",
    instructions="饭后服用"
)

# 创建提醒服务
reminder_service = ReminderService(
    schedule_manager=schedule_manager,
    tts_callback=your_tts_function,  # 语音合成函数
    stt_callback=your_stt_function   # 语音识别函数
)

# 启动服务
reminder_service.start()
```

### 2. 集成到OdAgent

```python
# 在OdAgent主程序中
from medical_warning import ScheduleManager, ReminderService

class OdAgent:
    def __init__(self):
        self.schedule_manager = ScheduleManager()
        self.reminder_service = ReminderService(
            schedule_manager=self.schedule_manager,
            tts_callback=self.tts_speak,
            stt_callback=self.listen_for_response
        )
    
    def start(self):
        self.reminder_service.start()
    
    def process_voice_command(self, command):
        response = self.reminder_service.handle_voice_command(command)
        self.tts_speak(response)
```

## 支持的语音命令

### 📋 查询类命令
- **"今天什么时候吃药？"** - 查询今日所有服药时间
- **"降压药吃过了吗？"** - 查询特定药品服用状态
- **"今天有什么任务？"** - 查询今日所有安排
- **"健身操什么时候？"** - 查询特定活动时间

### ✅ 确认类命令
- **"我吃了降压药"** - 确认服药完成
- **"已经吃了"** - 确认当前药品已服用
- **"开始健身"** - 确认开始健身活动

## 数据库设计

### 药品日程表 (medicine_schedules)
```sql
CREATE TABLE medicine_schedules (
    id INTEGER PRIMARY KEY,
    medicine_name TEXT NOT NULL,    -- 药品名称
    time TEXT NOT NULL,            -- 服用时间 "08:30"
    dosage TEXT,                   -- 剂量 "1片"
    instructions TEXT,             -- 说明 "饭后服用"
    is_active BOOLEAN DEFAULT 1,   -- 是否启用
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### 服药记录表 (medicine_records)
```sql
CREATE TABLE medicine_records (
    id INTEGER PRIMARY KEY,
    medicine_name TEXT NOT NULL,   -- 药品名称
    date TEXT NOT NULL,           -- 日期 "2024-01-15"
    scheduled_time TEXT NOT NULL, -- 预定时间 "08:30"
    actual_time TEXT,             -- 实际服用时间 "08:35"
    confirmed_by TEXT DEFAULT 'voice', -- 确认方式
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

## API接口

### ScheduleManager 类
```python
# 添加药品日程
add_medicine_schedule(medicine_name, time, dosage="", instructions="")

# 添加通用任务
add_general_schedule(task_name, task_type, time, description="")

# 获取今日药品
get_today_medicines() -> List[Dict]

# 获取今日任务
get_today_tasks() -> List[Dict]

# 检查药品状态
check_medicine_status(medicine_name, date=None) -> Dict

# 标记药品已服用
mark_medicine_taken(medicine_name, scheduled_time, confirmed_by='voice') -> bool
```

### ReminderService 类
```python
# 处理语音命令
handle_voice_command(command: str) -> str

# 检查待完成任务
check_pending_tasks() -> str

# 设置语音回调
set_tts_callback(callback: Callable)
set_stt_callback(callback: Callable)

# 启动/停止服务
start() / stop()
```

## 部署要求

### 依赖包
```bash
pip install apscheduler sqlite3
```

### 系统要求
- Python 3.7+
- SQLite3 (Python内置)
- 语音识别和合成服务（需要自行集成）

## 配置说明

### 时区设置
系统默认使用本地时区，如需修改可在代码中调整：
```python
import pytz
tz = pytz.timezone('Asia/Shanghai')
```

### 提醒时间窗口
默认在任务时间前后5分钟内提醒，可在代码中调整：
```python
if time_diff <= 300:  # 300秒 = 5分钟
```

## 扩展功能

### 1. 网页管理界面
可以基于Flask创建网页管理界面：
```python
from flask import Flask, request, jsonify

app = Flask(__name__)

@app.route('/api/schedules')
def get_schedules():
    return jsonify(schedule_manager.get_today_tasks())
```

### 2. 摄像头集成
健身操时可调用摄像头：
```python
def start_exercise_camera():
    # 启动摄像头进行动作检测
    camera_service.start_detection()
```

### 3. 紧急联系
服药异常时可发送通知：
```python
def emergency_alert(medicine_name):
    # 发送通知给家人或护工
    notification_service.send_alert(f"儿童未按时服用{medicine_name}")
```

## 故障排除

### 常见问题

1. **数据库文件权限问题**
   - 确保程序有写入权限
   - 检查文件路径是否正确

2. **语音识别不准确**
   - 调整麦克风设置
   - 优化语音识别模型

3. **提醒时间不准确**
   - 检查系统时区设置
   - 确认系统时间同步

### 日志调试
启用详细日志：
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## 许可证

本模块遵循MIT许可证，可自由使用和修改。
