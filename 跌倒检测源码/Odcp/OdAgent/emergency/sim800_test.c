/**
 * sim800_test.c - SIM800模块测试程序
 * 独立测试SIM800模块功能
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "sim800.h"

#define simport "/dev/ttyUSB0"
#define FALL_MSG "检测到儿童摔倒"   
#define rc_number "18952949585"  

int main() {
    if (init_serial(simport) != 0) {
        return 1;
    }
    
    printf("SIM800模块初始化成功\n");
    
    // 测试短信发送功能
    if (prepare_sms() != 0) {
        printf("短信发送准备失败\n");
        close_serial();
        return 1;
    }
    
    printf("----------\n");

    if (send_sms(rc_number, FALL_MSG) != 0) {
        printf("短信发送失败\n");
        close_serial();
        return 1;
    }
    
    printf("短信发送测试完成\n");
    
    close_serial();
    
    return 0;
}
