#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 5) { fprintf(stderr, "usage: %s file pages hold_s label\n", argv[0]); return 2; }
    const char *path = argv[1];
    long pages = atol(argv[2]);
    int hold = atoi(argv[3]);
    const char *label = argv[4];
    size_t len = (size_t)pages * 4096;
    int fd = open(path, O_RDWR | O_CREAT, 0644);
    if (fd < 0) { perror("open"); return 1; }
    if (ftruncate(fd, (off_t)len) != 0) { perror("ftruncate"); return 1; }
    char *p = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (p == MAP_FAILED) { perror("mmap"); return 1; }
    for (long i = 0; i < pages; i++) p[i * 4096] = (char)(label[0] + i);
    printf("TOUCHED label=%s pid=%d pages=%ld len=%zu\n", label, getpid(), pages, len);
    fflush(stdout);
    sleep(hold);
    munmap(p, len);
    close(fd);
    printf("RELEASED label=%s pid=%d\n", label, getpid());
    fflush(stdout);
    return 0;
}
