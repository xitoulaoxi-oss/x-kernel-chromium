/* Bounded SIGSTOP regression. Run only in a disposable guest or test host. */
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

struct shared { _Atomic unsigned long count[2]; _Atomic int tid[2]; };
static struct shared *s;

static void *worker(void *arg) {
    long n = (long)arg;
    struct timespec t = { .tv_sec = 0, .tv_nsec = 100000000 };
    atomic_store(&s->tid[n], (int)syscall(SYS_gettid));
    for (;;) {
        atomic_fetch_add_explicit(&s->count[n], 1, memory_order_relaxed);
        if (n == 1) nanosleep(&t, NULL);
    }
    return NULL;
}

static int wait_dead(pid_t p) {
    int status;
    for (int i = 0; i < 8; ++i) {
        pid_t result = waitpid(p, &status, WNOHANG);
        if (result == p) return WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL;
        if (result < 0) return 0;
        sleep(1);
    }
    return 0;
}

static int run_case(const char *name, int thread_directed, int kill_stopped) {
    s = mmap(NULL, sizeof(*s), PROT_READ | PROT_WRITE,
             MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    if (s == MAP_FAILED) { perror("mmap"); return 2; }
    pid_t p = fork();
    if (p < 0) { perror("fork"); return 2; }
    if (!p) {
        pthread_t a, b;
        int x = pthread_create(&a, NULL, worker, (void *)0L);
        int y = pthread_create(&b, NULL, worker, (void *)1L);
        if (x || y) _exit(2);
        for (;;) pause();
    }
    for (int i = 0; i < 20 && (!s->tid[0] || !s->tid[1]); ++i) sleep(1);
    if (!s->tid[0] || !s->tid[1]) {
        printf("%s INCONCLUSIVE workers not ready\n", name);
        kill(p, SIGKILL); wait_dead(p); return 2;
    }
    sleep(1);
    unsigned long before0 = s->count[0], before1 = s->count[1];
    int stop_rc = thread_directed ? (int)syscall(SYS_tgkill, p, s->tid[0], SIGSTOP) : kill(p, SIGSTOP);
    sleep(2);
    unsigned long frozen0 = s->count[0], frozen1 = s->count[1];
    sleep(2);
    unsigned long held0 = s->count[0], held1 = s->count[1];
    int signal_rc = kill(p, kill_stopped ? SIGKILL : SIGCONT);
    if (!kill_stopped) sleep(2);
    unsigned long after0 = s->count[0], after1 = s->count[1];
    if (!kill_stopped) kill(p, SIGKILL);
    int killed = wait_dead(p);
    int held = frozen0 == held0 && frozen1 == held1;
    int resumed = after0 > held0 && after1 > held1;
    int pass = !stop_rc && !signal_rc && before0 && before1 && held && killed && (kill_stopped || resumed);
    printf("%s %s before=%lu,%lu frozen=%lu,%lu held=%lu,%lu after=%lu,%lu stop_rc=%d signal_rc=%d reaped_sigkill=%d\n",
           name, pass ? "PASS" : "FAIL", before0,before1,frozen0,frozen1,held0,held1,
           after0,after1,stop_rc,signal_rc,killed);
    munmap(s, sizeof(*s));
    return pass ? 0 : 1;
}

int main(void) {
    setbuf(stdout, NULL);
    int a = run_case("PROCESS_STOP_CONT", 0, 0);
    int b = run_case("THREAD_STOP_CONT", 1, 0);
    int c = run_case("STOP_KILL", 0, 1);
    return a || b || c;
}
