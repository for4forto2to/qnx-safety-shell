#include "shm.h"

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static int normalize_name(const char *name, char *out, size_t out_len)
{
    if (name == NULL || name[0] == '\0') {
        return -1;
    }
    const int n = (name[0] == '/') ? snprintf(out, out_len, "%s", name)
                                   : snprintf(out, out_len, "/%s", name);
    if (n < 0 || (size_t)n >= out_len) {
        return -1;
    }
    return 0;
}

int qss_shm_create(QssShm *shm, const char *name)
{
    if (shm == NULL || name == NULL) {
        return -1;
    }
    memset(shm, 0, sizeof(*shm));
    shm->fd = -1;
    if (normalize_name(name, shm->name, sizeof(shm->name)) != 0) {
        return -1;
    }

    (void)shm_unlink(shm->name);
    const int fd = shm_open(shm->name, O_CREAT | O_EXCL | O_RDWR, 0600);
    if (fd < 0) {
        (void)fprintf(stderr, "[shm] shm_open(%s) failed: %s\n",
                      shm->name, strerror(errno));
        return -1;
    }
    if (ftruncate(fd, (off_t)sizeof(QssShared)) != 0) {
        (void)fprintf(stderr, "[shm] ftruncate failed: %s\n", strerror(errno));
        (void)close(fd);
        (void)shm_unlink(shm->name);
        return -1;
    }

    void *ptr = mmap(NULL, sizeof(QssShared), PROT_READ | PROT_WRITE,
                     MAP_SHARED, fd, 0);
    if (ptr == MAP_FAILED) {
        (void)fprintf(stderr, "[shm] mmap failed: %s\n", strerror(errno));
        (void)close(fd);
        (void)shm_unlink(shm->name);
        return -1;
    }

    QssShared *shared = (QssShared *)ptr;
    memset(shared, 0, sizeof(*shared));
    shared->version = QSS_PROTOCOL_VERSION;
    shared->struct_size = sizeof(QssShared);
    __atomic_store_n(&shared->magic, QSS_SHM_MAGIC, __ATOMIC_RELEASE);

    shm->fd = fd;
    shm->ptr = shared;
    return 0;
}

int qss_shm_open(QssShm *shm, const char *name, int timeout_ms)
{
    if (shm == NULL || name == NULL) {
        return -1;
    }
    memset(shm, 0, sizeof(*shm));
    shm->fd = -1;
    if (normalize_name(name, shm->name, sizeof(shm->name)) != 0) {
        return -1;
    }

    const struct timespec delay = {0, 10L * 1000L * 1000L};
    const int attempts = timeout_ms > 0 ? timeout_ms / 10 : 1;
    for (int i = 0; i < attempts; i++) {
        const int fd = shm_open(shm->name, O_RDWR, 0);
        if (fd >= 0) {
            void *ptr = mmap(NULL, sizeof(QssShared), PROT_READ | PROT_WRITE,
                             MAP_SHARED, fd, 0);
            if (ptr != MAP_FAILED) {
                QssShared *shared = (QssShared *)ptr;
                const uint32_t magic =
                    __atomic_load_n(&shared->magic, __ATOMIC_ACQUIRE);
                if (magic == QSS_SHM_MAGIC &&
                    shared->version == QSS_PROTOCOL_VERSION &&
                    shared->struct_size == sizeof(QssShared)) {
                    shm->fd = fd;
                    shm->ptr = shared;
                    return 0;
                }
                (void)munmap(ptr, sizeof(QssShared));
            }
            (void)close(fd);
        }
        (void)nanosleep(&delay, NULL);
    }

    (void)fprintf(stderr, "[shm] timed out opening %s\n", shm->name);
    return -1;
}

void qss_shm_close(QssShm *shm, int unlink_name)
{
    if (shm == NULL) {
        return;
    }
    if (shm->ptr != NULL) {
        (void)munmap(shm->ptr, sizeof(QssShared));
        shm->ptr = NULL;
    }
    if (shm->fd >= 0) {
        (void)close(shm->fd);
        shm->fd = -1;
    }
    if (unlink_name && shm->name[0] != '\0') {
        (void)shm_unlink(shm->name);
    }
}
