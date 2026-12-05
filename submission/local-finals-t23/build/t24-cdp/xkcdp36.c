/* Task book 10: guest-side CDP client, static aarch64, libc only.
 *
 * The delivered rootfs has no python3/perl/apt/dpkg/curl/gcc, so the Python
 * stdlib route in the task book is blocked. This is a functionally equivalent
 * implementation: a real CDP client running INSIDE the guest, using raw TCP
 * plus a self-contained WebSocket handshake/framing implementation. The
 * XK_RENDERER_READY line is printed by this guest process only after the
 * renderer role, /proc stat22, main frame/loader and the page's own
 * document.readyState == "complete" have all been verified.
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <dirent.h>
#include <fcntl.h>
#include <math.h>
#include <netdb.h>
#include <netinet/in.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>
#include "jparse.h"
#include "ws_accept.h"

#define CDP_PORT 9222
static char diag[512];
static double g_start;
static double now_s(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec / 1e9;
}


static void note(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(diag, sizeof diag, fmt, ap);
    va_end(ap);
    printf("CDP_DIAG %s\n", diag);
    fflush(stdout);
}


static int contains_n(const char *s, size_t n, const char *needle);

/* The renderer pid is a /proc fact, not something the browser has to tell us.
   Asking the browser cost a whole WebSocket handshake that sometimes never
   completes, while the page itself had already loaded. */
static int renderer_pids(int *out, int cap) {
    DIR *d = opendir("/proc");
    struct dirent *e;
    int n = 0;
    if (!d) return 0;
    while ((e = readdir(d)) != NULL && n < cap) {
        char path[64], buf[4096];
        int fd, k;
        if (e->d_name[0] < '0' || e->d_name[0] > '9') continue;
        snprintf(path, sizeof path, "/proc/%s/cmdline", e->d_name);
        note("proc_open pid=%s", e->d_name);
        fd = open(path, O_RDONLY);
        note("proc_open_done pid=%s fd=%d", e->d_name, fd);
        if (fd < 0) continue;
        k = (int)read(fd, buf, sizeof buf - 1);
        close(fd);
        if (k <= 0) continue;
        buf[k] = 0;
        if (contains_n(buf, (size_t)k, "--type=renderer")) out[n++] = atoi(e->d_name);
    }
    closedir(d);
    return n;
}

static int connect_tcp(void) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in sa;
    struct timeval tv;
    int flags, rc, soerr = 0;
    socklen_t slen = sizeof soerr;
    if (fd < 0) return -1;
    memset(&sa, 0, sizeof sa);
    sa.sin_family = AF_INET;
    sa.sin_port = htons(CDP_PORT);
    sa.sin_addr.s_addr = inet_addr("127.0.0.1");

    /* A blocking connect() against a busy browser never returned, which cost
       whole sessions.  Bound it and treat a timeout as a failed attempt. */
    flags = fcntl(fd, F_GETFL, 0);
    fcntl(fd, F_SETFL, flags | O_NONBLOCK);
    rc = connect(fd, (struct sockaddr *)&sa, sizeof sa);
    if (rc != 0) {
        fd_set wf;
        if (errno != EINPROGRESS) { close(fd); return -1; }
        FD_ZERO(&wf);
        FD_SET(fd, &wf);
        tv.tv_sec = 8;
        tv.tv_usec = 0;
        rc = select(fd + 1, NULL, &wf, NULL, &tv);
        if (rc <= 0) { close(fd); return -1; }
        if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &soerr, &slen) != 0 || soerr != 0) {
            close(fd);
            return -1;
        }
    }
    fcntl(fd, F_SETFL, flags);
    tv.tv_sec = 8;
    tv.tv_usec = 0;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
    return fd;
}

static int write_all(int fd, const void *buf, size_t n) {
    const char *p = buf;
    while (n) {
        ssize_t k = write(fd, p, n);
        if (k <= 0) return -1;
        p += k;
        n -= (size_t)k;
    }
    return 0;
}

