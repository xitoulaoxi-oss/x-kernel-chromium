/* Task book 09 / Y: shared-page PSS split on a trace-OFF candidate.
 * The VA-scoped node keeps fork's COW noise out of the 32/16/32 KiB check.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/wait.h>

static int fail = 0;
static void chk(int ok, const char *id) {
    printf("CHK %s %s\n", id, ok ? "PASS" : "FAIL");
    if (!ok) fail++;
}

struct roll { long rss, pss, shared, private, missing; };

static int read_region(unsigned long start, unsigned long end, struct roll *o) {
    char path[256], line[256];
    FILE *f;
    int rc = -2;
    snprintf(path, sizeof path, "/proc/self/xk-pss-region-%lx-%lx", start, end);
    f = fopen(path, "r");
    if (!f) { printf("REGION_OPEN_FAIL %s errno=%d\n", path, errno); return -1; }
    if (fgets(line, sizeof line, f)) {
        if (sscanf(line, "rss_kb=%ld pss_kb=%ld shared_kb=%ld private_kb=%ld count_missing=%ld",
                   &o->rss, &o->pss, &o->shared, &o->private, &o->missing) == 5) rc = 0;
    }
    fclose(f);
    return rc;
}

static int read_rollup(struct roll *o) {
    char line[256];
    FILE *f = fopen("/proc/self/smaps_rollup", "r");
    int seen = 0;
    if (!f) { printf("ROLLUP_OPEN_FAIL errno=%d\n", errno); return -1; }
    while (fgets(line, sizeof line, f)) {
        if (sscanf(line, "Rss: %ld kB", &o->rss) == 1) seen |= 1;
        if (sscanf(line, "Pss: %ld kB", &o->pss) == 1) seen |= 2;
        if (sscanf(line, "Shared_Clean: %ld kB", &o->shared) == 1) seen |= 4;
        if (sscanf(line, "Private_Clean: %ld kB", &o->private) == 1) seen |= 8;
        if (sscanf(line, "XkCountMissing: %ld pages", &o->missing) == 1) seen |= 16;
    }
    fclose(f);
    return seen == 31 ? 0 : -2;
}

static int read_trace_state(void) {
    char line[128];
    FILE *f = fopen("/proc/self/xk-trace-on", "r");
    int v = -1;
    if (!f) { printf("TRACE_NODE_OPEN_FAIL\n"); return -1; }
    if (fgets(line, sizeof line, f)) sscanf(line, "trace_enabled=%d", &v);
    fclose(f);
    printf("PSS12_TRACE_STATE value=%d\n", v);
    return v;
}

static void show(const char *stage, unsigned long start, unsigned long end,
                 int rc, const struct roll *r) {
    printf("PSS12_STAGE stage=%s rc=%d rss_kb=%ld pss_kb=%ld shared_kb=%ld private_kb=%ld missing=%ld va=0x%lx-0x%lx\n",
           stage, rc, r->rss, r->pss, r->shared, r->private, r->missing, start, end);
}

static int mode_pss(void) {
    size_t len = 8 * 4096;
    char *p;
    unsigned long start, end;
    struct roll r;
    struct roll full;
    int rc, c2p[2], p2c[2], st = 0, i;
    pid_t pid;
    char z = 0;

    chk(read_trace_state() == 0, "trace_default_off");
    rc = read_rollup(&full);
    printf("PSS12_ROLLUP_BASE rc=%d rss_kb=%ld pss_kb=%ld shared_kb=%ld private_kb=%ld missing=%ld\n",
           rc, full.rss, full.pss, full.shared, full.private, full.missing);
    chk(rc == 0, "smaps_rollup_readable");

    p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) { printf("MMAP_FAIL errno=%d\n", errno); return 1; }
    start = (unsigned long)p;
    end = start + len;
    for (i = 0; i < 8; i++) p[i * 4096] = (char)i;

    rc = read_region(start, end, &r);
    show("exclusive", start, end, rc, &r);
    chk(rc == 0 && r.rss == 32 && r.pss == 32 && r.shared == 0 && r.private == 32 && r.missing == 0,
        "exclusive_rss32_pss32");

    if (pipe(c2p) || pipe(p2c)) { printf("PIPE_FAIL\n"); return 1; }
    pid = fork();
    if (pid == 0) {
        volatile char c = p[0];
        struct roll b;
        close(c2p[0]); close(p2c[1]);
        (void)c;
        rc = read_region(start, end, &b);
        printf("PSS12_CHILD region_rc=%d rss_kb=%ld pss_kb=%ld shared_kb=%ld private_kb=%ld missing=%ld\n",
               rc, b.rss, b.pss, b.shared, b.private, b.missing);
        if (write(c2p[1], "x", 1) != 1) _exit(2);
        if (read(p2c[0], &z, 1) != 1) _exit(3);
        _exit(0);
    }
    close(c2p[1]); close(p2c[0]);
    if (read(c2p[0], &z, 1) != 1) { printf("SYNC_FAIL\n"); return 1; }

    rc = read_region(start, end, &r);
    show("shared_two", start, end, rc, &r);
    chk(rc == 0 && r.rss == 32 && r.pss == 16 && r.shared == 32 && r.private == 0 && r.missing == 0,
        "shared_rss32_pss16");

    if (write(p2c[1], "x", 1) != 1) { printf("RELEASE_FAIL\n"); return 1; }
    waitpid(pid, &st, 0);
    printf("PSS12_CHILD_EXIT status=%d\n", st);

    rc = read_region(start, end, &r);
    show("after_child_exit", start, end, rc, &r);
    chk(rc == 0 && r.rss == 32 && r.pss == 32 && r.shared == 0 && r.private == 32 && r.missing == 0,
        "after_exit_pss32");

    munmap(p, len);
    rc = read_region(start, end, &r);
    show("after_unmap", start, end, rc, &r);
    chk(rc == 0 && r.rss == 0 && r.pss == 0, "after_unmap_zero");

    rc = read_rollup(&full);
    printf("PSS12_ROLLUP_FINAL rc=%d rss_kb=%ld pss_kb=%ld missing=%ld\n",
           rc, full.rss, full.pss, full.missing);
    chk(full.missing == 0, "no_count_missing_in_rollup");
    printf("PSS12_DONE fail=%d\n", fail);
    return fail;
}

int main(int argc, char **argv) {
    if (argc > 1 && strcmp(argv[1], "pss") == 0) return mode_pss();
    printf("usage: %s pss\n", argv[0]);
    return 2;
}
