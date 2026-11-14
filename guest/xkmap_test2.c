#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 5) { fprintf(stderr, "usage: %s file pages gofile label\n", argv[0]); return 2; }
    const char *path = argv[1];
    long pages = atol(argv[2]);
    const char *gofile = argv[3];
    const char *label = argv[4];
    size_t len = (size_t)pages * 4096;
    int fd = open(path, O_RDWR | O_CREAT, 0644);
    if (fd < 0) { perror("open"); return 1; }
    if (ftruncate(fd, (off_t)len) != 0) { perror("ftruncate"); return 1; }
    char *p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (p == MAP_FAILED) { perror("mmap"); return 1; }
    for (long i = 0; i < pages; i++) p[i * 4096] = (char)(label[0] + i);
    printf("TOUCHED label=%s pid=%d va=0x%lx base_dec=%lu pages=%ld\n", label, getpid(), (unsigned long)p, (unsigned long)p, pages);
    fflush(stdout);
    for (int i = 0; i < 300; i++) {
        if (access(gofile, F_OK) == 0) break;
        usleep(100000);
    }
    munmap(p, len);
    close(fd);
    printf("RELEASED label=%s pid=%d\n", label, getpid());
    fflush(stdout);
    return 0;
}
