#include "platform.h"
#include "protocol.h"
#include "shm.h"

#include <errno.h>
#include <math.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static volatile sig_atomic_t g_stop = 0;

typedef struct {
    unsigned char *buf;
    size_t bytes;
    double start_at;
    double duration;
    int64_t planner_start_ns;
    volatile int stop;
    volatile int throttle;
    volatile int phase; /* 0 pending, 1 running, 2 done */
    pthread_t thread;
    int started;
} QssStress;

static void on_signal(int sig)
{
    (void)sig;
    g_stop = 1;
}

static void usage(const char *argv0)
{
    (void)fprintf(
        stderr,
        "usage: %s [--shm NAME] [--cpu N] [--duration SEC]\n"
        "          [--invalid-at SEC] [--invalid-duration SEC]\n"
        "          [--stress-mb N] [--stress-at SEC] [--stress-duration SEC]\n"
        "          [--respect-backpressure]\n"
        "          [--event-file FILE] [--track-len M] [--quiet]\n",
        argv0);
}

static int parse_double(const char *text, double *out)
{
    char *end = NULL;
    errno = 0;
    const double value = strtod(text, &end);
    if (errno != 0 || end == text || *end != '\0') {
        return -1;
    }
    *out = value;
    return 0;
}

static int parse_int(const char *text, int *out)
{
    char *end = NULL;
    errno = 0;
    const long value = strtol(text, &end, 10);
    if (errno != 0 || end == text || *end != '\0') {
        return -1;
    }
    *out = (int)value;
    return 0;
}

static double clamp_double(double x, double lo, double hi)
{
    if (x < lo) {
        return lo;
    }
    if (x > hi) {
        return hi;
    }
    return x;
}

static void event_write(FILE *fp, const char *label, int64_t now_ns)
{
    if (fp != NULL) {
        (void)fprintf(fp, "%s %lld\n", label, (long long)now_ns);
        (void)fflush(fp);
    }
}

static void build_plan(QssPlanFrame *plan, double s0, double v0,
                       double track_len, int64_t now_ns, uint64_t seq,
                       int corrupt)
{
    memset(plan, 0, sizeof(*plan));
    plan->magic = QSS_PLAN_MAGIC;
    plan->version = QSS_PROTOCOL_VERSION;
    plan->seq = seq;
    plan->produced_ns = now_ns;
    plan->valid_until_ns = now_ns + (int64_t)QSS_PLAN_FRESH_MS * QSS_NS_PER_MS;
    plan->point_count = QSS_PLAN_HORIZON_POINTS;
    plan->struct_size = sizeof(*plan);

    double s = s0;
    double v = clamp_double(v0, 0.0, QSS_MAX_SPEED_MPS);
    double target = QSS_MAX_SPEED_MPS * 0.75;
    if (s > track_len - 4.0) {
        target = 0.5;
    }
    if (s > track_len - 1.0) {
        target = 0.0;
    }

    for (uint32_t i = 0; i < plan->point_count; i++) {
        const double t = (double)i * QSS_PLAN_DT_S;
        const double a = clamp_double(0.8 * (target - v), -0.8, 0.8);
        plan->points[i].t_s = t;
        plan->points[i].s_ref = s;
        plan->points[i].v_ref = v;
        plan->points[i].a_ref = a;

        if (i + 1 < plan->point_count) {
            const double v_next =
                clamp_double(v + a * QSS_PLAN_DT_S, 0.0, QSS_MAX_SPEED_MPS);
            s += 0.5 * (v + v_next) * QSS_PLAN_DT_S;
            if (s > track_len) {
                s = track_len;
            }
            v = v_next;
        }
    }

    if (corrupt) {
        /* An alive planner can still produce a semantically bad plan.
         * The executor must reject it without trusting any field.
         */
        plan->points[0].s_ref = s0 + 1000.0;
        plan->points[0].v_ref = QSS_MAX_SPEED_MPS + 5.0;
    }
}

