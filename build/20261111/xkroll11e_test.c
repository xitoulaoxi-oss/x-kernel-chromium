/*
 * xkroll7_test.c - slice-7 mapcount regression probe.
 *
 * Differences from xkroll6_test.c:
 *  - rollback proof comes from the KERNEL event (child0/child1_present on the
 *    child page table), never from a userland /proc/self/xk-pfn query;
 *  - sparse still queries the ORIGINAL PFN three times;
 *  - adds reuse and rss modes for same-candidate regression.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

#define INJ "/proc/self/xk-inject-fork-fail"
#define EV  "/proc/self/xk-rollback-events"

static int fail = 0;
static void chk(int ok, const char *what) {
    printf("CHK %s %s\n", what, ok ? "PASS" : "FAIL");
    if (!ok) fail = 1;
}
static int read_field(const char *path, const char *key, unsigned long *out) {
    char buf[512]; FILE *f = fopen(path, "r");
    if (!f) return -1;
    while (fgets(buf, sizeof(buf), f)) {
        char *p = strstr(buf, key);
        if (p) { *out = strtoul(p + strlen(key), NULL, 0); fclose(f); return 0; }
    }
    fclose(f); return -2;
}
static void path_pfn(char *buf, size_t n, unsigned long pfn) {
    snprintf(buf, n, "/proc/self/xk-count-%lx", pfn);
}
static void path_va(char *buf, size_t n, unsigned long va) {
    snprintf(buf, n, "/proc/self/xk-pfn-%lx", va);
}
static int count_by_pfn(unsigned long pfn, unsigned long *count) {
    char p[128]; path_pfn(p, sizeof(p), pfn); return read_field(p, "count=", count);
}
static int pfn_by_va(unsigned long va, unsigned long *pfn) {
    char p[128]; path_va(p, sizeof(p), va); return read_field(p, "pfn=", pfn);
}
static int write_inj(const char *text) {
    int fd = open(INJ, O_WRONLY); if (fd < 0) return -1;
    ssize_t n = write(fd, text, strlen(text)); close(fd); return n < 0 ? -1 : 0;
}
static int wait_file(const char *path) {
    for (int i = 0; i < 300; i++) {
        if (access(path, F_OK) == 0) return 0;
        usleep(100000);
    }
    return -1;
}
static unsigned long hexval(const char *line, const char *key) {
    const char *p = strstr(line, key);
    return p ? strtoul(p + strlen(key), NULL, 16) : 0;
}
static unsigned long decval(const char *line, const char *key) {
    const char *p = strstr(line, key);
    return p ? strtoul(p + strlen(key), NULL, 10) : 0;
}

/* Read the last kind=2 (rollback_done) event. */
static int read_rollback_checks(unsigned long *n, unsigned long va[2], int present[2]) {
    char buf[4096]; int found = 0;
    FILE *f = fopen(EV, "r");
    if (!f) return -1;
    while (fgets(buf, sizeof(buf), f)) {
        if (!strstr(buf, "kind=2")) continue;
        found = 1;
        *n = decval(buf, "checks=");
        va[0] = hexval(buf, "child0_va=0x");
        present[0] = (int)decval(buf, "child0_present=");
        va[1] = hexval(buf, "child1_va=0x");
        present[1] = (int)decval(buf, "child1_present=");
    }
    fclose(f);
    return found ? 0 : -2;
}

