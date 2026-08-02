#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <unistd.h>
#include <stdbool.h>
#include <mosquitto.h>
#include <cjson/cJSON.h>
#include "http_client.h"
#include "sim800.h"

#define MQTT_CLIENT_ID "emergency_alarm_client"
#define MQTT_HOST "127.0.0.1"
#define MQTT_PORT 1883
#define MQTT_TOPIC "njjcw/emergency"
#define MQTT_QOS 1
#define NETWORK_CHECK_TARGET "223.5.5.5"
#define SERVERCHAN_URL "https://sctapi.ftqq.com/SCT349646TfeXQ0NQYWvb9K89ypJPfCvkm.send?title=messagetitle"
#define SMS_PHONE_NUMBER "18952949585"

static volatile sig_atomic_t running = 1;
static volatile sig_atomic_t connected = 0;

static void on_signal(int sig) {
    (void)sig;
    running = 0;
}

static int has_network_connection(void) {
    int ret = system("ping -c 1 -W 1 " NETWORK_CHECK_TARGET " > /dev/null 2>&1");
    return ret == 0;
}

static const char* get_alarm_title(int type) {
    if (type == 1) {
        return "儿童摔倒告警";
    }
    if (type == 2) {
        return "儿童身体异常告警";
    }
    return "儿童紧急告警";
}

static int send_serverchan_message(int type, const char *text) {
    const char *title = get_alarm_title(type);
    const char *desp = text ? text : "收到紧急事件，请尽快查看";
    http_response_t response;
    int ret = http_post_form(SERVERCHAN_URL, title, desp, &response);
    if (ret != 0) {
        fprintf(stderr, "Server酱发送失败: title=%s\n", title);
        return -1;
    }

    printf("Server酱发送成功: title=%s\n", title);
    if (response.data) {
        printf("Server酱响应: %.*s\n", (int)response.size, response.data);
    }
    http_response_free(&response);
    return 0;
}

static void process_alarm_message(const char *payload, int payloadlen) {
    if (!payload || payloadlen <= 0) {
        return;
    }

    char *buf = (char *)malloc((size_t)payloadlen + 1);
    if (!buf) {
        return;
    }

    memcpy(buf, payload, (size_t)payloadlen);
    buf[payloadlen] = '\0';

    cJSON *root = cJSON_Parse(buf);
    if (!root) {
        printf("收到非JSON消息: %s\n", buf);
        free(buf);
        return;
    }

    cJSON *type_item = cJSON_GetObjectItem(root, "type");
    cJSON *text_item = cJSON_GetObjectItem(root, "text");
    int type = cJSON_IsNumber(type_item) ? type_item->valueint : 0;
    const char *text = cJSON_IsString(text_item) ? text_item->valuestring : "无文本";
    int online = has_network_connection();

    printf("收到报警: type=%d text=%s route=%s\n",
           type,
           text,
           online ? "wechat" : "sms");

    if (online) {
        send_serverchan_message(type, text); // 微信报警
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
                if (send_sms(SMS_PHONE_NUMBER, sms_content) == 0) { // 短信报警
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

    cJSON_Delete(root);
    free(buf);
}

static void on_connect(struct mosquitto *mosq, void *obj, int rc) {
    (void)obj;
    if (rc == MOSQ_ERR_SUCCESS) {
        connected = 1;
        int sub_rc = mosquitto_subscribe(mosq, NULL, MQTT_TOPIC, MQTT_QOS);
        if (sub_rc != MOSQ_ERR_SUCCESS) {
            fprintf(stderr, "订阅主题失败: %s\n", mosquitto_strerror(sub_rc));
        } else {
            printf("报警器已启动，订阅主题: %s\n", MQTT_TOPIC);
        }
        return;
    }

    connected = 0;
    fprintf(stderr, "MQTT连接失败: %s\n", mosquitto_connack_string(rc));
}

static void on_disconnect(struct mosquitto *mosq, void *obj, int rc) {
    (void)mosq;
    (void)obj;
    connected = 0;
    if (rc != MOSQ_ERR_SUCCESS && running) {
        fprintf(stderr, "MQTT异常断开: %s\n", mosquitto_strerror(rc));
    }
}

static void on_message(struct mosquitto *mosq, void *obj, const struct mosquitto_message *msg) {
    (void)mosq;
    (void)obj;
    if (!msg || !msg->payload) {
        return;
    }
    process_alarm_message((const char *)msg->payload, msg->payloadlen);
}

int main(void) {
    struct mosquitto *mosq = NULL;
    int rc;

    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);

    rc = mosquitto_lib_init();
    if (rc != MOSQ_ERR_SUCCESS) {
        fprintf(stderr, "初始化mosquitto库失败: %s\n", mosquitto_strerror(rc));
        return 1;
    }

    mosq = mosquitto_new(MQTT_CLIENT_ID, true, NULL);
    if (!mosq) {
        fprintf(stderr, "创建MQTT客户端失败\n");
        mosquitto_lib_cleanup();
        return 1;
    }

    mosquitto_connect_callback_set(mosq, on_connect);
    mosquitto_disconnect_callback_set(mosq, on_disconnect);
    mosquitto_message_callback_set(mosq, on_message);
    mosquitto_reconnect_delay_set(mosq, 1, 5, true);

    rc = mosquitto_connect_async(mosq, MQTT_HOST, MQTT_PORT, 30);
    if (rc != MOSQ_ERR_SUCCESS) {
        fprintf(stderr, "连接MQTT失败: %s\n", mosquitto_strerror(rc));
        mosquitto_destroy(mosq);
        mosquitto_lib_cleanup();
        return 1;
    }

    rc = mosquitto_loop_start(mosq);
    if (rc != MOSQ_ERR_SUCCESS) {
        fprintf(stderr, "启动MQTT循环失败: %s\n", mosquitto_strerror(rc));
        mosquitto_destroy(mosq);
        mosquitto_lib_cleanup();
        return 1;
    }

    while (running) {
        if (!connected) {
            usleep(200000);
        } else {
            usleep(500000);
        }
    }

    mosquitto_disconnect(mosq);
    mosquitto_loop_stop(mosq, true);
    mosquitto_destroy(mosq);
    mosquitto_lib_cleanup();
    printf("报警器已退出\n");
    return 0;
}