static void *stress_thread(void *arg)
{
    QssStress *stress = (QssStress *)arg;
    const struct timespec wait_short = {0, 1L * 1000L * 1000L};
    const struct timespec wait_long = {0, 5L * 1000L * 1000L};

    for (;;) {
        if (__atomic_load_n(&stress->stop, __ATOMIC_ACQUIRE)) {
            return NULL;
        }
        const double elapsed =
            (double)(qss_now_ns() - stress->planner_start_ns) /
            (double)QSS_NS_PER_SEC;
        if (elapsed >= stress->start_at) {
            break;
        }
        (void)nanosleep(&wait_short, NULL);
    }

    __atomic_store_n(&stress->phase, 1, __ATOMIC_RELEASE);
    for (;;) {
        if (__atomic_load_n(&stress->stop, __ATOMIC_ACQUIRE) || g_stop) {
            break;
        }
        const double elapsed =
            (double)(qss_now_ns() - stress->planner_start_ns) /
            (double)QSS_NS_PER_SEC;
        if (stress->duration > 0.0 &&
            elapsed >= stress->start_at + stress->duration) {
            break;
        }
        for (size_t offset = 0; offset < stress->bytes; offset += (1u << 20)) {
            const size_t remaining = stress->bytes - offset;
            const size_t chunk = remaining < (1u << 20) ? remaining : (1u << 20);
            memset(stress->buf + offset, 1, chunk);
        }
        (void)nanosleep(
            __atomic_load_n(&stress->throttle, __ATOMIC_RELAXED)
                ? &wait_long
                : &wait_short,
            NULL);
    }
    __atomic_store_n(&stress->phase, 2, __ATOMIC_RELEASE);
    return NULL;
}