static int read_some(int fd, char *buf, int cap, int timeout_s) {
    fd_set rf;
    struct timeval tv;
    FD_ZERO(&rf);
    FD_SET(fd, &rf);
    tv.tv_sec = timeout_s;
    tv.tv_usec = 0;
    int r = select(fd + 1, &rf, NULL, NULL, &tv);
    if (r <= 0) return -1;
    return (int)read(fd, buf, (size_t)cap);
}

static int http_body_length(const char *headers, const char *end, size_t *length) {
    const char *line = strstr(headers, "\r\n");
    int found = 0;
    if (!line) return -1;
    for (line += 2; line < end; ) {
        const char *next = strstr(line, "\r\n");
        if (!next || next > end) return -1;
        if (next - line >= 15 && !strncasecmp(line, "Content-Length:", 15)) {
            const char *value = line + 15;
            char *number_end;
            unsigned long n;
            while (value < next && (*value == ' ' || *value == '\t')) value++;
            if (found || value == next || *value < '0' || *value > '9') return -1;
            errno = 0;
            n = strtoul(value, &number_end, 10);
            while (number_end < next && (*number_end == ' ' || *number_end == '\t')) number_end++;
            if (errno || number_end != next) return -1;
            *length = n;
            found = 1;
        }
        if (next - line >= 18 && !strncasecmp(line, "Transfer-Encoding:", 18)) return -1;
        line = next + 2;
    }
    return found;
}

static int http_get(const char *path, char *out, int cap) {
    int fd = connect_tcp();
    char req[512];
    int total = 0, k = -1;
    if (fd < 0) return -1;
    snprintf(req, sizeof req,
             "GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n"
             "Accept: */*\r\nConnection: close\r\n\r\n", path, CDP_PORT);
    if (write_all(fd, req, strlen(req)) != 0) { close(fd); return -1; }
    char *body = NULL;
    size_t length = 0;
    int framed = 0;
    double started = now_s();
    while (total < cap - 1) {
        k = read_some(fd, out + total, cap - 1 - total, 8);
        if (k <= 0) break;
        total += k;
        out[total] = 0;
        if (!body) {
            char *header_end = strstr(out, "\r\n\r\n");
            if (header_end) {
                body = header_end + 4;
                framed = http_body_length(out, header_end, &length);
                if (framed < 0 || (framed && length > (size_t)(cap - 1 - (body - out)))) {
                    close(fd);
                    return -1;
                }
            }
        }
        if (framed && (size_t)(out + total - body) >= length) break;
    }
    close(fd);
    out[total] = 0;
    if (!body || total < 12 || strncmp(out, "HTTP/1.", 7) != 0 ||
        out[9] != '2' || out[10] != '0' || out[11] != '0') return -1;
    if (framed && (size_t)(out + total - body) != length) return -1;
    if (!framed && (k != 0 || total == cap - 1)) return -1;
    size_t body_bytes = (size_t)(out + total - body);
    memmove(out, body, body_bytes);
    out[body_bytes] = 0;
    note("http_response path=%s body_bytes=%zu framed=%d elapsed_ms=%.3f",
         path, body_bytes, framed, (now_s() - started) * 1000.0);
    return (int)body_bytes;
}

static int jstr(const char *json, const char *key, char *out, int cap) {
    char pat[128];
    const char *p;
    int i = 0;
    snprintf(pat, sizeof pat, "\"%s\":", key);
    p = json;
    while ((p = strstr(p, pat)) != NULL) {
        const char *v = p + strlen(pat);
        while (*v == ' ' || *v == '\t' || *v == '\r' || *v == '\n') v++;
        if (*v != '"') { p = v; continue; }
        v++;
        i = 0;
        while (*v && *v != '"' && i < cap - 1) {
            if (*v == '\\' && v[1]) v++;
            out[i++] = *v++;
        }
        out[i] = 0;
        return i > 0;
    }
    return 0;
}

