#ifndef QSS_SAFETY_H
#define QSS_SAFETY_H

#include "protocol.h"

#include <stdint.h>

typedef struct {
    uint32_t mode;
    uint32_t switch_count;
    int valid_since_set;
    int64_t valid_since_ns;
    int64_t fallback_start_ns;
    double s;
    double v;
    double a;
    double s_ref;
    double v_ref;
    double plan_age_s;
    double fallback_elapsed_s;
} QssSafety;

typedef struct {
    double s;
    double v;
    double a;
    double s_ref;
    double v_ref;
    double plan_age_s;
    double fallback_elapsed_s;
    uint32_t mode;
    uint32_t switch_count;
    int plan_ok;
    int switched;
} QssControlStep;

void qss_safety_init(QssSafety *st, double s0, double v0, int64_t now_ns);
void qss_safety_step(QssSafety *st, const QssPlanFrame *plan, int plan_valid,
                     double plan_age_s, int64_t now_ns, double dt,
                     double track_len, QssControlStep *out);

#endif
