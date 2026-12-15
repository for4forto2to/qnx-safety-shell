#ifndef QSS_TELEMETRY_H
#define QSS_TELEMETRY_H

#include "protocol.h"

#include <pthread.h>
#include <stdio.h>
#include <stdint.h>

typedef struct {
    double time_s;
    double plan_age_s;
    double s_ref;
    double v_ref;
    double s;
    double v;
    double a;
    double wake_late_us;
    double compute_us;
    double probe_us;
    double fallback_elapsed_s;
    uint64_t plan_seq;
    uint32_t mode;
    uint32_t switch_count;
    uint32_t plan_ok;
    uint32_t deadline_miss;
    uint32_t switched;
    uint32_t backpressure;
} QssTelemetryRecord;

typedef struct {
    FILE *fp;
    pthread_t thread;
    int started;
    int stop;
    uint64_t head;
    uint64_t tail;
    uint64_t dropped;
    char path[256];
    QssTelemetryRecord records[QSS_TELEMETRY_RING];
} QssTelemetry;

int qss_telemetry_start(QssTelemetry *t, const char *path);
void qss_telemetry_push(QssTelemetry *t, const QssTelemetryRecord *rec);
void qss_telemetry_stop(QssTelemetry *t);

#endif
