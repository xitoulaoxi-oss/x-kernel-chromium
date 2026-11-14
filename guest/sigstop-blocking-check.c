/* Check a stopped interruptible pipe read, in a disposable test environment. */
#define _GNU_SOURCE
#include <errno.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

struct shared { _Atomic int stage; _Atomic int result; _Atomic int error; };

int main(void) {
    setbuf(stdout, NULL);
    signal(SIGPIPE, SIG_IGN);
    struct shared *s = mmap(NULL, sizeof(*s), PROT_READ | PROT_WRITE,
                            MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    int fd[2];
    if (s == MAP_FAILED || pipe(fd)) { perror("setup"); return 2; }
    pid_t p = fork();
    if (p < 0) { perror("fork"); return 2; }
    if (!p) {
        char ch = 0;
        close(fd[1]);
        s->stage = 1;
        ssize_t n = read(fd[0], &ch, 1);
        s->error = n < 0 ? errno : 0;
        s->result = n == 1 ? ch : (int)n;
        s->stage = 2;
        _exit(0);
    }
    close(fd[0]);
    for (int i = 0; i < 20 && s->stage != 1; ++i) sleep(1);
    if (s->stage != 1) { puts("BLOCKING INCONCLUSIVE child not ready"); kill(p, SIGKILL); return 2; }
    sleep(2);
    int st = kill(p, SIGSTOP);
    sleep(2);
    int during = s->stage;
    int ct = kill(p, SIGCONT);
    sleep(2);
    int resumed = s->stage;
    ssize_t written = write(fd[1], "Q", 1);
    close(fd[1]);
    int status = 0, reaped = 0;
    for (int i = 0; i < 10; ++i) {
        if (waitpid(p, &status, WNOHANG) == p) { reaped = 1; break; }
        sleep(1);
    }
    if (!reaped) kill(p, SIGKILL);
    int pass = !st && !ct && during == 1 && resumed == 1 && written == 1 &&
               reaped && WIFEXITED(status) && WEXITSTATUS(status) == 0 &&
               s->stage == 2 && s->result == 'Q' && s->error == 0;
    printf("BLOCKING %s stop_rc=%d cont_rc=%d during=%d after_cont=%d written=%ld reaped=%d stage=%d result=%d errno=%d\n",
           pass ? "PASS" : "FAIL", st, ct, during, resumed, (long)written, reaped,
           (int)s->stage, (int)s->result, (int)s->error);
    return pass ? 0 : 1;
}
