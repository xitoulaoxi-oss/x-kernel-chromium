#ifndef XK_WS_ACCEPT_H
#define XK_WS_ACCEPT_H

/* RFC 6455: base64(SHA1(client_key + GUID)), 28 characters plus NUL. */
void ws_accept_key(const char *key, char out[29]);

#endif
