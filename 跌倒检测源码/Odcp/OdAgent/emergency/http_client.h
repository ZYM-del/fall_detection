#ifndef HTTP_CLIENT_H
#define HTTP_CLIENT_H

#include <stddef.h>

typedef struct {
    char* data;
    size_t size;
} http_response_t;

int http_post(const char* url, const char* post_data, http_response_t* response);
int http_post_form(const char* url, const char* title, const char* desp, http_response_t* response);
void http_response_free(http_response_t* response);

#endif
