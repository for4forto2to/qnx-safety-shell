#ifndef QSS_SHM_H
#define QSS_SHM_H

#include "protocol.h"

#include <stddef.h>

#define QSS_SHM_NAME_MAX 128

typedef struct {
    int fd;
    QssShared *ptr;
    char name[QSS_SHM_NAME_MAX];
} QssShm;

int qss_shm_create(QssShm *shm, const char *name);
int qss_shm_open(QssShm *shm, const char *name, int timeout_ms);
void qss_shm_close(QssShm *shm, int unlink_name);

#endif