int main(int argc, char **argv)
{
    const char *shm_name = "/qnx_safety_shell";
    const char *event_path = NULL;
    double duration_s = 0.0;
    double invalid_at = -1.0;
    double invalid_duration = 0.4;
    double track_len = QSS_TRACK_LENGTH_M;
    int cpu = 0;
    int verbose = 1;
    int stress_mb = 0;
    double stress_at = 0.0;
    double stress_duration = 0.0;
    int respect_backpressure = 0;
    QssStress stress;
    memset(&stress, 0, sizeof(stress));
    int stress_started = 0;
    int last_stress_phase = 0;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--shm") == 0 && i + 1 < argc) {
            shm_name = argv[++i];
        } else if (strcmp(argv[i], "--cpu") == 0 && i + 1 < argc) {
            if (parse_int(argv[++i], &cpu) != 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--duration") == 0 && i + 1 < argc) {
            if (parse_double(argv[++i], &duration_s) != 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--invalid-at") == 0 && i + 1 < argc) {
            if (parse_double(argv[++i], &invalid_at) != 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--invalid-duration") == 0 && i + 1 < argc) {
            if (parse_double(argv[++i], &invalid_duration) != 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--event-file") == 0 && i + 1 < argc) {
            event_path = argv[++i];
        } else if (strcmp(argv[i], "--track-len") == 0 && i + 1 < argc) {
            if (parse_double(argv[++i], &track_len) != 0 || track_len <= 1.0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--quiet") == 0) {
            verbose = 0;
        } else if (strcmp(argv[i], "--stress-mb") == 0 && i + 1 < argc) {
            if (parse_int(argv[++i], &stress_mb) != 0 || stress_mb < 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--stress-at") == 0 && i + 1 < argc) {
            if (parse_double(argv[++i], &stress_at) != 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--stress-duration") == 0 && i + 1 < argc) {
            if (parse_double(argv[++i], &stress_duration) != 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--respect-backpressure") == 0) {
            respect_backpressure = 1;
        } else if (strcmp(argv[i], "--help") == 0) {
            usage(argv[0]);
            return 0;
        } else {
            usage(argv[0]);
            return 2;
        }
    }

    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = on_signal;
    (void)sigemptyset(&sa.sa_mask);
    (void)sigaction(SIGINT, &sa, NULL);
    (void)sigaction(SIGTERM, &sa, NULL);

    const QssPlatformConfig pcfg = {
        .cpu = cpu,
        .priority = -1,
        .lock_memory = 0,
        .verbose = verbose
    };
    (void)qss_platform_init(&pcfg);

    QssShm shm;
    if (qss_shm_open(&shm, shm_name, 5000) != 0) {
        (void)fprintf(stderr, "[planner] cannot open %s\n", shm_name);
        return 1;
    }

    FILE *events = NULL;
    if (event_path != NULL) {
        events = fopen(event_path, "w");
        if (events == NULL) {
            (void)fprintf(stderr, "[planner] cannot open event file %s\n",
                          event_path);
        }
    }

    int64_t start_ns = qss_now_ns();
    int64_t next_ns = start_ns;
    const int64_t period_ns = QSS_NS_PER_SEC / QSS_PLAN_HZ;
    uint64_t seq = 0;
    int invalid_active = 0;

    if (stress_mb > 0) {
        const size_t bytes = (size_t)stress_mb * 1024u * 1024u;
        stress.buf = (unsigned char *)malloc(bytes);
        if (stress.buf != NULL) {
            memset(stress.buf, 1, bytes);
            stress.bytes = bytes;
            stress.start_at = stress_at > 0.0 ? stress_at : 0.0;
            stress.duration = stress_duration;
            stress.planner_start_ns = start_ns;
            if (pthread_create(&stress.thread, NULL, stress_thread, &stress) == 0) {
                stress_started = 1;
                if (verbose) {
                    (void)fprintf(stderr,
                                  "[planner] stress thread: %d MB, at %.2fs for %.2fs\n",
                                  stress_mb, stress.start_at,
                                  stress.duration);
                }
            } else {
                free(stress.buf);
                stress.buf = NULL;
            }
        } else if (verbose) {
            (void)fprintf(stderr, "[planner] cannot allocate %d MB stress buffer\n",
                          stress_mb);
        }
    }

    if (verbose) {
        (void)fprintf(stderr,
                      "[planner] started; update_rate=%dHz horizon=%.2fs "
                      "fresh=%dms invalid_at=%.2fs\n",
                      QSS_PLAN_HZ, QSS_PLAN_HORIZON_S, QSS_PLAN_FRESH_MS,
                      invalid_at);
    }

    while (!g_stop) {
        const int64_t now_ns = qss_now_ns();
        const double elapsed_s =
            (double)(now_ns - start_ns) / (double)QSS_NS_PER_SEC;
        if (duration_s > 0.0 && elapsed_s >= duration_s) {
            break;
        }

        QssStateFrame state;
        double s0 = 0.0;
        double v0 = 0.0;
        if (qss_state_mailbox_read(&shm.ptr->state, &state) == 0 &&
            state.magic == QSS_STATE_MAGIC &&
            state.version == QSS_PROTOCOL_VERSION &&
            state.struct_size == sizeof(QssStateFrame)) {
            s0 = clamp_double(state.s, 0.0, track_len);
            v0 = clamp_double(state.v, 0.0, QSS_MAX_SPEED_MPS);
            if (stress_started && respect_backpressure) {
                __atomic_store_n(&stress.throttle,
                                 state.backpressure != 0 ? 1 : 0,
                                 __ATOMIC_RELAXED);
            }
        }

        if (stress_started) {
            const int phase = __atomic_load_n(&stress.phase, __ATOMIC_ACQUIRE);
            if (phase != last_stress_phase) {
                if (phase == 1) {
                    event_write(events, "stress_start", now_ns);
                } else if (phase == 2) {
                    event_write(events, "stress_end", now_ns);
                }
                last_stress_phase = phase;
            }
        }

        const int in_invalid =
            (invalid_at >= 0.0 && elapsed_s >= invalid_at &&
             elapsed_s < invalid_at + invalid_duration);
        if (in_invalid && !invalid_active) {
            invalid_active = 1;
            event_write(events, "invalid_start", now_ns);
            if (verbose) {
                (void)fprintf(stderr, "[planner] injecting invalid plan at %.3fs\n",
                              elapsed_s);
            }
        } else if (!in_invalid && invalid_active) {
            invalid_active = 0;
            event_write(events, "invalid_end", now_ns);
        }

        QssPlanFrame plan;
        build_plan(&plan, s0, v0, track_len, now_ns, ++seq, in_invalid);
        qss_plan_mailbox_publish(&shm.ptr->plan, &plan);

        next_ns += period_ns;
        if (next_ns < now_ns) {
            next_ns = now_ns + period_ns;
        }
        (void)qss_sleep_until_ns(next_ns);
    }

    if (events != NULL) {
        (void)fclose(events);
    }
    if (stress_started) {
        __atomic_store_n(&stress.stop, 1, __ATOMIC_RELEASE);
        (void)pthread_join(stress.thread, NULL);
        free(stress.buf);
        stress.buf = NULL;
    }
    qss_shm_close(&shm, 0);
    if (verbose) {
        (void)fprintf(stderr, "[planner] stopped; seq=%llu\n",
                      (unsigned long long)seq);
    }
    return 0;
}
