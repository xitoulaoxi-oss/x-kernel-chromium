/* Minimal SHA-1 for the WebSocket accept check (RFC 6455 section 4.1). */
#ifndef XK_SHA1_H
#define XK_SHA1_H

#include <stddef.h>
#include <stdint.h>

void sha1(const void *data, size_t len, unsigned char out[20]);

#endif
