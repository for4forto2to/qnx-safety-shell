#ifndef QSS_PROBE_H
#define QSS_PROBE_H

#include <stddef.h>
#include <stdint.h>

#define QSS_PROBE_CAL_SAMPLES 50

typedef struct {
    unsigned char *buf;
    size_t bytes;
    size_t lines;
    size_t steps;
    uint32_t cursor;
    volatile unsigned char sink;
    double baseline_p50_us;
    double baseline_p99_us;
    double threshold_us;
    double cal_samples[QSS_PROBE_CAL_SAMPLES];
    int cal_skip;
    int cal_count;
    int calibrated;
    int verbose;
    int high_streak;
    int low_streak;
    int pressure;
    int ready;
} QssProbe;

int qss_probe_init(QssProbe *probe, size_t bytes, size_t steps, int verbose);
double qss_probe_sample(QssProbe *probe);
void qss_probe_update(QssProbe *probe, double sample_us, int *changed);
void qss_probe_destroy(QssProbe *probe);

#endif
