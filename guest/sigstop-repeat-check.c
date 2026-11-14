/* Bounded stop/continue ordering probe; run only in a disposable guest. */
#define _GNU_SOURCE
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

struct shared { _Atomic unsigned long count; _Atomic int ready; };

int main(void) {
    setbuf(stdout, NULL);
    struct shared *s = mmap(NULL, sizeof(*s), PROT_READ | PROT_WRITE,
                            MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (s == MAP_FAILED) { perror("mmap"); return 2; }
    pid_t p = fork();
    if (p < 0) { perror("fork"); return 2; }
    if (!p) {
        sigset_t mask;
        sigemptyset(&mask); sigaddset(&mask, SIGCONT);
        if (sigprocmask(SIG_BLOCK, &mask, NULL)) _exit(2);
        s->ready = 1;
        struct timespec t = { .tv_sec = 0, .tv_nsec = 100000000 };
        for (;;) { s->count++; nanosleep(&t, NULL); }
    }
    for (int i = 0; i < 20 && !s->ready; ++i) sleep(1);
    if (!s->ready) { puts("REPEAT INCONCLUSIVE not ready"); kill(p, SIGKILL); return 2; }
    sleep(2);
    int a = kill(p, SIGSTOP), b = kill(p, SIGSTOP);
    sleep(2); unsigned long f1 = s->count;
    sleep(2); unsigned long f2 = s->count;
    int c = kill(p, SIGCONT), d = kill(p, SIGCONT);
    sleep(2); unsigned long r1 = s->count;
    int e = kill(p, SIGSTOP), f = kill(p, SIGCONT);
    sleep(2); unsigned long r2 = s->count;
    int g = kill(p, SIGSTOP);
    sleep(2); unsigned long f3 = s->count;
    sleep(2); unsigned long f4 = s->count;
    int h = kill(p, SIGCONT);
    sleep(2); unsigned long r3 = s->count;
    int k = kill(p, SIGKILL), reaped = 0, status = 0;
    for (int i = 0; i < 8; ++i) {
        if (waitpid(p, &status, WNOHANG) == p) { reaped = 1; break; }
        sleep(1);
    }
    int pass = !(a||b||c||d||e||f||g||h||k) && f1 == f2 && r1 > f2 &&
               r2 > r1 && f3 == f4 && r3 > f4 && reaped && WIFSIGNALED(status);
    printf("REPEAT %s first=%lu,%lu resumed=%lu immediate=%lu second=%lu,%lu resumed2=%lu rc=%d%d%d%d%d%d%d%d%d reaped=%d\n",
           pass ? "PASS" : "FAIL", f1,f2,r1,r2,f3,f4,r3,a,b,c,d,e,f,g,h,k,reaped);
    return pass ? 0 : 1;
}
