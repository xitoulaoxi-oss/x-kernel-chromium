#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdio.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    if (argc != 2)
        return 2;
    int fd = open(argv[1], O_RDONLY | O_NONBLOCK);
    if (fd < 0) {
        perror("wheel evdev open");
        return 1;
    }
    setvbuf(stdout, NULL, _IOLBF, 0);
    printf("INPUT_WHEEL_EVDEV_READY %s\n", argv[1]);
    struct input_event event;
    for (;;) {
        ssize_t count = read(fd, &event, sizeof event);
        if (count < 0 && errno == EINTR)
            continue;
        if (count < 0 && errno == EAGAIN) {
            usleep(10000);
            continue;
        }
        if (count != sizeof event) {
            perror("wheel evdev read");
            return 1;
        }
        if (event.type == EV_REL && (event.code == REL_WHEEL || event.code == REL_WHEEL_HI_RES))
            printf("INPUT_WHEEL_EVDEV code=%u value=%d time=%lld.%06lld\n",
                   (unsigned)event.code, event.value,
                   (long long)event.time.tv_sec, (long long)event.time.tv_usec);
    }
}
