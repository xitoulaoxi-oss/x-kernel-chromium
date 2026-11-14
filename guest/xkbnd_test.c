#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

static int wait_file(const char *p) { for (int i=0;i<300;i++){ if(access(p,F_OK)==0) return 0; usleep(100000);} return -1; }

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s sparse|reuse gofile\n", argv[0]); return 2; }
    const char *mode = argv[1];
    const char *go = argv[2];
    size_t len = 8 * 4096;
    char *p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) { perror("mmap"); return 1; }
    if (mode[0] == 's') {
        for (int i = 0; i < 4; i++) p[i*4096] = (char)i;
        printf("SPARSE pid=%d base=%lu\n", getpid(), (unsigned long)p);
        fflush(stdout);
        if (wait_file(go) != 0) { fprintf(stderr, "handshake timeout\n"); return 3; }
        if (munmap(p + 2*4096, 4*4096) != 0) { perror("munmap"); return 1; }
        printf("SPARSE_HOLE_DONE pid=%d\n", getpid());
        fflush(stdout);
        sleep(2);
        munmap(p, 2*4096);
        munmap(p + 6*4096, 2*4096);
        printf("SPARSE_DONE pid=%d\n", getpid());
        fflush(stdout);
        return 0;
    }
    for (int i = 0; i < 8; i++) p[i*4096] = (char)i;
    printf("REUSE1 pid=%d base=%lu\n", getpid(), (unsigned long)p);
    fflush(stdout);
    if (wait_file(go) != 0) { fprintf(stderr, "handshake timeout\n"); return 3; }
    munmap(p, len);
    printf("REUSE_FREED pid=%d base=%lu\n", getpid(), (unsigned long)p);
    fflush(stdout);
    sleep(1);
    char *q = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (q == MAP_FAILED) { perror("mmap2"); return 1; }
    for (int i = 0; i < 8; i++) q[i*4096] = (char)i;
    printf("REUSE2 pid=%d base=%lu\n", getpid(), (unsigned long)q);
    fflush(stdout);
    sleep(3);
    munmap(q, len);
    printf("REUSE_DONE pid=%d\n", getpid());
    return 0;
}
