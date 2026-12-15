#include "platform.h"
#include "protocol.h"

#include <errno.h>
#include <sched.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>

#if defined(__QNX__)
#include <sys/neutrino.h>
#endif

int64_t qss_now_ns(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
        return 0;
    }
    return (int64_t)ts.tv_sec * QSS_NS_PER_SEC + (int64_t)ts.tv_nsec;
}

int qss_sleep_until_ns(int64_t deadline_ns)
{
    if (deadline_ns <= 0) {
        return 0;
    }
    const struct timespec ts = {
        .tv_sec = (time_t)(deadline_ns / QSS_NS_PER_SEC),
        .tv_nsec = (long)(deadline_ns % QSS_NS_PER_SEC)
    };
    return clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL);
}

const char *qss_platform_name(void)
{
#if defined(__QNX__)
    return "qnx";
#else
    return "linux-posix";
#endif
}

static int bind_cpu(int cpu)
{
    if (cpu < 0) {
        return 0;
    }
#if defined(__QNX__)
    if (cpu >= 64) {
        return -1;
    }
    const uint64_t runmask = 1ULL << (unsigned)cpu;
    /* QNX expects the mask value itself cast to void*, not its address. */
    return ThreadCtl(_NTO_TCTL_RUNMASK, (void *)(uintptr_t)runmask);
#else
    if (cpu >= CPU_SETSIZE) {
        return -1;
    }
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    return sched_setaffinity(0, sizeof(set), &set);
#endif
}

int qss_platform_init(const QssPlatformConfig *cfg)
{
    if (cfg == NULL) {
        return 0;
    }
    int status = 0;

    if (bind_cpu(cfg->cpu) == 0) {
        if (cfg->cpu >= 0) {
            status |= QSS_PLATFORM_AFFINITY;
        }
    } else if (cfg->verbose) {
        (void)fprintf(stderr, "[platform] CPU affinity failed (cpu=%d): %s\n",
                      cfg->cpu, strerror(errno));
    }

    if (cfg->priority >= 0) {
        struct sched_param sp;
        memset(&sp, 0, sizeof(sp));
        sp.sched_priority = cfg->priority;
        if (sched_setscheduler(0, SCHED_FIFO, &sp) == 0) {
            status |= QSS_PLATFORM_RT;
        } else if (cfg->verbose) {
            (void)fprintf(stderr,
                          "[platform] SCHED_FIFO(%d) failed: %s; continuing without RT priority\n",
                          cfg->priority, strerror(errno));
        }
    }

    if (cfg->lock_memory) {
        struct rlimit rl;
        if (getrlimit(RLIMIT_MEMLOCK, &rl) == 0) {
            rl.rlim_cur = rl.rlim_max;
            if (setrlimit(RLIMIT_MEMLOCK, &rl) != 0 && cfg->verbose) {
                (void)fprintf(stderr, "[platform] raising RLIMIT_MEMLOCK failed: %s\n",
                              strerror(errno));
            }
        }

        if (mlockall(MCL_CURRENT | MCL_FUTURE) == 0) {
            status |= QSS_PLATFORM_MLOCK;
        } else {
            const int first_errno = errno;
            if (mlockall(MCL_CURRENT) == 0) {
                status |= QSS_PLATFORM_MLOCK;
                if (cfg->verbose) {
                    (void)fprintf(stderr,
                                  "[platform] MCL_FUTURE failed (%s); locked current pages only\n",
                                  strerror(first_errno));
                }
            } else if (cfg->verbose) {
                (void)fprintf(stderr,
                              "[platform] mlockall failed: %s (QNX needs PROCMGR_AID_MEM_LOCK)\n",
                              strerror(errno));
            }
        }
    }

    if (cfg->verbose) {
        (void)fprintf(stderr,
                      "[platform] backend=%s mask=0x%x (affinity=%s rt=%s mlock=%s)\n",
                      qss_platform_name(), (unsigned)status,
                      (status & QSS_PLATFORM_AFFINITY) ? "yes" : "no",
                      (status & QSS_PLATFORM_RT) ? "yes" : "no",
                      (status & QSS_PLATFORM_MLOCK) ? "yes" : "no");
    }
    return status;
}
