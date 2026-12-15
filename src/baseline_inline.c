#include "platform.h"
#include "protocol.h"
#include "safety.h"
#include "telemetry.h"

#include <errno.h>
#include <math.h>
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
        "usage: %s [--duration SEC] [--cpu N] [--priority N]\n"
        "          [--telemetry FILE] [--ready-file FILE]\n"
        "          [--fault-at SEC] [--fault-duration SEC]\n"
        "          [--event-file FILE] [--track-len M]\n"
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

static double clamp_double(double x, double lo, double hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

static void event_write(FILE *fp, const char *label, int64_t now_ns)
{
    if (fp != NULL) {
        (void)fprintf(fp, "%s %lld\n", label, (long long)now_ns);
        (void)fflush(fp);
    }
}

static int write_ready(const char *path, int64_t start_ns, int platform_mask,
                       int cpu, int priority)
{
    if (path == NULL) {
        return 0;
    }
    FILE *fp = fopen(path, "w");
    if (fp == NULL) {
        (void)fprintf(stderr, "[baseline] cannot write ready file %s\n", path);
        return -1;
    }
    (void)fprintf(fp, "start_ns=%lld\nplatform_mask=%d\ncpu=%d\npriority=%d\n",
                  (long long)start_ns, platform_mask, cpu, priority);
    (void)fflush(fp);
    (void)fsync(fileno(fp));
    (void)fclose(fp);
    return 0;
}

static void build_inline_plan(QssPlanFrame *plan, double s0, double v0,
                              double track_len, int64_t now_ns, uint64_t seq)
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
        const double a = clamp_double(0.8 * (target - v), -0.8, 0.8);
        plan->points[i].t_s = (double)i * QSS_PLAN_DT_S;
        plan->points[i].s_ref = s;
        plan->points[i].v_ref = v;
        plan->points[i].a_ref = a;
        if (i + 1 < plan->point_count) {
            const double vn =
                clamp_double(v + a * QSS_PLAN_DT_S, 0.0, QSS_MAX_SPEED_MPS);
            s += 0.5 * (v + vn) * QSS_PLAN_DT_S;
            if (s > track_len) {
                s = track_len;
            }
            v = vn;
        }
    }
}

int main(int argc, char **argv)
{
    const char *telemetry_path = "baseline.csv";
    const char *ready_path = NULL;
    const char *event_path = NULL;
    double duration_s = 12.0;
    double fault_at = 4.0;
    double fault_duration = 2.0;
    double track_len = QSS_TRACK_LENGTH_M;
    int cpu = 0;
    int priority = 90;
    int lock_memory = 1;
    int verbose = 1;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--duration") == 0 && i + 1 < argc) {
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
        } else if (strcmp(argv[i], "--fault-at") == 0 && i + 1 < argc) {
            if (parse_double(argv[++i], &fault_at) != 0) {
                usage(argv[0]);
                return 2;
            }
        } else if (strcmp(argv[i], "--fault-duration") == 0 && i + 1 < argc) {
            if (parse_double(argv[++i], &fault_duration) != 0) {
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
        } else if (strcmp(argv[i], "--no-mlock") == 0) {
            lock_memory = 0;
        } else if (strcmp(argv[i], "--no-rt") == 0) {
            priority = -1;
        } else if (strcmp(argv[i], "--quiet") == 0) {
            verbose = 0;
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

    if (qss_telemetry_start(&g_telemetry, telemetry_path) != 0) {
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

    FILE *events = NULL;
    if (event_path != NULL) {
        events = fopen(event_path, "w");
    }

    QssSafety safety;
    qss_safety_init(&safety, 0.0, 0.0, start_ns);
    const double dt = 1.0 / (double)QSS_CONTROL_HZ;
    int64_t next_deadline = start_ns + QSS_CONTROL_PERIOD_NS;
    uint64_t cycle = 0;
    int fault_done = 0;

    while (!g_stop) {
        if (duration_s > 0.0 &&
            (double)(qss_now_ns() - start_ns) >=
                duration_s * (double)QSS_NS_PER_SEC) {
            break;
        }
        (void)qss_sleep_until_ns(next_deadline);
        if (g_stop) {
            break;
        }

        int64_t wake_ns = qss_now_ns();
        if (!fault_done && fault_at >= 0.0 &&
            (double)(wake_ns - start_ns) >=
                fault_at * (double)QSS_NS_PER_SEC) {
            event_write(events, "fault_start", wake_ns);
            if (verbose) {
                (void)fprintf(stderr,
                              "[baseline] blocking control thread for %.2fs\n",
                              fault_duration);
            }
            const int64_t end_ns =
                qss_now_ns() + (int64_t)(fault_duration * QSS_NS_PER_SEC);
            (void)qss_sleep_until_ns(end_ns);
            fault_done = 1;
            event_write(events, "fault_end", qss_now_ns());
        }
        wake_ns = qss_now_ns();

        QssPlanFrame plan;
        build_inline_plan(&plan, safety.s, safety.v, track_len, wake_ns,
                          cycle + 1);
        QssControlStep step;
        qss_safety_step(&safety, &plan, 1, 0.0, wake_ns, dt, track_len,
                        &step);

        const int64_t finish_ns = qss_now_ns();
        const int64_t wake_late_ns =
            wake_ns >= next_deadline ? wake_ns - next_deadline : 0;
        const int64_t compute_ns =
            finish_ns >= wake_ns ? finish_ns - wake_ns : 0;

        QssTelemetryRecord rec;
        memset(&rec, 0, sizeof(rec));
        rec.time_s = (double)(wake_ns - start_ns) / (double)QSS_NS_PER_SEC;
        rec.plan_age_s = 0.0;
        rec.s_ref = step.s_ref;
        rec.v_ref = step.v_ref;
        rec.s = step.s;
        rec.v = step.v;
        rec.a = step.a;
        rec.wake_late_us = (double)wake_late_ns / 1000.0;
        rec.compute_us = (double)compute_ns / 1000.0;
        rec.fallback_elapsed_s = step.fallback_elapsed_s;
        rec.plan_seq = cycle + 1;
        rec.mode = step.mode;
        rec.switch_count = step.switch_count;
        rec.plan_ok = 1;
        rec.deadline_miss =
            (wake_late_ns + compute_ns > QSS_CONTROL_PERIOD_NS) ? 1u : 0u;
        rec.switched = (uint32_t)step.switched;
        qss_telemetry_push(&g_telemetry, &rec);

        next_deadline += QSS_CONTROL_PERIOD_NS;
        if (wake_ns > next_deadline) {
            const int64_t skipped =
                (wake_ns - next_deadline) / QSS_CONTROL_PERIOD_NS + 1;
            next_deadline += skipped * QSS_CONTROL_PERIOD_NS;
        }
        cycle++;
    }

    if (events != NULL) {
        (void)fclose(events);
    }
    qss_telemetry_stop(&g_telemetry);
    if (verbose) {
        (void)fprintf(stderr,
                      "[baseline] stopped: cycles=%llu platform_mask=0x%x\n",
                      (unsigned long long)cycle, (unsigned)platform_mask);
    }
    return 0;
}
