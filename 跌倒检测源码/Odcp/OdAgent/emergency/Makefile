CC = gcc
CFLAGS = -Wall -Wextra -O2
BUILD_DIR = build
INCLUDES =
LDFLAGS = -lmosquitto -lcjson -lcurl -lpthread -lm
TARGET = $(BUILD_DIR)/alarm_mqtt_client
TEST_TARGET = $(BUILD_DIR)/sim800_test
SRCS = alarm_mqtt_client.c http_client.c sim800.c
TEST_SRCS = sim800_test.c sim800.c
OBJS = $(SRCS:%.c=$(BUILD_DIR)/%.o)
TEST_OBJS = $(TEST_SRCS:%.c=$(BUILD_DIR)/%.o)

.PHONY: all clean run test

all: $(TARGET) $(TEST_TARGET)

$(BUILD_DIR):
	mkdir -p $(BUILD_DIR)

$(BUILD_DIR)/%.o: %.c | $(BUILD_DIR)
	$(CC) $(CFLAGS) $(INCLUDES) -c $< -o $@

$(TARGET): $(OBJS)
	$(CC) $(OBJS) -o $(TARGET) $(LDFLAGS)

$(TEST_TARGET): $(TEST_OBJS)
	$(CC) $(TEST_OBJS) -o $(TEST_TARGET) $(LDFLAGS)

run: $(TARGET)
	./$(TARGET)

test: $(TEST_TARGET)
	./$(TEST_TARGET)

clean:
	rm -rf $(BUILD_DIR)
