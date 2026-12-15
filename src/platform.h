#ifndef QSS_PLATFORM_H
#define QSS_PLATFORM_H

#include <stdint.h>

#define QSS_PLATFORM_AFFINITY 0x1u
#define QSS_PLATFORM_RT 0x2u
#define QSS_PLATFORM_MLOCK 0x4u

typedef struct {
    int cpu;
    int priority;
    int lock_memory;
    int verbose;
} QssPlatformConfig;

int qss_platform_init(const QssPlatformConfig *cfg);
int64_t qss_now_ns(void);
int qss_sleep_until_ns(int64_t deadline_ns);
const char *qss_platform_name(void);

#endif
