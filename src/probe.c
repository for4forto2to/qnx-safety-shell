#include "probe.h"

#include "platform.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int compare_double(const void *a, const void *b)
{
    const double da = *(const double *)a;
    const double db = *(const double *)b;
    return (da > db) - (da < db);
}

static uint64_t next_random(uint64_t *state)
{
    *state = *state * 6364136223846793005ULL + 1442695040888963407ULL;
    return *state;
}

double qss_probe_sample(QssProbe *probe)
{
    if (probe == NULL || !probe->ready) {
        return 0.0;
    }
    uint32_t index = probe->cursor;
    const int64_t start = qss_now_ns();
    for (size_t i = 0; i < probe->steps; i++) {
        const uint32_t *link =
            (const uint32_t *)(probe->buf + (size_t)index * 64u);
        index = *link;
    }
    const int64_t finish = qss_now_ns();
    probe->cursor = index;
    probe->sink ^= probe->buf[(size_t)index * 64u + 4u];
    return (double)(finish - start) / 1000.0;
}

int qss_probe_init(QssProbe *probe, size_t bytes, size_t steps, int verbose)
{
    if (probe == NULL) {
        return -1;
    }
    memset(probe, 0, sizeof(*probe));
    if (bytes < (1u << 20) || steps < 1) {
        return -1;
    }

    probe->bytes = bytes;
    probe->lines = bytes / 64u;
    probe->steps = steps;
    probe->buf = (unsigned char *)malloc(bytes);
    if (probe->buf == NULL) {
        return -1;
    }
    memset(probe->buf, 0, bytes);

    uint32_t *perm = (uint32_t *)malloc(probe->lines * sizeof(uint32_t));
    if (perm == NULL) {
        free(probe->buf);
        probe->buf = NULL;
        return -1;
    }
    for (size_t i = 0; i < probe->lines; i++) {
        perm[i] = (uint32_t)i;
    }
    uint64_t rng = 0x9e3779b97f4a7c15ULL;
    for (size_t i = probe->lines - 1; i > 0; i--) {
        const size_t j = (size_t)(next_random(&rng) % (i + 1));
        const uint32_t tmp = perm[i];
        perm[i] = perm[j];
        perm[j] = tmp;
    }
    for (size_t i = 0; i < probe->lines; i++) {
        const size_t here = perm[i];
        const size_t next = perm[(i + 1) % probe->lines];
        *(uint32_t *)(probe->buf + here * 64u) = (uint32_t)next;
    }
    probe->cursor = perm[0];
    free(perm);
    probe->ready = 1;
    probe->verbose = verbose;

    for (int i = 0; i < 1000; i++) {
        (void)qss_probe_sample(probe);
    }

    probe->cal_count = 0;
    probe->cal_skip = 0;
    probe->calibrated = 0;
    probe->high_streak = 0;
    probe->low_streak = 0;
    probe->pressure = 0;

    if (verbose) {
        (void)fprintf(stderr,
                      "[probe] bytes=%zu steps=%zu; calibrating after 150 "
                      "warmup cycles\n",
                      probe->bytes, probe->steps);
    }
    return 0;
}

void qss_probe_update(QssProbe *probe, double sample_us, int *changed)
{
    if (probe == NULL || !probe->ready) {
        if (changed != NULL) {
            *changed = 0;
        }
        return;
    }
    if (!probe->calibrated) {
        if (probe->cal_skip < 150) {
            probe->cal_skip++;
            if (changed != NULL) {
                *changed = 0;
            }
            return;
        }
        if (probe->cal_count < QSS_PROBE_CAL_SAMPLES) {
            probe->cal_samples[probe->cal_count++] = sample_us;
        }
        if (probe->cal_count < QSS_PROBE_CAL_SAMPLES) {
            if (changed != NULL) {
                *changed = 0;
            }
            return;
        }
        qsort(probe->cal_samples, QSS_PROBE_CAL_SAMPLES, sizeof(double),
              compare_double);
        const int index_p99 =
            (int)(0.99 * (QSS_PROBE_CAL_SAMPLES - 1));
        const int index_p50 = QSS_PROBE_CAL_SAMPLES / 2;
        probe->baseline_p50_us = probe->cal_samples[index_p50];
        probe->baseline_p99_us = probe->cal_samples[index_p99];
        probe->threshold_us = fmax(probe->baseline_p50_us * 2.0,
                                   probe->baseline_p50_us + 10.0);
        probe->calibrated = 1;
        if (probe->verbose) {
            (void)fprintf(stderr,
                          "[probe] calibrated: baseline_p50=%.3fus "
                          "p99=%.3fus threshold=%.3fus\n",
                          probe->baseline_p50_us, probe->baseline_p99_us,
                          probe->threshold_us);
        }
        if (changed != NULL) {
            *changed = 0;
        }
        return;
    }
    if (sample_us > probe->threshold_us) {
        probe->high_streak++;
        probe->low_streak = 0;
    } else if (sample_us < probe->threshold_us * 0.80) {
        probe->low_streak++;
        probe->high_streak = 0;
    } else {
        probe->high_streak = 0;
        probe->low_streak = 0;
    }

    int next = probe->pressure;
    if (!probe->pressure && probe->high_streak >= 3) {
        next = 1;
    } else if (probe->pressure && probe->low_streak >= 3) {
        next = 0;
    }
    if (changed != NULL) {
        *changed = (next != probe->pressure) ? 1 : 0;
    }
    probe->pressure = next;
}

void qss_probe_destroy(QssProbe *probe)
{
    if (probe == NULL) {
        return;
    }
    free(probe->buf);
    probe->buf = NULL;
    probe->ready = 0;
}
