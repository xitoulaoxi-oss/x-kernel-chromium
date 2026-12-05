#include "ws_accept.h"

#include "sha1.h"

#include <string.h>

static void b64_20(const unsigned char in[20], char out[29]) {
    static const char *t = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    int i, o = 0;
    for (i = 0; i < 18; i += 3) {
        unsigned a = in[i], b = in[i + 1], c = in[i + 2];
        out[o++] = t[a >> 2];
        out[o++] = t[((a & 3) << 4) | (b >> 4)];
        out[o++] = t[((b & 15) << 2) | (c >> 6)];
        out[o++] = t[c & 63];
    }
    {
        unsigned a = in[18], b = in[19];
        out[o++] = t[a >> 2];
        out[o++] = t[((a & 3) << 4) | (b >> 4)];
        out[o++] = t[(b & 15) << 2];
        out[o++] = '=';
    }
    out[o] = 0;
}

void ws_accept_key(const char *key, char out[29]) {
    char buf[128];
    unsigned char d[20];
    size_t n = strlen(key);
    if (n > sizeof buf - 37) n = sizeof buf - 37;
    memcpy(buf, key, n);
    memcpy(buf + n, "258EAFA5-E914-47DA-95CA-C5AB0DC85B11", 36);
    sha1(buf, n + 36, d);
    b64_20(d, out);
}
