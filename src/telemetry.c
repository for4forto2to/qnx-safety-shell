#include "telemetry.h"

#include <inttypes.h>
#include <string.h>
#include <time.h>

static void *telemetry_writer(void *arg)
{
    QssTelemetry *t = (QssTelemetry *)arg;
    const struct timespec delay = {0, 5L * 1000L * 1000L};
    uint32_t last_backpressure = 0;

    for (;;) {
        uint64_t tail = t->tail;
        const uint64_t head = __atomic_load_n(&t->head, __ATOMIC_ACQUIRE);
        int wrote = 0;

        while (tail < head) {
            const QssTelemetryRecord *r =
                &t->records[tail & (QSS_TELEMETRY_RING - 1u)];
            (void)fprintf(
                t->fp,
                "%.6f,%u,%u,%u,%" PRIu64 ",%.3f,%.4f,%.4f,%.4f,%.4f,%.4f,"
                "%.3f,%.3f,%.3f,%u,%u,%.6f,%u\n",
                r->time_s, (unsigned)r->mode, (unsigned)r->switch_count,
                (unsigned)r->plan_ok, r->plan_seq, r->plan_age_s * 1000.0,
                r->s_ref, r->v_ref, r->s, r->v, r->a, r->wake_late_us,
                r->compute_us, r->probe_us, (unsigned)r->deadline_miss,
                (unsigned)r->switched, r->fallback_elapsed_s,
                (unsigned)r->backpressure);
            if (r->switched) {
                (void)fprintf(stderr,
                              "[event] t=%.3fs mode=%s switch_count=%u\n",
                              r->time_s, qss_mode_name(r->mode),
                              (unsigned)r->switch_count);
            }
            if (r->backpressure != last_backpressure) {
                (void)fprintf(stderr,
                              "[event] t=%.3fs backpressure=%u probe=%.2fus\n",
                              r->time_s, (unsigned)r->backpressure,
                              r->probe_us);
                last_backpressure = r->backpressure;
            }
            tail++;
            wrote = 1;
        }
        __atomic_store_n(&t->tail, tail, __ATOMIC_RELEASE);

        if (wrote) {
            (void)fflush(t->fp);
        }

        if (__atomic_load_n(&t->stop, __ATOMIC_ACQUIRE) &&
            tail == __atomic_load_n(&t->head, __ATOMIC_ACQUIRE)) {
            break;
        }
        if (!wrote) {
            (void)nanosleep(&delay, NULL);
        }
    }

    (void)fflush(t->fp);
    return NULL;
}

int qss_telemetry_start(QssTelemetry *t, const char *path)
{
    if (t == NULL || path == NULL) {
        return -1;
    }
    memset(t, 0, sizeof(*t));
    (void)snprintf(t->path, sizeof(t->path), "%s", path);

    t->fp = fopen(path, "w");
    if (t->fp == NULL) {
        (void)fprintf(stderr, "[telemetry] cannot open %s\n", path);
        return -1;
    }
    (void)setvbuf(t->fp, NULL, _IOFBF, 1u << 20);
    (void)fprintf(
        t->fp,
        "time_s,mode,switch_count,plan_ok,plan_seq,plan_age_ms,s_ref,v_ref,"
        "s,v,a,wake_late_us,compute_us,probe_us,deadline_miss,switched,"
        "fallback_elapsed_s,backpressure\n");
    (void)fflush(t->fp);

    if (pthread_create(&t->thread, NULL, telemetry_writer, t) != 0) {
        (void)fprintf(stderr, "[telemetry] pthread_create failed\n");
        (void)fclose(t->fp);
        t->fp = NULL;
        return -1;
    }
    t->started = 1;
    return 0;
}

void qss_telemetry_push(QssTelemetry *t, const QssTelemetryRecord *rec)
{
    if (t == NULL || rec == NULL) {
        return;
    }
    const uint64_t head = __atomic_load_n(&t->head, __ATOMIC_RELAXED);
    const uint64_t tail = __atomic_load_n(&t->tail, __ATOMIC_ACQUIRE);
    if (head - tail >= QSS_TELEMETRY_RING) {
        t->dropped++;
        return;
    }
    t->records[head & (QSS_TELEMETRY_RING - 1u)] = *rec;
    __atomic_store_n(&t->head, head + 1u, __ATOMIC_RELEASE);
}

void qss_telemetry_stop(QssTelemetry *t)
{
    if (t == NULL) {
        return;
    }
    if (t->started) {
        __atomic_store_n(&t->stop, 1, __ATOMIC_RELEASE);
        (void)pthread_join(t->thread, NULL);
        t->started = 0;
    }
    if (t->fp != NULL) {
        (void)fclose(t->fp);
        t->fp = NULL;
    }
    (void)fprintf(stderr, "[telemetry] queued=%" PRIu64 " dropped=%" PRIu64
                          "\n",
                  t->head, t->dropped);
}
