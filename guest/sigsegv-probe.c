/* Two controlled crash paths; run only in a disposable guest or Linux host. */
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static void handler(int sig) {
    (void)sig;
    const char msg[] = "SEGV_HANDLED\n";
    write(1, msg, sizeof(msg) - 1);
    _exit(0);
}

int main(int argc, char **argv) {
    setbuf(stdout, NULL);
    if (argc > 1 && strcmp(argv[1], "handler") == 0) {
        signal(SIGSEGV, handler);
        puts("SEGV_HANDLER_INSTALLED");
    } else {
        puts("SEGV_DEFAULT_START");
    }
    volatile int *p = (int *)0;
    *p = 42;
    puts("SEGV_SURVIVED");
    return 3;
}