static int jnum(const char *json, const char *key, double *out) {
    char pat[128];
    const char *p;
    char *end;
    double v;
    snprintf(pat, sizeof pat, "\"%s\":", key);
    p = strstr(json, pat);
    if (!p) return 0;
    p += strlen(pat);
    while (*p == ' ' || *p == '\t') p++;
    v = strtod(p, &end);
    if (end == p) return 0;
    *out = v;
    return 1;
}

static int contains_n(const char *s, size_t n, const char *needle) {
    size_t L = strlen(needle), i;
    if (n < L) return 0;
    for (i = 0; i + L <= n; i++)
        if (memcmp(s + i, needle, L) == 0) return 1;
    return 0;
}

static const char *ws_path(const char *url) {
    const char *p = strstr(url, "://");
    if (!p) return NULL;
    p = strchr(p + 3, '/');
    return p;
}

static unsigned int seed = 0;
static unsigned int rnd(void) {
    seed = seed * 1103515245u + 12345u;
    return seed >> 8;
}

static void b64(const unsigned char *in, char *out) {
    static const char *t = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    int i;
    for (i = 0; i < 4; i++) {
        unsigned a = in[i * 3], b = in[i * 3 + 1], c = in[i * 3 + 2];
        out[i * 4] = t[a >> 2];
        out[i * 4 + 1] = t[((a & 3) << 4) | (b >> 4)];
        out[i * 4 + 2] = t[((b & 15) << 2) | (c >> 6)];
        out[i * 4 + 3] = t[c & 63];
    }
    out[16] = 0;
}

static int ws_connect(const char *url) {
    const char *path = ws_path(url);
    unsigned char raw[16];
    char key[32], req[1024], resp[4096];
    int fd, n, total = 0;
    if (!path) return -1;
    seed = (unsigned int)time(NULL) ^ (unsigned int)getpid();
    for (n = 0; n < 16; n++) raw[n] = (unsigned char)rnd();
    b64(raw, key);
    fd = connect_tcp();
    if (fd < 0) return -1;
    snprintf(req, sizeof req,
             "GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n"
             "Upgrade: websocket\r\nConnection: Upgrade\r\n"
             "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n",
             path, CDP_PORT, key);
    if (write_all(fd, req, strlen(req)) != 0) { close(fd); return -1; }
    while (total < (int)sizeof resp - 1) {
        n = read_some(fd, resp + total, (int)sizeof resp - 1 - total, 8);
        if (n <= 0) break;
        total += n;
        resp[total] = 0;
        if (strstr(resp, "\r\n\r\n")) break;
    }
    resp[total] = 0;
    if (strncmp(resp, "HTTP/1.1 101", 12) != 0) {
        note("ws_status_bad=%.40s", resp[0] ? resp : "(empty)");
        close(fd);
        return -1;
    }
    if (!strcasestr(resp, "Upgrade: websocket") && !strcasestr(resp, "Upgrade:websocket")) {
        note("ws_upgrade_header_missing");
        close(fd);
        return -1;
    }
    {
        char want[29], got[128] = "";
        char *h = strcasestr(resp, "Sec-WebSocket-Accept:");
        ws_accept_key(key, want);
        if (h) {
            char *v = h + strlen("Sec-WebSocket-Accept:");
            int i = 0;
            while (*v == ' ' || *v == '\t') v++;
            while (*v && *v != '\r' && *v != '\n' && i < (int)sizeof got - 1) got[i++] = *v++;
            got[i] = 0;
        }
        if (strcmp(got, want) != 0) {
            note("ws_accept_mismatch got=%s want=%s", got[0] ? got : "(missing)", want);
            close(fd);
            return -1;
        }
        note("ws_accept_ok");
    }
    note("ws_connect_ok_ms=%.1f", (now_s() - g_start) * 1000.0);
    return fd;
}

