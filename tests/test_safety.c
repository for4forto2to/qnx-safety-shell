#include "protocol.h"
#include "probe.h"
#include "safety.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

#define CHECK(cond)                                                           \
    do {                                                                      \
        if (!(cond)) {                                                        \
            (void)fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__,     \
                          #cond);                                             \
            return 1;                                                         \
        }                                                                     \
    } while (0)

static double clampd(double x, double lo, double hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

static QssPlanFrame make_plan(int64_t now_ns, double s0, double v0)
{
    QssPlanFrame plan;
    memset(&plan, 0, sizeof(plan));
    plan.magic = QSS_PLAN_MAGIC;
    plan.version = QSS_PROTOCOL_VERSION;
    plan.seq = 1;
    plan.produced_ns = now_ns;
    plan.valid_until_ns = now_ns + (int64_t)QSS_PLAN_FRESH_MS * QSS_NS_PER_MS;
    plan.point_count = QSS_PLAN_HORIZON_POINTS;
    plan.struct_size = sizeof(plan);

    double s = s0;
    double v = v0;
    for (uint32_t i = 0; i < plan.point_count; i++) {
        const double a = clampd(0.8 * (1.5 - v), -0.8, 0.8);
        plan.points[i].t_s = (double)i * QSS_PLAN_DT_S;
        plan.points[i].s_ref = s;
        plan.points[i].v_ref = v;
        plan.points[i].a_ref = a;
        if (i + 1 < plan.point_count) {
            const double vn = clampd(v + a * QSS_PLAN_DT_S, 0.0,
                                     QSS_MAX_SPEED_MPS);
            s += 0.5 * (v + vn) * QSS_PLAN_DT_S;
            v = vn;
        }
    }
    return plan;
}

static int test_interp(void)
{
    QssPlanFrame plan;
    memset(&plan, 0, sizeof(plan));
    plan.point_count = 3;
    plan.points[0] = (QssPlanPoint){0.0, 0.0, 1.0, 0.0};
    plan.points[1] = (QssPlanPoint){0.05, 0.05, 1.0, 0.0};
    plan.points[2] = (QssPlanPoint){0.10, 0.10, 1.0, 0.0};

    double s = 0.0;
    double v = 0.0;
    double a = 0.0;
    CHECK(qss_plan_interp(&plan, 0.075, &s, &v, &a) == 0);
    CHECK(fabs(s - 0.075) < 1e-12);
    CHECK(fabs(v - 1.0) < 1e-12);
    CHECK(qss_plan_interp(&plan, 0.2, &s, &v, &a) != 0);
    return 0;
}

static int test_validate_valid(void)
{
    QssPlanFrame plan = make_plan(1000, 0.0, 0.0);
    double age = -1.0;
    char why[128];
    CHECK(qss_plan_validate(&plan, 1000, 0.0, 0.0, QSS_TRACK_LENGTH_M, &age,
                            why, sizeof(why)) == 0);
    CHECK(age == 0.0);
    return 0;
}

static int test_validate_rejects(void)
{
    QssPlanFrame base = make_plan(1000, 0.0, 0.0);
    double age = 0.0;
    char why[128];

    QssPlanFrame expired = base;
    CHECK(qss_plan_validate(&expired, 1000 + 400LL * QSS_NS_PER_MS, 0.0, 0.0,
                            QSS_TRACK_LENGTH_M, &age, why, sizeof(why)) != 0);

    QssPlanFrame nan_plan = base;
    nan_plan.points[3].s_ref = NAN;
    CHECK(qss_plan_validate(&nan_plan, 1000, 0.0, 0.0, QSS_TRACK_LENGTH_M,
                            &age, why, sizeof(why)) != 0);

    QssPlanFrame speed = base;
    speed.points[0].v_ref = QSS_MAX_SPEED_MPS + 0.5;
    CHECK(qss_plan_validate(&speed, 1000, 0.0, 0.0, QSS_TRACK_LENGTH_M, &age,
                            why, sizeof(why)) != 0);

    CHECK(qss_plan_validate(&base, 1000, 3.0, 0.0, QSS_TRACK_LENGTH_M, &age,
                            why, sizeof(why)) != 0);

    QssPlanFrame short_plan = base;
    short_plan.point_count = 2;
    CHECK(qss_plan_validate(&short_plan, 1000, 0.0, 0.0, QSS_TRACK_LENGTH_M,
                            &age, why, sizeof(why)) != 0);
    return 0;
}

static int test_fallback_stops(void)
{
    QssSafety safety;
    qss_safety_init(&safety, 5.0, 1.5, 0);
    CHECK(safety.mode == QSS_MODE_FALLBACK);

    QssControlStep step;
    for (int i = 0; i < 300; i++) {
        qss_safety_step(&safety, NULL, 0, 0.0, (int64_t)i * 10 * QSS_NS_PER_MS,
                        0.01, QSS_TRACK_LENGTH_M, &step);
        CHECK(isfinite(step.s) && isfinite(step.v) && isfinite(step.a));
        CHECK(step.v >= 0.0 && step.v <= QSS_MAX_SPEED_MPS);
        CHECK(step.a >= -QSS_MAX_DECEL_MPS2 && step.a <= QSS_MAX_ACCEL_MPS2);
    }
    CHECK(step.mode == QSS_MODE_STOPPED);
    CHECK(step.v <= QSS_STOP_EPS_MPS);
    CHECK(step.s > 5.0);
    CHECK(step.switch_count >= 1);
    return 0;
}

static int test_rearm(void)
{
    QssSafety safety;
    qss_safety_init(&safety, 0.0, 0.0, 0);
    QssPlanFrame plan = make_plan(0, 0.0, 0.0);
    QssControlStep step;

    for (int i = 0; i < 60; i++) {
        qss_safety_step(&safety, &plan, 1, 0.0,
                        (int64_t)i * 10 * QSS_NS_PER_MS, 0.01,
                        QSS_TRACK_LENGTH_M, &step);
    }
    CHECK(safety.mode == QSS_MODE_AI);

    qss_safety_step(&safety, NULL, 0, 0.0, 600LL * QSS_NS_PER_MS, 0.01,
                    QSS_TRACK_LENGTH_M, &step);
    CHECK(safety.mode == QSS_MODE_FALLBACK ||
          safety.mode == QSS_MODE_STOPPED);

    for (int i = 0; i < 70; i++) {
        qss_safety_step(&safety, &plan, 1, 0.0,
                        (610LL + (int64_t)i * 10) * QSS_NS_PER_MS, 0.01,
                        QSS_TRACK_LENGTH_M, &step);
    }
    CHECK(safety.mode == QSS_MODE_AI);
    CHECK(safety.switch_count >= 3);
    return 0;
}

static int test_mailbox_dead_writer(void)
{
    QssPlanMailbox mailbox;
    memset(&mailbox, 0, sizeof(mailbox));

    QssPlanFrame first = make_plan(1000, 0.0, 0.0);
    first.seq = 11;
    qss_plan_mailbox_publish(&mailbox, &first);

    QssPlanFrame readback;
    CHECK(qss_plan_mailbox_read(&mailbox, &readback) == 0);
    CHECK(readback.seq == 11);

    /* Simulate a writer killed halfway through copying the inactive slot.
     * The published word still points at the previous complete slot.
     */
    const uint32_t active = (uint32_t)(mailbox.word & 1u);
    const uint32_t inactive = active ^ 1u;
    memset(&mailbox.frames[inactive], 0xA5, sizeof(mailbox.frames[inactive]));

    CHECK(qss_plan_mailbox_read(&mailbox, &readback) == 0);
    CHECK(readback.seq == 11);

    QssPlanFrame second = make_plan(2000, 0.0, 0.0);
    second.seq = 12;
    qss_plan_mailbox_publish(&mailbox, &second);
    CHECK(qss_plan_mailbox_read(&mailbox, &readback) == 0);
    CHECK(readback.seq == 12);
    return 0;
}

static int test_probe_hysteresis(void)
{
    QssProbe probe;
    memset(&probe, 0, sizeof(probe));
    probe.ready = 1;
    probe.calibrated = 1;
    probe.threshold_us = 50.0;
    probe.verbose = 0;

    int changed = 0;
    for (int i = 0; i < 3; i++) {
        qss_probe_update(&probe, 60.0, &changed);
    }
    CHECK(probe.pressure == 1);
    for (int i = 0; i < 3; i++) {
        qss_probe_update(&probe, 30.0, &changed);
    }
    CHECK(probe.pressure == 0);
    return 0;
}

int main(void)
{
    int failures = 0;
    failures += test_interp();
    failures += test_validate_valid();
    failures += test_validate_rejects();
    failures += test_fallback_stops();
    failures += test_rearm();
    failures += test_mailbox_dead_writer();
    failures += test_probe_hysteresis();
    if (failures == 0) {
        (void)printf("all safety tests passed\n");
        return 0;
    }
    (void)fprintf(stderr, "%d test group(s) failed\n", failures);
    return 1;
}