static int mode_rollback(const char *go) {
    char iso[256], post[256], p[128];
    unsigned long base = 0x60000000UL, n = 0, cva[2] = {0, 0}, pfn = 0, count = 0;
    int cpresent[2] = {-1, -1}, i, rc;
    char *m = mmap((void *)base, 4 * 4096, PROT_READ | PROT_WRITE,
                   MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
    if (m == MAP_FAILED) { perror("mmap"); return 1; }
    for (i = 0; i < 4; i++) m[i * 4096] = (char)i;
    snprintf(iso, sizeof(iso), "%s-iso", go);
    snprintf(post, sizeof(post), "%s-post", go);
    printf("RB7 pid=%d base=%lu\n", getpid(), base);
    fflush(stdout);
    if (write_inj("60000000 60004000 1") < 0) { printf("RB11_ARM_FAIL\n"); return 1; }
    printf("RB11_ARMED\n"); fflush(stdout);
    if (wait_file(iso) != 0) { printf("RB11_ISO_TIMEOUT\n"); return 3; }
    errno = 0;
    pid_t pid = fork();
    if (pid < 0) { printf("RB11_FORK_ERR errno=%d\n", errno); chk(errno == ENOMEM, "enomem"); }
    else if (pid == 0) _exit(0);
    else { int st = 0; waitpid(pid, &st, 0); printf("RB11_FORK_OK status=%d\n", st); chk(0, "fork_must_fail"); }
    write_inj("0 0 0");
    printf("RB11_POST_WAIT\n"); fflush(stdout);
    if (wait_file(post) != 0) { printf("RB11_POST_TIMEOUT\n"); return 3; }
    rc = read_rollback_checks(&n, cva, cpresent);
    printf("RB11_CHECKS rc=%d n=%lu\n", rc, n);
    chk(rc == 0 && n >= 1, "kernel_rollback_event_present");
    for (i = 0; i < (int)n && i < 2; i++) {
        printf("RB11_CHILD i=%d va=0x%lx present_in_child=%d\n", i, cva[i], cpresent[i]);
        chk(cpresent[i] == 0, "installed_child_not_present_in_child_pgtbl");
    }
    for (i = 0; i < 4; i++) {
        path_va(p, sizeof(p), base + i * 4096);
        int r1 = read_field(p, "pfn=", &pfn), r2 = read_field(p, "count=", &count);
        printf("RB11_PARENT off=%d rc=%d,%d pfn=%lu count=%lu\n", i, r1, r2, pfn, count);
        chk(r1 == 0 && r2 == 0 && count == 1, "parent_count_one");
    }
    int st = 0; pid_t c = fork();
    if (c == 0) _exit(0);
    if (c > 0) { waitpid(c, &st, 0); printf("RB11_CONTROL status=%d\n", st);
                 chk(WIFEXITED(st) && WEXITSTATUS(st) == 0, "control_ok"); }
    else chk(0, "control_fork");
    return fail;
}


/* Q: read the real PTE for a VA after unmap, and snapshot the histogram. */
static int read_pte_present(unsigned long va, unsigned long *pfn, int *present) {
    char p[128], buf[512];
    FILE *f;
    path_va(p, sizeof(p), va);
    f = fopen(p, "r");
    *present = -1;
    *pfn = 0;
    if (!f) return -1;
    if (fgets(buf, sizeof(buf), f)) {
        if (strstr(buf, "present=0")) *present = 0;
        else if (strstr(buf, "pfn=")) { *present = 1; *pfn = decval(buf, "pfn="); }
    }
    fclose(f);
    return 0;
}
static void print_histogram(const char *tag) {
    char buf[512];
    FILE *f = fopen("/proc/self/xk-mapcount", "r");
    if (!f) { printf("HIST %s NOFILE\n", tag); return; }
    if (fgets(buf, sizeof(buf), f)) printf("HIST %s %s", tag, buf);
    fclose(f);
}


/* U: PFN/VA scoped trace. trace_va() starts a new session (clears the ring),
   trace_pfns() adds concrete PFNs without clearing, so the whole install ->
   teardown path of a few frames stays in one log. */
static void trace_pfns(const unsigned long *pfns, int n) {
    char buf[256];
    int off = 0, i;
    FILE *f = fopen("/proc/self/xk-trace-pfn", "w");
    if (!f) { printf("TRACE_PFN_OPEN_FAIL\n"); return; }
    for (i = 0; i < n && i < 4; i++)
        off += snprintf(buf + off, sizeof(buf) - (size_t)off, "%lx ", pfns[i]);
    fputs(buf, f);
    fclose(f);
}
static void trace_va(unsigned long start, unsigned long end) {
    FILE *f = fopen("/proc/self/xk-trace-va", "w");
    if (!f) { printf("TRACE_VA_OPEN_FAIL\n"); return; }
    fprintf(f, "%lx %lx\n", start, end);
    fclose(f);
}
static void dump_trace(const char *tag) {
    char buf[512];
    FILE *f = fopen("/proc/self/xk-trace-pfn", "r");
    printf("TRACE_BEGIN %s\n", tag);
    if (f) {
        while (fgets(buf, sizeof(buf), f)) printf("TR %s %s", tag, buf);
        fclose(f);
    }
    printf("TRACE_END %s\n", tag);
}


/* V: the authoritative evidence that OUR mapping was released is the kernel
   trace's sub event (before -> before-1), not the global PFN count, which can
   be raised again by another mapping reusing the just-freed frame. */
static char g_trace[16384];
static void load_trace(void) {
    FILE *f = fopen("/proc/self/xk-trace-pfn", "r");
    size_t n = 0;
    g_trace[0] = 0;
    if (!f) { printf("TRACE_LOAD_FAIL\n"); return; }
    n = fread(g_trace, 1, sizeof(g_trace) - 1, f);
    g_trace[n] = 0;
    fclose(f);
}
static int sub_evidence(unsigned long pfn, int *nsub, unsigned long *pb, unsigned long *pa) {
    char *p = g_trace;
    *nsub = 0; *pb = 0; *pa = 0;
    while (*p) {
        char line[256], *e = strchr(p, '\n'), *q, *b, *a;
        size_t L;
        unsigned long v;
        if (!e) e = p + strlen(p);
        L = (size_t)(e - p); if (L > 255) L = 255;
        memcpy(line, p, L); line[L] = 0;
        q = strstr(line, "pfn=");
        v = q ? strtoul(q + 4, NULL, 10) : 0;
        if (q && v == pfn && (strstr(line, "path=3 ") || strstr(line, "path=2 "))) {
            b = strstr(line, "before="); a = strstr(line, "after=");
            if (b && a) {
                *nsub += 1;
                *pb = strtoul(b + 7, NULL, 10);
                *pa = strtoul(a + 6, NULL, 10);
            }
        }
        if (!*e) break;
        p = e + 1;
    }
    return *nsub == 1 && *pa == (*pb > 0 ? *pb - 1 : 0);
}

static int mode_sparse(void) {
    size_t len = 8 * 4096;
    char *p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    unsigned long hole[2], kept[2], hb[2], h1[2], h2[2], kb[2], k1[2], k2[2];
    int i, rc;
    if (p == MAP_FAILED) { perror("mmap"); return 1; }
    print_histogram("sparse_before");
    for (i = 0; i < 4; i++) p[i * 4096] = (char)i;
    for (i = 0; i < 2; i++) {
        if (pfn_by_va((unsigned long)(p + i * 4096), &kept[i]) != 0 ||
            pfn_by_va((unsigned long)(p + (2 + i) * 4096), &hole[i]) != 0) {
            chk(0, "sparse_pfn_read"); return 1;
        }
        rc = count_by_pfn(hole[i], &hb[i]); chk(rc == 0 && hb[i] == 1, "hole_before_one");
        rc = count_by_pfn(kept[i], &kb[i]); chk(rc == 0 && kb[i] == 1, "kept_before_one");
    }
    chk(munmap(p + 2 * 4096, 4 * 4096) == 0, "munmap1");
    load_trace();
    for (i = 0; i < 2; i++) {
        rc = count_by_pfn(hole[i], &h1[i]);
        { unsigned long pb=0, pa=0; int ns=0, ok; ok = sub_evidence(hole[i], &ns, &pb, &pa);
          printf("SP11_SUB i=%d stage=first pfn=%lu sub_before=%lu sub_after=%lu confirmed=%d nsub=%d\n", i, hole[i], pb, pa, ok, ns);
          chk(ok, "hole_sub_confirmed_first"); }
        rc = count_by_pfn(kept[i], &k1[i]); chk(rc == 0 && k1[i] == 1, "kept_after_first_one");
        printf("SP11_AFTER1 hole=%lu:%lu kept=%lu:%lu\n", hole[i], h1[i], kept[i], k1[i]);
    }
    chk(munmap(p + 2 * 4096, 4 * 4096) == 0, "munmap2");
    load_trace();
    for (i = 0; i < 2; i++) {
        rc = count_by_pfn(hole[i], &h2[i]);
        { unsigned long pb=0, pa=0; int ns=0, ok; ok = sub_evidence(hole[i], &ns, &pb, &pa);
          printf("SP11_SUB i=%d stage=second pfn=%lu sub_before=%lu sub_after=%lu confirmed=%d nsub=%d\n", i, hole[i], pb, pa, ok, ns);
          chk(ok, "hole_sub_confirmed_second"); }
        rc = count_by_pfn(kept[i], &k2[i]); chk(rc == 0 && k2[i] == 1, "kept_after_second_one");
        printf("SP11_AFTER2 hole=%lu:%lu kept=%lu:%lu\n", hole[i], h2[i], kept[i], k2[i]);
    }
    for (i = 0; i < 2; i++) {
        unsigned long va = (unsigned long)(p + (2 + i) * 4096);
        unsigned long pte_pfn = 0;
        int present = -1, prc = read_pte_present(va, &pte_pfn, &present);
        printf("SP11_PTE i=%d va=0x%lx rc=%d present=%d pte_pfn=%lu count=%lu\n",
               i, va, prc, present, pte_pfn, h2[i]);
    }
    print_histogram("sparse_after");
    dump_trace("sparse_complete");
    printf("SP11_DONE fail=%d\n", fail);
    return fail;
}

static int mode_shared(void) {
    size_t len = 8 * 4096;
    char *p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    unsigned long pfns[8], c = 0;
    int i, st = 0, rc;
    pid_t pid;
    if (p == MAP_FAILED) { perror("mmap"); return 1; }
    for (i = 0; i < 8; i++) p[i * 4096] = (char)i;
    for (i = 0; i < 8; i++)
        if (pfn_by_va((unsigned long)(p + i * 4096), &pfns[i]) != 0) { chk(0, "shared_pfn_read"); return 1; }
    pid = fork();
    if (pid == 0) { sleep(2); _exit(0); }
    rc = count_by_pfn(pfns[0], &c); printf("SH11_TWO rc=%d count=%lu\n", rc, c); chk(rc == 0 && c == 2, "shared_two");
    waitpid(pid, &st, 0);
    rc = count_by_pfn(pfns[0], &c); printf("SH11_ONE rc=%d count=%lu\n", rc, c); chk(rc == 0 && c == 1, "shared_one");
    munmap(p, len);
    rc = count_by_pfn(pfns[0], &c); printf("SH11_ZERO rc=%d count=%lu\n", rc, c); chk(rc == 0 && c == 0, "shared_zero");
    return fail;
}

static int mode_reuse(void) {
    size_t len = 8 * 4096;
    char *p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    unsigned long old[8], before[8], c = 0, seen = 0;
    int i, rc, hit = 0, iter;
    if (p == MAP_FAILED) { perror("mmap"); return 1; }
    for (i = 0; i < 8; i++) p[i * 4096] = (char)i;
    for (i = 0; i < 8; i++)
        if (pfn_by_va((unsigned long)(p + i * 4096), &old[i]) != 0) { chk(0, "reuse_pfn_read"); return 1; }
    for (i = 0; i < 8; i++) {
        rc = count_by_pfn(old[i], &before[i]);
        printf("RE11_BEFORE i=%d pfn=%lu rc=%d count=%lu\n", i, old[i], rc, before[i]);
        chk(rc == 0, "before_readable");
    }
    munmap(p, len);
    load_trace();
    for (i = 0; i < 8; i++) {
        unsigned long expected = before[i] > 0 ? before[i] - 1 : 0;
        rc = count_by_pfn(old[i], &c);
        printf("RE11_FREE i=%d pfn=%lu before=%lu after=%lu expected=%lu rc=%d\n",
               i, old[i], before[i], c, expected, rc);
        { unsigned long pb=0, pa=0; int ns=0, ok; ok = sub_evidence(old[i], &ns, &pb, &pa);
          printf("RE11_SUB i=%d pfn=%lu sub_before=%lu sub_after=%lu confirmed=%d nsub=%d\n", i, old[i], pb, pa, ok, ns);
          chk(ok, "freed_sub_confirmed"); }
    }
    for (i = 0; i < 8; i++) {
        unsigned long va = (unsigned long)(p + i * 4096);
        unsigned long pte_pfn = 0;
        int present = -1, prc = read_pte_present(va, &pte_pfn, &present);
        printf("RE11_PTE i=%d va=0x%lx rc=%d present=%d pte_pfn=%lu\n",
               i, va, prc, present, pte_pfn);
    }
    for (iter = 1; iter <= 60 && !hit; iter++) {
        char *q = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (q == MAP_FAILED) { perror("mmap2"); return 1; }
        for (i = 0; i < 8; i++) q[i * 4096] = (char)i;
        for (i = 0; i < 8 && !hit; i++) {
            if (pfn_by_va((unsigned long)(q + i * 4096), &seen) != 0) continue;
            for (int j = 0; j < 8; j++) if (seen == old[j]) {
                rc = count_by_pfn(seen, &c);
                printf("RE11_HIT iter=%d pfn=%lu rc=%d count=%lu\n", iter, seen, rc, c);
                chk(rc == 0 && c == 1, "reused_count_one"); hit = 1; break;
            }
        }
        munmap(q, len);
    }
    dump_trace("reuse_complete");
    printf("RE11_RESULT hit=%d iterations=%d\n", hit, iter - 1);
    return fail;
}

static int mode_rss(void) {
    size_t len = 8 * 4096;
    unsigned long before = 0, touched = 0, after = 0;
    char line[256];
    FILE *f = fopen("/proc/self/status", "r");
    if (f) {
        while (fgets(line, sizeof(line), f)) if (!strncmp(line, "VmRSS:", 6)) {
            before = strtoul(line + 6, NULL, 10); break;
        }
        fclose(f);
    }
    char *p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) { perror("mmap"); return 1; }
    for (int i = 0; i < 8; i++) p[i * 4096] = (char)i;
    f = fopen("/proc/self/status", "r");
    if (f) {
        while (fgets(line, sizeof(line), f)) if (!strncmp(line, "VmRSS:", 6)) {
            touched = strtoul(line + 6, NULL, 10); break;
        }
        fclose(f);
    }
    munmap(p, len);
    f = fopen("/proc/self/status", "r");
    if (f) {
        while (fgets(line, sizeof(line), f)) if (!strncmp(line, "VmRSS:", 6)) {
            after = strtoul(line + 6, NULL, 10); break;
        }
        fclose(f);
    }
    printf("RS11_VMRSS before=%lu touched=%lu after=%lu\n", before, touched, after);
    chk(touched >= before, "rss_grew_on_touch");
    chk(after <= touched, "rss_shrank_on_release");
    return fail;
}


