/**
 * sim800.h - SIM800模块通信程序头文件
 * 提供短信发送功能接口
 */

#ifndef SIM800_H
#define SIM800_H

// 初始化串口
int init_serial(const char* port);

// 准备短信发送环境
int prepare_sms();

// 发送短信
int send_sms(const char* phone_number, const char* message);

// 关闭串口（在需要时调用）
void close_serial();

#endif // SIM800_H
