#include "http_client.h"
#include <curl/curl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char* url_encode_string(const char* str) {
    if (!str) return NULL;

    char* encoded = curl_easy_escape(NULL, str, 0);
    if (!encoded) return NULL;

    char* result = strdup(encoded);
    curl_free(encoded);
    return result;
}

static size_t write_callback(void* contents, size_t size, size_t nmemb, void* userp) {
    size_t realsize = size * nmemb;
    http_response_t* response = (http_response_t*)userp;

    char* ptr = realloc(response->data, response->size + realsize + 1);
    if (!ptr) {
        return 0;
    }

    response->data = ptr;
    memcpy(&(response->data[response->size]), contents, realsize);
    response->size += realsize;
    response->data[response->size] = 0;

    return realsize;
}

int http_post_form(const char* url, const char* title, const char* desp, http_response_t* response) {
    if (!url || !title) {
        fprintf(stderr, "http_post_form invalid url or title\n");
        return -1;
    }

    char* encoded_title = url_encode_string(title);
    char* encoded_desp = url_encode_string(desp ? desp : "");

    if (!encoded_title || !encoded_desp) {
        fprintf(stderr, "http_post_form encode failed\n");
        free(encoded_title);
        free(encoded_desp);
        return -1;
    }

    char post_data[8192];
    snprintf(post_data, sizeof(post_data), "title=%s&desp=%s", encoded_title, encoded_desp);

    free(encoded_title);
    free(encoded_desp);

    return http_post(url, post_data, response);
}

int http_post(const char* url, const char* post_data, http_response_t* response) {
    if (!url || !response) {
        fprintf(stderr, "http_post invalid args\n");
        return -1;
    }

    CURL* curl;
    CURLcode res;
    long http_code = 0;

    curl_global_init(CURL_GLOBAL_DEFAULT);
    curl = curl_easy_init();

    if (!curl) {
        fprintf(stderr, "http_post curl init failed\n");
        return -1;
    }

    response->data = NULL;
    response->size = 0;

    curl_easy_setopt(curl, CURLOPT_URL, url);
    curl_easy_setopt(curl, CURLOPT_POSTFIELDS, post_data ? post_data : "");
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, write_callback);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, (void*)response);
    curl_easy_setopt(curl, CURLOPT_USERAGENT, "emergency-alarm/1.0");
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 10L);

    res = curl_easy_perform(curl);
    if (res != CURLE_OK) {
        fprintf(stderr, "http_post perform failed: %s\n", curl_easy_strerror(res));
        curl_easy_cleanup(curl);
        curl_global_cleanup();
        return -1;
    }

    curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &http_code);
    curl_easy_cleanup(curl);
    curl_global_cleanup();

    if (http_code != 200) {
        fprintf(stderr, "http_post http code: %ld\n", http_code);
        return -1;
    }

    return 0;
}

void http_response_free(http_response_t* response) {
    if (response && response->data) {
        free(response->data);
        response->data = NULL;
        response->size = 0;
    }
}
