# SMS模块集成说明

## 概述
已将SIM800 MSG模块的短信发送功能集成到alarm_mqtt_client中，当网络不可达时自动启用短信通知。

## 文件结构

### 核心文件
- `sim800.h` - SIM800模块头文件，定义公共接口
- `sim800.c` - SIM800模块实现，移除了main函数作为库使用
- `alarm_mqtt_client.c` - 主程序，集成了短信功能
- `sim800_test.c` - 独立测试程序，用于测试SIM800模块

### 编译文件
- `Makefile` - 更新了编译配置，支持主程序和测试程序

## 主要修改

### 1. 创建了sim800.h头文件
定义了以下公共接口：
- `int init_serial(const char* port)` - 初始化串口
- `int prepare_sms()` - 准备短信发送环境
- `int send_sms(const char* phone_number, const char* message)` - 发送短信
- `void close_serial()` - 关闭串口

### 2. 更新了alarm_mqtt_client.c
- 添加了`#include "sim800.h"`
- 定义了短信接收号码：`#define SMS_PHONE_NUMBER "13338602419"`
- 在`process_alarm_message`函数中添加了SMS逻辑：

```c
if (online) {
    send_serverchan_message(type, text);
} else {
    printf("外网不可达,启用短信通知\n");
    
    // 初始化SIM800模块
    if (init_serial("/dev/ttyUSB0") == 0) {
        // 准备短信发送环境
        if (prepare_sms() == 0) {
            // 构建短信内容
            char sms_content[512];
            snprintf(sms_content, sizeof(sms_content), 
                    "%s: %s", get_alarm_title(type), text);
            
            // 发送短信
            if (send_sms(SMS_PHONE_NUMBER, sms_content) == 0) {
                printf("短信发送成功\n");
            } else {
                printf("短信发送失败\n");
            }
        } else {
            printf("短信环境准备失败\n");
        }
        // 关闭串口
        close_serial();
    } else {
        printf("SIM800模块初始化失败\n");
    }
}
```

### 3. 更新了Makefile
- 添加了sim800.c到主程序编译
- 添加了sim800_test.c测试程序
- 新增了`make test`命令用于测试SMS模块

## 使用方法

### 编译主程序
```bash
make clean
make
```

### 运行主程序
```bash
make run
# 或者
./build/alarm_mqtt_client
```

### 测试SMS模块
```bash
make test
# 或者
./build/sim800_test
```

## 工作流程

1. **网络检测**：程序首先检测网络连接状态
2. **微信通知**：如果网络可达，通过Server酱发送微信通知
3. **短信通知**：如果网络不可达：
   - 初始化SIM800模块（/dev/ttyUSB0）
   - 准备短信发送环境
   - 构建短信内容（格式：告警标题: 告警内容）
   - 发送短信到指定号码
   - 关闭串口释放资源

## 短信内容格式
短信内容格式为：`{告警标题}: {告警内容}`
例如：`儿童摔倒告警: 检测到儿童摔倒`

## 注意事项

1. **硬件连接**：确保SIM800模块连接到/dev/ttyUSB0
2. **SIM卡**：确保SIM卡已插入并有信号
3. **串口权限**：确保程序有访问/dev/ttyUSB0的权限
4. **资源管理**：每次发送短信后会自动关闭串口，避免资源占用

## 测试验证

1. 断开网络连接
2. 发送MQTT告警消息到njjcw/emergency主题
3. 观察程序是否自动切换到短信通知
4. 检查是否收到短信