/* L: second process maps the SAME VA while the target is armed, then forks. */
static int mode_peer(const char *base_txt, int pages) {
    unsigned long base = strtoul(base_txt, NULL, 0);
    size_t len = (size_t)4096 * (size_t)pages;
    int i, st = 0;
    char p[128];
    unsigned long pfn = 0, count = 0;
    char *m = mmap((void *)base, len, PROT_READ | PROT_WRITE,
                   MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
    printf("PEER pid=%d base=0x%lx pages=%d map=%s\n", getpid(), base, pages,
           m == MAP_FAILED ? "FAILED" : "OK");
    fflush(stdout);
    if (m == MAP_FAILED || (unsigned long)m != base) {
        chk(0, "peer_fixed_va");
        return 1;
    }
    for (i = 0; i < pages; i++) m[i * 4096] = (char)(i + 1);
    for (i = 0; i < pages; i++) {
        path_va(p, sizeof(p), base + (unsigned long)i * 4096);
        int r1 = read_field(p, "pfn=", &pfn);
        int r2 = read_field(p, "count=", &count);
        printf("PEER_PARENT off=%d rc=%d,%d pfn=%lu count=%lu\n",
               i, r1, r2, pfn, count);
        chk(r1 == 0 && r2 == 0 && count == 1, "peer_parent_count_one");
    }
    errno = 0;
    pid_t c = fork();
    if (c == 0) _exit(0);
    printf("PEER_FORK pid=%d errno=%d\n", (int)c, errno);
    chk(c > 0, "peer_fork_ok");
    if (c > 0) {
        waitpid(c, &st, 0);
        printf("PEER_FORK_STATUS status=%d\n", st);
        chk(WIFEXITED(st) && WEXITSTATUS(st) == 0, "peer_fork_clean_exit");
    }
    munmap(m, len);
    printf("PEER_DONE fail=%d\n", fail);
    return fail;
}

int main(int argc, char **argv) {
    if (argc < 2) { fprintf(stderr, "usage: %s rollback|sparse|shared|reuse|rss|peer <go>\n", argv[0]); return 2; }
    const char *m = argv[1];
    if (!strcmp(m, "rollback")) return mode_rollback(argc > 2 ? argv[2] : "/tmp/xk-go-rb11");
    if (!strcmp(m, "sparse")) return mode_sparse();
    if (!strcmp(m, "shared")) return mode_shared();
    if (!strcmp(m, "reuse")) return mode_reuse();
    if (!strcmp(m, "rss")) return mode_rss();
    if (!strcmp(m, "peer")) return mode_peer(
        argc > 2 ? argv[2] : "1610612736", argc > 3 ? atoi(argv[3]) : 4);
    fprintf(stderr, "unknown mode %s\n", m);
    return 2;
}
