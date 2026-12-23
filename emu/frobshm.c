#include "frobshm.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

const char *frobshm_name(const char *name)
{
    if (name && *name)
        return name;
    name = getenv("FROB_SHM");
    return (name && *name) ? name : "/frob";
}

frob_shared_t *frobshm_attach(const char *name)
{
    name = frobshm_name(name);
    int creator = 1;
    int fd = shm_open(name, O_RDWR | O_CREAT | O_EXCL, 0600);
    if (fd < 0 && errno == EEXIST) {
        creator = 0;
        fd = shm_open(name, O_RDWR, 0600);
    }
    if (fd < 0) {
        perror("frob: shm_open");
        return NULL;
    }
    if (creator && ftruncate(fd, sizeof(frob_shared_t)) < 0) {
        perror("frob: ftruncate");
        close(fd);
        return NULL;
    }
    if (!creator) {     /* wait for the creator's size */
        for (int i = 0; i < 200; i++) {
            off_t n = lseek(fd, 0, SEEK_END);
            if (n >= (off_t)sizeof(frob_shared_t))
                break;
            struct timespec ts = { 0, 10 * 1000 * 1000 };
            nanosleep(&ts, NULL);
        }
    }
    void *p = mmap(NULL, sizeof(frob_shared_t), PROT_READ | PROT_WRITE,
                   MAP_SHARED, fd, 0);
    close(fd);
    if (p == MAP_FAILED) {
        perror("frob: mmap");
        return NULL;
    }
    frob_shared_t *sh = p;
    if (creator || sh->magic != FROB_MAGIC)
        frob_shared_init(sh);
    return sh;
}
