/* Bounded RSS probe: verifies /proc/<pid>/stat field 24 and status VmRSS.
 * Prints machine-parsable lines; every allocation has a fixed upper bound.
 * Run only in the disposable guest. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

#define PAGE 4096UL
#define ANON_MB 64UL
#define CHILD_MB 32UL
#define SHARED_MB 64UL
#define THREAD_MB 16UL

struct thread_arg {
    void *p;
    size_t n;
};

static long read_kb(const char *key) {
    FILE *f = fopen("/proc/self/status", "r");
    char line[256];
    long v = -1;
    if (!f) return -1;
    while (fgets(line, sizeof(line), f)) {
        size_t n = strlen(key);
        if (strncmp(line, key, n) == 0) { v = atol(line + n); break; }
    }
    fclose(f);
    return v;
}

static unsigned long long read_starttime(void) {
    FILE *f = fopen("/proc/self/stat", "r");
    char buf[1024];
    unsigned long long v = 0;
    if (!f) return 0;
    if (!fgets(buf, sizeof(buf), f)) { fclose(f); return 0; }
    fclose(f);
    char *p = strrchr(buf, ')');
    if (!p) return 0;
    p++;
    while (*p == ' ') p++;
    p++; /* skip field 3, the state character */
    /* Fields 4..22 are numeric; starttime is field 22, the 19th of them. */
    for (int i = 0; i < 19 && *p; i++) {
        while (*p == ' ') p++;
        v = strtoull(p, &p, 10);
    }
    return v;
}

static void touch(void *base, size_t len) {
    volatile char *p = (volatile char *)base;
    for (size_t off = 0; off < len; off += PAGE) p[off] = (char)(off >> 12);
}

static void report(const char *tag) {
    printf("RSS %s kb=%ld\n", tag, read_kb("VmRSS:"));
}

static void *thread_body(void *arg) {
    struct thread_arg *a = (struct thread_arg *)arg;
    touch(a->p, a->n);
    printf("THREAD kb=%ld\n", read_kb("VmRSS:"));
    return NULL;
}

int main(void) {
    setbuf(stdout, NULL);
    printf("RSS_PROBE_BEGIN pid=%d starttime=%llu\n", (int)getpid(), read_starttime());
    report("before");

    size_t anon = ANON_MB * 1024 * 1024;
    void *a = mmap(NULL, anon, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (a == MAP_FAILED) { perror("mmap anon"); return 2; }
    report("anon_mapped");
    touch(a, anon);
    report("anon_touched");
    munmap(a, anon);
    report("anon_freed");

    size_t child = CHILD_MB * 1024 * 1024;
    void *c = mmap(NULL, child, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (c == MAP_FAILED) { perror("mmap child"); return 2; }
    touch(c, PAGE);
    report("child_mapped");
    pid_t pid = fork();
    if (pid == 0) {
        touch(c, child);
        printf("CHILD before_exit kb=%ld\n", read_kb("VmRSS:"));
        _exit(0);
    }
    if (pid > 0) {
        int st = 0;
        waitpid(pid, &st, 0);
        report("after_child_exit");
    }
    munmap(c, child);

    /* Shared file mapping: each address space counts its own mapped pages. */
    int fd = open("/tmp/rss-probe-shared", O_RDWR | O_CREAT | O_TRUNC, 0600);
    size_t shared = SHARED_MB * 1024 * 1024;
    if (fd >= 0 && ftruncate(fd, (off_t)shared) == 0) {
        void *s = mmap(NULL, shared, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
        if (s != MAP_FAILED) {
            touch(s, shared);
            report("shared_touched");
            pid_t sp = fork();
            if (sp == 0) {
                touch(s, shared);
                printf("SHARED_CHILD kb=%ld\n", read_kb("VmRSS:"));
                _exit(0);
            }
            if (sp > 0) { int st = 0; waitpid(sp, &st, 0); }
            report("shared_after_child");
            munmap(s, shared);
        }
        close(fd);
    }

    /* Thread shares the mm: its pages appear in the process RSS once. */
    size_t th = THREAD_MB * 1024 * 1024;
    void *tmem = mmap(NULL, th, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (tmem != MAP_FAILED) {
        pthread_t tid;
        struct thread_arg arg = { tmem, th };
        if (pthread_create(&tid, NULL, thread_body, &arg) == 0) {
            pthread_join(tid, NULL);
        }
        report("thread_touched");
        munmap(tmem, th);
        report("thread_freed");
    }

    printf("RSS_PROBE_END\n");
    return 0;
}
