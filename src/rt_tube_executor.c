#include "platform.h"
#include "probe.h"
#include "protocol.h"
#include "safety.h"
#include "shm.h"
#include "telemetry.h"

#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static volatile sig_atomic_t g_stop = 0;
static QssTelemetry g_telemetry;

static void on_signal(int sig)
{
    (void)sig;
    g_stop = 1;
}

static void usage(const char *argv0)
{
    (void)fprintf(
        stderr,
        "usage: %s [--shm NAME] [--duration SEC] [--cpu N] [--priority N]\n"
        "          [--telemetry FILE] [--ready-file FILE] [--track-len M]\n"
        "          [--probe] [--probe-mb N] [--probe-steps N]\n"
        "          [--no-mlock] [--no-rt] [--quiet]\n",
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

static int write_ready(const char *path, int64_t start_ns, int platform_mask,
                       int cpu, int priority)
{
    if (path == NULL) {
        return 0;
    }
    FILE *fp = fopen(path, "w");
    if (fp == NULL) {
        (void)fprintf(stderr, "[executor] cannot write ready file %s: %s\n",
                      path, strerror(errno));
        return -1;
    }
    (void)fprintf(fp, "start_ns=%lld\nplatform_mask=%d\ncpu=%d\npriority=%d\n",
                  (long long)start_ns, platform_mask, cpu, priority);
    (void)fflush(fp);
    (void)fsync(fileno(fp));
    (void)fclose(fp);
    return 0;
}

int main(int argc, char **argv)
{
    const char *shm_name = "/qnx_safety_shell";
    const char *telemetry_path = "telemetry.csv";
    const char *ready_path = NULL;
    double duration_s = 12.0;
    double track_len = QSS_TRACK_LENGTH_M;
    int cpu = 3;
    int priority = 90;
    int lock_memory = 1;
    int verbose = 1;
    int use_probe = 0;
    int probe_mb = 8;
    int probe_steps = 64;
    QssProbe probe;
    int probe_ready = 0;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--shm") == 0 && i + 1 < argc) {
            shm_name = argv[++i];
        } else if (strcmp(argv[i], "--duration") == 0 && i + 1 < argc) {
            if (parse_double(argv[++i], &duration_s) != 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--cpu") == 0 && i + 1 < argc) {
            if (parse_int(argv[++i], &cpu) != 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--priority") == 0 && i + 1 < argc) {
            if (parse_int(argv[++i], &priority) != 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--telemetry") == 0 && i + 1 < argc) {
            telemetry_path = argv[++i];
        } else if (strcmp(argv[i], "--ready-file") == 0 && i + 1 < argc) {
            ready_path = argv[++i];
        } else if (strcmp(argv[i], "--track-len") == 0 && i + 1 < argc) {
            if (parse_double(argv[++i], &track_len) != 0 || track_len <= 1.0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--no-mlock") == 0) {
            lock_memory = 0;
        } else if (strcmp(argv[i], "--no-rt") == 0) {
            priority = -1;
        } else if (strcmp(argv[i], "--quiet") == 0) {
            verbose = 0;
        } else if (strcmp(argv[i], "--probe") == 0) {
            use_probe = 1;
        } else if (strcmp(argv[i], "--probe-mb") == 0 && i + 1 < argc) {
            if (parse_int(argv[++i], &probe_mb) != 0 || probe_mb < 1) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--probe-steps") == 0 && i + 1 < argc) {
            if (parse_int(argv[++i], &probe_steps) != 0 || probe_steps < 1) {
                usage(argv[0]);
                return 2;
            }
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

    if (use_probe) {
        if (qss_probe_init(&probe, (size_t)probe_mb * 1024u * 1024u,
                           (size_t)probe_steps, verbose) == 0) {
            probe_ready = 1;
        } else if (verbose) {
            (void)fprintf(stderr, "[probe] initialization failed; continuing without probe\n");
        }
    }

    if (qss_telemetry_start(&g_telemetry, telemetry_path) != 0) {
        return 1;
    }

    QssShm shm;
    if (qss_shm_create(&shm, shm_name) != 0) {
        qss_telemetry_stop(&g_telemetry);
        return 1;
    }

    const QssPlatformConfig pcfg = {
        .cpu = cpu,
        .priority = priority,
        .lock_memory = lock_memory,
        .verbose = verbose
    };
    const int platform_mask = qss_platform_init(&pcfg);

    const int64_t start_ns = qss_now_ns();
    (void)write_ready(ready_path, start_ns, platform_mask, cpu, priority);

    QssSafety safety;
    qss_safety_init(&safety, 0.0, 0.0, start_ns);

    const double dt = 1.0 / (double)QSS_CONTROL_HZ;
    int64_t next_deadline = start_ns + QSS_CONTROL_PERIOD_NS;
    uint64_t cycle = 0;

    while (!g_stop) {
        if (duration_s > 0.0 &&
            (double)(qss_now_ns() - start_ns) >=
                duration_s * (double)QSS_NS_PER_SEC) {
            break;
        }

        const int sleep_rc = qss_sleep_until_ns(next_deadline);
        const int64_t wake_ns = qss_now_ns();
        if (g_stop) {
            break;
        }
        (void)sleep_rc;

        double probe_us = 0.0;
        int pressure = 0;
        if (probe_ready) {
            probe_us = qss_probe_sample(&probe);
            int pressure_changed = 0;
            qss_probe_update(&probe, probe_us, &pressure_changed);
            pressure = probe.pressure;
        }

        QssPlanFrame plan;
        const int have_plan =
            (qss_plan_mailbox_read(&shm.ptr->plan, &plan) == 0);
        double plan_age_s = 0.0;
        char why[128];
        int plan_ok = 0;
        if (have_plan) {
            plan_ok = (qss_plan_validate(&plan, wake_ns, safety.s, safety.v,
                                         track_len, &plan_age_s, why,
                                         sizeof(why)) == 0);
        }

        QssControlStep step;
        qss_safety_step(&safety, plan_ok ? &plan : NULL, plan_ok, plan_age_s,
                        wake_ns, dt, track_len, &step);

        QssStateFrame state;
        memset(&state, 0, sizeof(state));
        state.magic = QSS_STATE_MAGIC;
        state.version = QSS_PROTOCOL_VERSION;
        state.struct_size = sizeof(state);
        state.seq = cycle;
        state.time_ns = wake_ns;
        state.s = step.s;
        state.v = step.v;
        state.a = step.a;
        state.mode = step.mode;
        state.plan_ok = (uint32_t)plan_ok;
        state.plan_seq = have_plan ? plan.seq : 0u;
        state.plan_age_s = have_plan ? plan_age_s : 0.0;
        state.switch_count = step.switch_count;
        state.backpressure = (uint32_t)pressure;
        qss_state_mailbox_publish(&shm.ptr->state, &state);

        const int64_t finish_ns = qss_now_ns();
        const int64_t wake_late_ns =
            wake_ns >= next_deadline ? wake_ns - next_deadline : 0;
        const int64_t compute_ns = finish_ns >= wake_ns ? finish_ns - wake_ns : 0;

        QssTelemetryRecord rec;
        memset(&rec, 0, sizeof(rec));
        rec.time_s = (double)(wake_ns - start_ns) / (double)QSS_NS_PER_SEC;
        rec.plan_age_s = have_plan ? plan_age_s : 0.0;
        rec.s_ref = step.s_ref;
        rec.v_ref = step.v_ref;
        rec.s = step.s;
        rec.v = step.v;
        rec.a = step.a;
        rec.wake_late_us = (double)wake_late_ns / 1000.0;
        rec.compute_us = (double)compute_ns / 1000.0;
        rec.probe_us = probe_us;
        rec.fallback_elapsed_s = step.fallback_elapsed_s;
        rec.plan_seq = have_plan ? plan.seq : 0u;
        rec.mode = step.mode;
        rec.switch_count = step.switch_count;
        rec.plan_ok = (uint32_t)plan_ok;
        rec.deadline_miss =
            (wake_late_ns + compute_ns > QSS_CONTROL_PERIOD_NS) ? 1u : 0u;
        rec.switched = (uint32_t)step.switched;
        rec.backpressure = (uint32_t)pressure;
        qss_telemetry_push(&g_telemetry, &rec);

        next_deadline += QSS_CONTROL_PERIOD_NS;
        if (wake_ns > next_deadline) {
            const int64_t skipped =
                (wake_ns - next_deadline) / QSS_CONTROL_PERIOD_NS + 1;
            next_deadline += skipped * QSS_CONTROL_PERIOD_NS;
        }
        cycle++;
    }

    qss_telemetry_stop(&g_telemetry);
    qss_shm_close(&shm, 1);
    if (probe_ready) {
        qss_probe_destroy(&probe);
    }

    if (verbose) {
        (void)fprintf(stderr,
                      "[executor] stopped: cycles=%llu platform_mask=0x%x\n",
                      (unsigned long long)cycle, (unsigned)platform_mask);
    }
    return 0;
}
