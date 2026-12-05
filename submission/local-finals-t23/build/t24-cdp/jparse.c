#include "jparse.h"

#include <ctype.h>
#include <stdlib.h>
#include <string.h>

static int ws(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\n'; }

static const char *skip_ws(const char *p, const char *end) {
    while (p < end && ws(*p)) p++;
    return p;
}

/* Copy a JSON string starting at the opening quote; decodes \" and \\ only. */
static int read_string(const char **pp, const char *end, char *out, int cap) {
    const char *p = *pp;
    int i = 0;
    if (p >= end || *p != '"') return 0;
    p++;
    while (p < end && *p != '"') {
        if (*p == '\\' && p + 1 < end) p++;
        if (i < cap - 1) out[i++] = *p;
        p++;
    }
    if (p >= end) return 0;
    out[i] = 0;
    *pp = p + 1;
    return 1;
}

int jp_str(const char *json, int len, const char *key, char *out, int cap) {
    const char *p = json, *end = json + len;
    char k[128];
    while (p < end) {
        const char *q = p;
        if (*q != '"') { p++; continue; }
        if (!read_string(&q, end, k, sizeof k)) return 0;
        q = skip_ws(q, end);
        if (q >= end || *q != ':') { p++; continue; }
        if (strcmp(k, key) != 0) { p = q + 1; continue; }
        q = skip_ws(q + 1, end);
        if (q < end && *q == '"') return read_string(&q, end, out, cap);
        /* Non-string values are copied token-wise so callers can branch. */
        {
            int i = 0;
            while (q < end && *q != ',' && *q != '}' && !ws(*q)) {
                if (i < cap - 1) out[i++] = *q;
                q++;
            }
            out[i] = 0;
            return i > 0;
        }
    }
    return 0;
}

int jp_num(const char *json, int len, const char *key, double *out) {
    char buf[64];
    char *endp;
    double v;
    if (!jp_str(json, len, key, buf, sizeof buf)) return 0;
    v = strtod(buf, &endp);
    if (endp == buf) return 0;
    *out = v;
    return 1;
}

/* Iterate top-level objects of an array, returning their spans. */
static int next_object(const char **pp, const char *end, const char **start,
                       const char **stop) {
    const char *p = *pp;
    int depth = 0, in_str = 0, esc = 0;
    while (p < end && *p != '{') {
        if (*p == '"') {          /* skip strings outside objects */
            p++;
            while (p < end && *p != '"') { if (*p == '\\') p++; p++; }
        }
        p++;
    }
    if (p >= end) return 0;
    *start = p;
    for (; p < end; p++) {
        char c = *p;
        if (in_str) {
            if (esc) esc = 0;
            else if (c == '\\') esc = 1;
            else if (c == '"') in_str = 0;
            continue;
        }
        if (c == '"') { in_str = 1; continue; }
        if (c == '{') depth++;
        else if (c == '}') {
            depth--;
            if (depth == 0) {
                *stop = p + 1;
                *pp = p + 1;
                return 1;
            }
        }
    }
    return 0;
}

static int copy_obj(const char *s, const char *e, char *obj, int cap) {
    int n = (int)(e - s);
    if (n >= cap) n = cap - 1;
    memcpy(obj, s, (size_t)n);
    obj[n] = 0;
    return n;
}

int jp_first_object_of_type(const char *json, int len, const char *want,
                            char *obj, int cap) {
    const char *end = json + len, *s, *e;
    char t[64];
    /* Objects of interest can be nested (CDP wraps processInfo in a result
       object), so try every opening brace, not only top-level array elements. */
    for (s = json; s < end; s++) {
        const char *q;
        if (*s != '{') continue;
        q = s;
        if (!next_object(&q, end, &s, &e)) continue;
        if (jp_str(s, (int)(e - s), "type", t, sizeof t) && strcmp(t, want) == 0) {
            copy_obj(s, e, obj, cap);
            return 1;
        }
        s = s;  /* continue from this brace; next iteration advances one char */
    }
    return 0;
}

int jp_object_by_id(const char *json, int len, const char *want,
                    char *obj, int cap) {
    const char *p = json, *end = json + len, *s, *e;
    char id[128];
    while (next_object(&p, end, &s, &e)) {
        if (jp_str(s, (int)(e - s), "id", id, sizeof id) && strcmp(id, want) == 0) {
            copy_obj(s, e, obj, cap);
            return 1;
        }
    }
    return 0;
}