static int ws_send(int fd, const char *text) {
    size_t n = strlen(text), i;
    unsigned char hdr[16], mask[4];
    int hlen = 2;
    hdr[0] = 0x81;
    if (n < 126) hdr[1] = (unsigned char)(0x80 | n);
    else if (n < 65536) {
        hdr[1] = 0x80 | 126;
        hdr[2] = (unsigned char)(n >> 8);
        hdr[3] = (unsigned char)(n & 255);
        hlen = 4;
    } else {
        hdr[1] = 0x80 | 127;
        for (i = 0; i < 8; i++) hdr[2 + i] = (unsigned char)(n >> (8 * (7 - i)));
        hlen = 10;
    }
    for (i = 0; i < 4; i++) mask[i] = (unsigned char)rnd();
    memcpy(hdr + hlen, mask, 4);
    hlen += 4;
    if (write_all(fd, hdr, (size_t)hlen) != 0) return -1;
    {
        char *p = malloc(n + 1);
        if (!p) return -1;
        for (i = 0; i < n; i++) p[i] = text[i] ^ mask[i % 4];
        p[n] = 0;
        int rc = write_all(fd, p, n);
        free(p);
        if (rc != 0) return -1;
    }
    return 0;
}

static int read_exact(int fd, void *buf, int n, int timeout_s) {
    char *p = buf;
    while (n > 0) {
        int k = read_some(fd, p, n, timeout_s);
        if (k <= 0) return -1;
        p += k;
        n -= k;
    }
    return 0;
}

static int ws_recv_text(int fd, char *out, int cap, int timeout_s) {
    unsigned char h[2];
    unsigned long long len;
    int i, total = 0, fin, op;
    unsigned char mask[4];
    char *payload;
    for (;;) {
        if (read_exact(fd, h, 2, timeout_s) != 0) return -1;
        fin = (h[0] >> 7) & 1;
        op = h[0] & 15;
        len = h[1] & 127;
        if (len == 126) {
            unsigned char e[2];
            if (read_exact(fd, e, 2, timeout_s) != 0) return -1;
            len = ((unsigned long long)e[0] << 8) | e[1];
        } else if (len == 127) {
            unsigned char e[8];
            if (read_exact(fd, e, 8, timeout_s) != 0) return -1;
            len = 0;
            for (i = 0; i < 8; i++) len = (len << 8) | e[i];
        }
        if (h[1] & 128) {
            if (read_exact(fd, mask, 4, timeout_s) != 0) return -1;
        }
        if (len > 4 * 1024 * 1024) return -1;
        payload = malloc((size_t)len + 1);
        if (!payload) return -1;
        if (read_exact(fd, payload, (int)len, timeout_s) != 0) { free(payload); return -1; }
        payload[len] = 0;
        if (h[1] & 128)
            for (i = 0; i < (int)len; i++) payload[i] ^= mask[i % 4];
        if (op == 9) {
            /* pong: reply unmasked with same payload is not allowed; skip */
            free(payload);
            continue;
        }
        if (op == 8) { free(payload); return -1; }
        if (op == 1 || op == 0) {
            int room = cap - 1 - total;
            int take = (int)len < room ? (int)len : room;
            memcpy(out + total, payload, (size_t)take);
            total += take;
            out[total] = 0;
            free(payload);
            if (fin) return total;
            continue;
        }
        free(payload);
    }
}

static int call_method(int fd, int id, const char *method, const char *params,
                       char *out, int cap, int timeout_s) {
    char msg[2048];
    char want[32];
    int tries;
    snprintf(msg, sizeof msg, "{\"id\":%d,\"method\":\"%s\"%s%s%s}",
             id, method, params ? ",\"params\":" : "", params ? params : "",
             params ? "" : "");
    if (ws_send(fd, msg) != 0) return -1;
    snprintf(want, sizeof want, "\"id\":%d", id);
    for (tries = 0; tries < 120; tries++) {
        out[0] = 0;
        if (ws_recv_text(fd, out, cap, timeout_s) < 0) return -1;
        if (strstr(out, want)) return 1;
    }
    return 0;
}

static int unescape_value(const char *reply, char *out, int cap) {
    const char *p = strstr(reply, "\"value\":\"");
    int i = 0;
    if (!p) return 0;
    p += strlen("\"value\":\"");
    while (*p && i < cap - 1) {
        if (*p == '\\' && p[1]) {
            p++;
            if (*p == 'n') out[i++] = '\n';
            else out[i++] = *p;
            p++;
        } else if (*p == '"') break;
        else out[i++] = *p++;
    }
    out[i] = 0;
    return i > 0;
}

