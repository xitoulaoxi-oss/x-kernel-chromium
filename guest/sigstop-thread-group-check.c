/* Controlled job-control probe: run only in an isolated, disposable guest. */
#define _GNU_SOURCE
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

struct shared { _Atomic unsigned long count[2]; _Atomic int ready; };
static struct shared *s;

static void *worker(void *arg) {
    long n = (long)arg;
    struct timespec t = { .tv_sec = 0, .tv_nsec = 100000000 };
    atomic_fetch_add(&s->ready, 1);
    for (;;) { atomic_fetch_add(&s->count[n], 1); nanosleep(&t, NULL); }
    return NULL;
}

int main(void) {
    setbuf(stdout, NULL);
    s = mmap(NULL, sizeof(*s), PROT_READ | PROT_WRITE,
             MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (s == MAP_FAILED) { perror("mmap"); return 2; }
    pid_t p = fork();
    if (p < 0) { perror("fork"); return 2; }
    if (!p) {
        pthread_t a, b;
        int x = pthread_create(&a, NULL, worker, (void *)0L);
        int y = pthread_create(&b, NULL, worker, (void *)1L);
        if (x || y) { printf("THREAD_GROUP_CREATE_ERROR %d %d\n", x, y); _exit(2); }
        for (;;) pause();
    }
    for (int i = 0; i < 20 && atomic_load(&s->ready) != 2; ++i) sleep(1);
    if (atomic_load(&s->ready) != 2) {
        printf("THREAD_GROUP_INCONCLUSIVE ready=%d\n", atomic_load(&s->ready));
        kill(p, SIGKILL); waitpid(p, NULL, 0); return 2;
    }
    sleep(2);
    unsigned long b0 = s->count[0], b1 = s->count[1];
    int st = kill(p, SIGSTOP);
    sleep(3);
    unsigned long f0 = s->count[0], f1 = s->count[1];
    sleep(3);
    unsigned long g0 = s->count[0], g1 = s->count[1];
    int ct = kill(p, SIGCONT);
    sleep(3);
    unsigned long a0 = s->count[0], a1 = s->count[1];
    printf("THREAD_GROUP before=%lu,%lu frozen1=%lu,%lu frozen2=%lu,%lu after=%lu,%lu stop_rc=%d cont_rc=%d\n",
           b0,b1,f0,f1,g0,g1,a0,a1,st,ct);
    kill(p, SIGKILL); waitpid(p, NULL, 0);
    if (st || ct || !b0 || !b1) { puts("THREAD_GROUP_INCONCLUSIVE"); return 2; }
    if (f0 == g0 && f1 == g1 && a0 > g0 && a1 > g1) {
        puts("THREAD_GROUP_PASS"); return 0;
    }
    puts("THREAD_GROUP_FAIL"); return 1;
}
