/**
 * sim800.c - SIM800模块通信程序 (Ubuntu 22.04版本)
 * 仅修复“未收到模块就绪提示符”问题
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <termios.h>
#include <errno.h>
#include <stdint.h>

#define simport "/dev/ttyUSB0"
#define FALL_MSG "检测到儿童摔倒"   
#define rc_number "13338602419"  
 
// 串口文件描述符
int serial_fd = -1;

int send_command(const char* command);

int read_response(char* buffer, int buffer_size);

int response_has_ok(const char* buffer) {
    return buffer != NULL && strstr(buffer, "\nOK") != NULL;
}

int response_has_error(const char* buffer) {
    return buffer != NULL && (strstr(buffer, "\nERROR") != NULL ||
           strstr(buffer, "+CME ERROR:") != NULL ||
           strstr(buffer, "+CMS ERROR:") != NULL);
}

int execute_at_command(const char* command, useconds_t wait_us, char* buffer, int buffer_size) {
    if (send_command(command) != 0) {
        return -1;
    }

    usleep(wait_us);
    if (read_response(buffer, buffer_size) <= 0) {
        printf("命令无响应: %s\n", command);
        return -1;
    }

    if (response_has_error(buffer)) {
        printf("命令执行失败: %s\n", command);
        return -1;
    }

    if (!response_has_ok(buffer)) {
        printf("命令未返回OK: %s\n", command);
        return -1;
    }

    return 0;
}

int parse_registration_status(const char* buffer) {
    if (buffer == NULL) {
        return -1;
    }

    const char* creg = strstr(buffer, "+CREG:");
    if (creg == NULL) {
        return -1;
    }

    creg = strchr(creg, ':');
    if (creg == NULL) {
        return -1;
    }
    creg++;

    while (*creg == ' ') {
        creg++;
    }

    int first = -1;
    int second = -1;
    if (sscanf(creg, "%d,%d", &first, &second) == 2) {
        return second;
    }
    if (sscanf(creg, "%d", &first) == 1) {
        return first;
    }

    return -1;
}

int ensure_network_ready() {
    char buffer[1024];

    if (execute_at_command("AT+CMEE=2", 500000, buffer, sizeof(buffer)) != 0) {
        return -1;
    }

    if (execute_at_command("AT+CPIN?", 500000, buffer, sizeof(buffer)) != 0) {
        return -1;
    }
    if (strstr(buffer, "READY") == NULL) {
        printf("SIM卡未就绪: %s\n", buffer);
        return -1;
    }

    if (execute_at_command("AT+CSQ", 500000, buffer, sizeof(buffer)) != 0) {
        return -1;
    }

    if (execute_at_command("AT+CREG=2", 500000, buffer, sizeof(buffer)) != 0) {
        return -1;
    }

    if (execute_at_command("AT+CREG?", 500000, buffer, sizeof(buffer)) != 0) {
        return -1;
    }

    int reg_status = parse_registration_status(buffer);
    if (reg_status == 1 || reg_status == 5) {
        printf("网络已注册\n");
        return 0;
    }

    printf("当前未注册网络，尝试自动选网\n");
    if (execute_at_command("AT+COPS=0", 1000000, buffer, sizeof(buffer)) != 0) {
        return -1;
    }

    for (int attempt = 0; attempt < 15; attempt++) {
        usleep(2000000);
        if (execute_at_command("AT+CREG?", 500000, buffer, sizeof(buffer)) != 0) {
            return -1;
        }

        reg_status = parse_registration_status(buffer);
        if (reg_status == 1 || reg_status == 5) {
            printf("网络注册成功\n");
            return 0;
        }
    }

    execute_at_command("AT+COPS?", 500000, buffer, sizeof(buffer));
    printf("网络注册失败，请检查现场2G覆盖、SIM卡状态或天线连接\n");
    return -1;
}

int utf8_to_unicode_hex(const char* utf8, char* output, size_t output_size) {
    if (utf8 == NULL || output == NULL || output_size == 0) {
        return -1;
    }

    const unsigned char* p = (const unsigned char*)utf8;
    size_t out_idx = 0;
    static const char hex_chars[] = "0123456789ABCDEF";

    while (*p != '\0') {
        uint32_t codepoint = 0;

        if ((*p & 0x80) == 0x00) {
            codepoint = *p;
            p += 1;
        } else if ((*p & 0xE0) == 0xC0) {
            if ((p[1] & 0xC0) != 0x80) {
                return -1;
            }
            codepoint = ((uint32_t)(p[0] & 0x1F) << 6) |
                        (uint32_t)(p[1] & 0x3F);
            if (codepoint < 0x80) {
                return -1;
            }
            p += 2;
        } else if ((*p & 0xF0) == 0xE0) {
            if ((p[1] & 0xC0) != 0x80 || (p[2] & 0xC0) != 0x80) {
                return -1;
            }
            codepoint = ((uint32_t)(p[0] & 0x0F) << 12) |
                        ((uint32_t)(p[1] & 0x3F) << 6) |
                        (uint32_t)(p[2] & 0x3F);
            if (codepoint < 0x800) {
                return -1;
            }
            p += 3;
        } else if ((*p & 0xF8) == 0xF0) {
            if ((p[1] & 0xC0) != 0x80 || (p[2] & 0xC0) != 0x80 || (p[3] & 0xC0) != 0x80) {
                return -1;
            }
            codepoint = ((uint32_t)(p[0] & 0x07) << 18) |
                        ((uint32_t)(p[1] & 0x3F) << 12) |
                        ((uint32_t)(p[2] & 0x3F) << 6) |
                        (uint32_t)(p[3] & 0x3F);
            if (codepoint < 0x10000 || codepoint > 0x10FFFF) {
                return -1;
            }
            return -1;
        } else {
            return -1;
        }

        if (codepoint > 0xFFFF || (codepoint >= 0xD800 && codepoint <= 0xDFFF)) {
            return -1;
        }

        if (out_idx + 4 >= output_size) {
            return -1;
        }

        output[out_idx++] = hex_chars[(codepoint >> 12) & 0x0F];
        output[out_idx++] = hex_chars[(codepoint >> 8) & 0x0F];
        output[out_idx++] = hex_chars[(codepoint >> 4) & 0x0F];
        output[out_idx++] = hex_chars[codepoint & 0x0F];
    }

    if (out_idx >= output_size) {
        return -1;
    }
    output[out_idx] = '\0';
    return 0;
}

// 初始化串口（仅修改超时配置）
int init_serial(const char* port) {
    serial_fd = open(port, O_RDWR | O_NOCTTY | O_NDELAY);
    
    if (serial_fd == -1) {
        perror("无法打开串口");
        return -1;
    }
    
    struct termios options;
    if (tcgetattr(serial_fd, &options) != 0) {
        perror("无法获取串口状态");
        close(serial_fd);
        serial_fd = -1;
        return -1;
    }
    
    cfsetispeed(&options, B9600);
    cfsetospeed(&options, B9600);
    options.c_cflag &= ~CSIZE;
    options.c_cflag |= CS8;
    options.c_cflag &= ~PARENB;
    options.c_cflag &= ~CSTOPB;
    options.c_cflag &= ~0x8000;
    options.c_cflag |= CREAD | CLOCAL;
    options.c_iflag &= ~(IXON | IXOFF | IXANY);
    options.c_iflag &= ~(IGNBRK | BRKINT | PARMRK | ISTRIP | INLCR | IGNCR | ICRNL);
    options.c_oflag &= ~OPOST;
    options.c_oflag &= ~ONLCR;
    options.c_lflag &= ~(ECHO | ECHONL | ICANON | ISIG | IEXTEN);
    
    // ========== 关键修改1：修复超时配置 ==========
    options.c_cc[VTIME] = 1;  // 100ms超时（原0会永久阻塞）
    options.c_cc[VMIN] = 0;   // 无数据也返回（原1会阻塞）
    
    if (tcsetattr(serial_fd, TCSANOW, &options) != 0) {
        perror("无法设置串口状态");
        close(serial_fd);
        serial_fd = -1;
        return -1;
    }
    
    // ========== 新增：清空缓冲区 ==========
    tcflush(serial_fd, TCIOFLUSH);
    
    printf("串口 %s 初始化成功,波特率:9600\n", port);
    return 0;
}

// 发送命令到SIM800
int send_command(const char* command) {
    if (serial_fd == -1) {
        printf("串口未初始化\n");
        return -1;
    }
    
    char full_command[256];
    sprintf(full_command, "%s\r\n", command);
    
    int bytes_written = write(serial_fd, full_command, strlen(full_command));
    if (bytes_written == -1) {
        perror("发送命令失败");
        return -1;
    }
    
    printf("发送命令: %s", full_command);
    return 0;
}

// 读取SIM800的响应（优化读取逻辑）
int read_response(char* buffer, int buffer_size) {
    if (serial_fd == -1) {
        printf("串口未初始化\n");
        return -1;
    }
    
    // ========== 关键修改2：循环读取，直到超时/读满 ==========
    memset(buffer, 0, buffer_size); // 清空缓冲区
    int total_bytes = 0;
    int retry = 0;
    while (retry < 10) { // 循环10次，总计等待1秒
        int bytes_read = read(serial_fd, buffer + total_bytes, buffer_size - total_bytes - 1);
        if (bytes_read > 0) {
            total_bytes += bytes_read;
            // 读到>提示符直接返回
            if (strstr(buffer, "> ") != NULL) break;
        } else if (bytes_read == -1 && errno != EAGAIN) {
            perror("读取响应失败");
            return -1;
        }
        usleep(100000); // 每次等待100ms
        retry++;
    }
    
    buffer[total_bytes] = '\0';
    if (total_bytes > 0) {
        printf("接收到响应: %s", buffer);
    }
    
    return total_bytes;
}

int prepare_sms() {
    if (serial_fd == -1) {
        printf("串口未初始化\n");
        return -1;
    }

    char buffer[1024];
    if (ensure_network_ready() != 0) {
        return -1;
    }

    if (execute_at_command("AT+CMGF=1", 500000, buffer, sizeof(buffer)) != 0) {
        printf("设置短信模式失败\n");
        return -1;
    }

    if (execute_at_command("AT+CSCS=\"UCS2\"", 500000, buffer, sizeof(buffer)) != 0) {
        printf("设置字符集失败\n");
        return -1;
    }

    if (execute_at_command("AT+CSMP=17,167,0,8", 500000, buffer, sizeof(buffer)) != 0) {
        printf("设置CSMP失败\n");
        return -1;
    }

    if (execute_at_command("AT+CSCA?", 500000, buffer, sizeof(buffer)) != 0) {
        printf("读取短信中心号码失败\n");
        return -1;
    }

    printf("短信发送准备完成\n");
    return 0;
}

// 发送短信内容（仅修改指令结尾+等待时间）
int send_sms(const char* phone_number, const char* message) {
    if (serial_fd == -1) {
        printf("串口未初始化\n");
        return -1;
    }

    char unicode_phone_number[256];
    if (utf8_to_unicode_hex(phone_number, unicode_phone_number, sizeof(unicode_phone_number)) != 0) {
        printf("手机号UTF-8转Unicode失败\n");
        return -1;
    }

    char unicode_message[1024];
    if (utf8_to_unicode_hex(message, unicode_message, sizeof(unicode_message)) != 0) {
        printf("短信内容UTF-8转Unicode失败\n");
        return -1;
    }
    
    char command[256];
    // ========== 关键修改4：指令结尾补全\n，和send_command保持一致 ==========
    if (snprintf(command, sizeof(command), "AT+CMGS=\"%s\"\r\n", unicode_phone_number) >= (int)sizeof(command)) {
        printf("短信号码过长\n");
        return -1;
    }
    
    int bytes_written = write(serial_fd, command, strlen(command));
    if (bytes_written == -1) {
        perror("发送命令失败");
        return -1;
    }
    
    printf("发送命令: %s", command);
    
    // ========== 关键修改5：延长等待时间到2秒 ==========
    usleep(3000000); // 等待2秒（原1秒可能不够）
    char buffer[1024];
    int bytes_read = read_response(buffer, sizeof(buffer));
    
    if (bytes_read == 0 || strstr(buffer, "> ") == NULL) {
        printf("未收到模块就绪提示符，实际响应：%s\n", buffer); // 新增：打印实际响应
        return -1;
    }
    
    int bytes_written2 = write(serial_fd, unicode_message, strlen(unicode_message));
    if (bytes_written2 == -1) {
        perror("发送短信内容失败");
        return -1;
    }
    
    printf("发送短信内容: %s\n", unicode_message);
    
    char end_char = 26;
    bytes_written = write(serial_fd, &end_char, 1);
    if (bytes_written == -1) {
        perror("发送结束符失败");
        return -1;
    }
    
    printf("发送结束符\n");
    
    memset(buffer, 0, sizeof(buffer));
    int total_bytes = 0;
    int wait_ms = 0;
    while (wait_ms < 30000) {
        char chunk[256];
        int chunk_read = read(serial_fd, chunk, sizeof(chunk) - 1);
        if (chunk_read > 0) {
            chunk[chunk_read] = '\0';
            int can_copy = sizeof(buffer) - total_bytes - 1;
            if (can_copy > 0) {
                int copy_len = chunk_read < can_copy ? chunk_read : can_copy;
                memcpy(buffer + total_bytes, chunk, copy_len);
                total_bytes += copy_len;
                buffer[total_bytes] = '\0';
            }

            if (strstr(buffer, "ERROR") != NULL) {
                printf("短信发送失败: %s\n", buffer);
                return -1;
            }

            if (strstr(buffer, "+CMGS:") != NULL && strstr(buffer, "OK") != NULL) {
                printf("接收到响应: %s", buffer);
                printf("短信发送完成\n");
                return 0;
            }
        } else if (chunk_read == -1 && errno != EAGAIN) {
            perror("读取短信发送结果失败");
            return -1;
        }

        usleep(200000);
        wait_ms += 200;
    }

    if (total_bytes > 0) {
        printf("接收到响应: %s", buffer);
    }
    printf("短信发送失败,30秒内未收到+CMGS和OK\n");
    return -1;
}

// 监听读写操作（无修改）
void monitor_sim800() {
    char buffer[1024];
    char command[256];
    
    printf("开始监听SIM800操作\n");
    printf("输入AT命令,输入exit退出\n\n");
    
    while (1) {
        read_response(buffer, sizeof(buffer));
        
        printf("AT> ");
        if (fgets(command, sizeof(command), stdin) == NULL) {
            break;
        }
        command[strcspn(command, "\n")] = '\0';
        
        if (strcmp(command, "exit") == 0) {
            break;
        }
        
        send_command(command);
        usleep(1000000);
        read_response(buffer, sizeof(buffer));
        
        printf("\n");
    }
}

// 关闭串口
void close_serial() {
    if (serial_fd != -1) {
        close(serial_fd);
        serial_fd = -1;
        printf("串口已关闭\n");
    }
}