static int stat22_of(int pid, char *out, int cap) {
    char path[64], buf[2048];
    FILE *f;
    char *p, *tok;
    int i;
    snprintf(path, sizeof path, "/proc/%d/stat", pid);
    f = fopen(path, "r");
    if (!f) return 0;
    if (!fgets(buf, sizeof buf, f)) { fclose(f); return 0; }
    fclose(f);
    p = strrchr(buf, ')');
    if (!p) return 0;
    p++;
    while (*p == ' ') p++;
    /* token 0 is state (field 3); starttime is field 22 -> token 19 */
    tok = strtok(p, " ");
    for (i = 0; tok && i < 19; i++) tok = strtok(NULL, " ");
    if (!tok) return 0;
    snprintf(out, cap, "%s", tok);
    return 1;
}

int main(int argc, char **argv) {
    char version[16384], list[65536], reply[262144];
    char browser_ws[512], page_ws[512], target_id[256], frame[256], loader[256];
    char page_url[512] = "";
    char nav_url[512] = "";
    char value[8192], ready[64], stat22[64], nonce[128], arm[32];
    int pfd = -1, pid = 0, ok = 1;
    double t_origin = 0, load_end_ms = 0;
    struct timespec ts, ts_rt;
    double fcp_ms = 0.0, fp_ms = 0.0, response_end = 0.0, dom_interactive = 0.0;

    g_start = now_s();
    if (argc < 2) { printf("CDP_BLOCK reason=usage\n"); return 2; }
    snprintf(nonce, sizeof nonce, "%s", argv[1]);
    snprintf(arm, sizeof arm, "%s", argc > 2 ? argv[2] : "before");
snprintf(nav_url, sizeof nav_url, "%s", argc > 3 ? argv[3] : "");
    seed = (unsigned int)time(NULL) ^ (unsigned int)getpid();

    printf("CDP_CLIENT_BEGIN nonce=%s arm=%s\n", nonce, arm);
    {
        int v;
        for (v = 0; v < 90; v++) {
            if (http_get("/json/version", version, sizeof version) >= 0) break;
            {
                struct timespec nap;
                nap.tv_sec = 1;
                nap.tv_nsec = 0;
                nanosleep(&nap, NULL);
            }
        }
        if (v >= 90) {
            printf("CDP_BLOCK reason=version_http_failed\n"); return 3;
        }
        note("version_ready_s=%d", v);
    }
    note("version_head=%.180s", version);
    if (!jstr(version, "webSocketDebuggerUrl", browser_ws, sizeof browser_ws)) {
        printf("CDP_BLOCK reason=version_url_missing\n"); return 3;
    }
    note("browser_ws=%s", browser_ws);
    {
        /* Cheap readiness gate: /json/list is served by the browser process and
           costs the renderer nothing.  It also records the URL progression, so a
           stalled navigation is visible instead of guessed. */
        int w;
        char prev_url[256] = "";
        for (w = 0; w < 90; w++) {
            char probe[16384], u[256] = "", obj[8192];
            if (http_get("/json/list", probe, sizeof probe) >= 0 &&
                jp_first_object_of_type(probe, (int)strlen(probe), "page", obj, sizeof obj) &&
                jp_str(obj, (int)strlen(obj), "url", u, sizeof u)) {
                if (strcmp(u, prev_url) != 0) {
                    note("list_url=%s at=%ds", u, w * 2);
                    snprintf(prev_url, sizeof prev_url, "%s", u);
                }
                if (strstr(u, "official/index.html")) break;
            }
            {
                struct timespec nap;
                nap.tv_sec = 2;
                nap.tv_nsec = 0;
                nanosleep(&nap, NULL);
            }
        }
        note("list_wait_s=%d", w * 2);
    }
    if (http_get("/json/list", list, sizeof list) < 0) {
        printf("CDP_BLOCK reason=list_unreachable\n"); return 3;
    }
    {
        char obj[8192];
        if (!jp_first_object_of_type(list, (int)strlen(list), "page", obj, sizeof obj)) {
            printf("CDP_BLOCK reason=no_page_target\n"); return 3;
        }
        if (!jp_str(obj, (int)strlen(obj), "webSocketDebuggerUrl", page_ws, sizeof page_ws) ||
            !jp_str(obj, (int)strlen(obj), "id", target_id, sizeof target_id)) {
            printf("CDP_BLOCK reason=no_target_id\n"); return 3;
        }
        {
            char cur_url[512] = "";
            if (jp_str(obj, (int)strlen(obj), "url", cur_url, sizeof cur_url))
                note("target_url_at_ws=%s", cur_url);
        }
    }
    note("page_ws=%s target_id=%s", page_ws, target_id);

    pfd = ws_connect(page_ws);
    if (pfd < 0) { printf("CDP_BLOCK reason=page_ws_failed\n"); return 4; }
    if (call_method(pfd, 2, "Page.enable", NULL, reply, sizeof reply, 15) != 1 ||
        call_method(pfd, 3, "Runtime.enable", NULL, reply, sizeof reply, 15) != 1) {
        printf("CDP_BLOCK reason=domain_enable_failed\n"); ok = 0;
    }
    if (ok && call_method(pfd, 4, "Page.getFrameTree", NULL, reply, sizeof reply, 15) != 1) {
        printf("CDP_BLOCK reason=frame_tree_failed\n"); ok = 0;
    }
    if (ok) {
        if (!jstr(reply, "id", frame, sizeof frame)) { ok = 0; note("no main frame id"); }
        if (!jstr(reply, "loaderId", loader, sizeof loader)) { ok = 0; note("no loaderId"); }
    }
    note("frame=%s loader=%s", frame, loader);
    note("frame_tree_head=%.260s", reply);

    if (ok) {
        const char *expr = "{\"expression\":\"JSON.stringify({t:performance.timeOrigin,"
                           "l:(performance.getEntriesByType('navigation')[0]||{}).loadEventEnd||0,"
                           "re:(performance.getEntriesByType('navigation')[0]||{}).responseEnd||0,"
                           "di:(performance.getEntriesByType('navigation')[0]||{}).domInteractive||0,"
                           "n:document.readyState,"
                           "p:((performance.getEntriesByType('paint').filter(function(e){"
                           "return e.name==='first-contentful-paint'})[0]||{}).startTime)||0,"
                           "f:((performance.getEntriesByType('paint').filter(function(e){"
                           "return e.name==='first-paint'})[0]||{}).startTime)||0})\","
                           "\"returnByValue\":true}";
        int attempt = 0, forced = 0;
        ok = 0;
        for (attempt = 0; attempt < 240; attempt++) {
            if (call_method(pfd, 10 + attempt, "Runtime.evaluate", expr, reply,
                            sizeof reply, 20) != 1 ||
                !unescape_value(reply, value, sizeof value)) {
                printf("CDP_BLOCK reason=evaluate_failed\n");
                break;
            }
            (void)forced;
            t_origin = 0;
            load_end_ms = 0;
            ready[0] = 0;
            if (jnum(value, "t", &t_origin) && jnum(value, "l", &load_end_ms) &&
                jstr(value, "n", ready, sizeof ready) && t_origin > 0 &&
                load_end_ms > 0 && strcmp(ready, "complete") == 0 &&
                jnum(value, "p", &fcp_ms) && fcp_ms > 0) {
                jnum(value, "re", &response_end);
                jnum(value, "di", &dom_interactive);
                jnum(value, "f", &fp_ms);
                ok = 1;
                break;
            }
            {
                struct timespec nap;
                nap.tv_sec = 0;
                nap.tv_nsec = 500000000L;
                nanosleep(&nap, NULL);
            }
        }
        note("load_wait_evaluations=%d", attempt + 1);
    }
    if (ok) {
        if (call_method(pfd, 400, "Page.getFrameTree", NULL, reply, sizeof reply, 15) == 1)
            if (!jstr(reply, "url", page_url, sizeof page_url)) page_url[0] = 0;
        note("page_url=%s", page_url);
    }
    note("evaluate_head=%.260s", reply);
    note("value_head=%.180s", value);
    note("time_origin_ms=%.3f load_event_end_ms=%.3f ready=%s", t_origin, load_end_ms, ready);
    if (ok && (t_origin <= 0 || load_end_ms <= 0 || strcmp(ready, "complete") != 0))
        ok = 0;
    /* Select the live renderer after confirmed page paint. */
    if (ok) {
        if (argc > 4 && atoi(argv[4]) > 0) {
            pid = atoi(argv[4]);
            note("renderer_pid_source=argv");
        }
        if (pid <= 0) {
            int bfd = ws_connect(browser_ws);
            char pobj[4096];
            double dpid = 0;
            note("pid_source=browser_ws");
            int pi_rc = -1;
            if (bfd >= 0) pi_rc = call_method(bfd, 1, "SystemInfo.getProcessInfo", NULL,
                                              reply, sizeof reply, 15);
            note("process_info_rc=%d head=%.120s", pi_rc, reply);
            if (bfd >= 0 && pi_rc == 1 &&
                jp_first_object_of_type(reply, (int)strlen(reply), "renderer",
                                        pobj, sizeof pobj) &&
                jp_num(pobj, (int)strlen(pobj), "id", &dpid)) {
                pid = (int)dpid;
            }
            if (bfd >= 0) close(bfd);
            if (pid > 0) note("renderer_pid_source=browser_ws");
        }
        if (pid <= 0) {
            int pids[16], n = renderer_pids(pids, 16);
            note("renderer_count=%d", n);
            if (n <= 0) {
                printf("CDP_BLOCK reason=renderer_role_unconfirmed\n");
                return 5;
            }
            pid = pids[0];
        }
        note("renderer_pid=%d", pid);

    }
    if (ok && pid > 0 && !stat22_of(pid, stat22, sizeof stat22)) {
        ok = 0;
        note("stat22 unreadable");
    }
    if (ok && pid <= 0) snprintf(stat22, sizeof stat22, "%s", "NA");
    close(pfd);

    if (!ok) { printf("CDP_BLOCK reason=completion_not_confirmed\n"); return 6; }
    if (pid <= 0) { printf("CDP_BLOCK reason=renderer_role_unconfirmed\n"); return 5; }

    clock_gettime(CLOCK_MONOTONIC, &ts);
    clock_gettime(CLOCK_REALTIME, &ts_rt);
    {
        long long guest_ms = (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
        char browser_uuid[256];
        const char *pp = strrchr(browser_ws, '/');
        snprintf(browser_uuid, sizeof browser_uuid, "%s", pp ? pp + 1 : "unknown");
        printf("CDP_FACTS nonce=%s browser_uuid=%s target_id=%s pid=%d stat22=%s "
               "frame=%s loader=%s time_origin_ms=%.3f load_event_end_ms=%.3f "
               "ready_state=%s role=renderer arm=%s realtime_ms=%.3f page_url=%s "
               "fcp_ms=%.3f first_paint_ms=%.3f response_end_ms=%.3f dom_interactive_ms=%.3f\n",
               nonce, browser_uuid, target_id, pid, stat22, frame, loader,
               t_origin, load_end_ms, ready, arm,
               (double)ts_rt.tv_sec * 1000.0 + (double)ts_rt.tv_nsec / 1.0e6, page_url,
               fcp_ms, fp_ms, response_end, dom_interactive);
        printf("XK_RENDERER_READY nonce=%s pid=%d starttime=%s role=renderer "
               "frame=%s loader=%s guest_ms=%lld\n",
               nonce, pid, stat22, frame, loader, guest_ms);
    }
    printf("CDP_CLIENT_END status=READY\n");
    return 0;
}
