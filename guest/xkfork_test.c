#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 4) { fprintf(stderr, "usage: %s go_parent go_child pages\n", argv[0]); return 2; }
    const char *go_parent = argv[1];
    const char *go_child = argv[2];
    long pages = atol(argv[3]);
    size_t len = (size_t)pages * 4096;
    char *p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) { perror("mmap"); return 1; }
    for (long i = 0; i < pages; i++) p[i * 4096] = (char)(1 + i);
    pid_t pid = fork();
    if (pid < 0) { perror("fork"); return 1; }
    if (pid == 0) {
        p[0] = 99;
        printf("CHILD pid=%d ppid=%d base_dec=%lu pages=%ld\n", getpid(), getppid(), (unsigned long)p, pages);
        fflush(stdout);
        for (int i = 0; i < 300; i++) { if (access(go_child, F_OK) == 0) break; usleep(100000); }
        _exit(0);
    }
    printf("PARENT pid=%d child=%d base_dec=%lu pages=%ld\n", getpid(), pid, (unsigned long)p, pages);
    fflush(stdout);
    for (int i = 0; i < 300; i++) { if (access(go_parent, F_OK) == 0) break; usleep(100000); }
    waitpid(pid, NULL, 0);
    printf("PARENT_DONE pid=%d\n", getpid());
    fflush(stdout);
    return 0;
}
