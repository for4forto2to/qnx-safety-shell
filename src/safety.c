#include "safety.h"

#include <math.h>

#define QSS_KV 1.0
#define QSS_KS 0.25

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

void qss_safety_init(QssSafety *st, double s0, double v0, int64_t now_ns)
{
    if (st == NULL) {
        return;
    }
    st->mode = (v0 > QSS_STOP_EPS_MPS) ? QSS_MODE_FALLBACK : QSS_MODE_BOOT;
    st->switch_count = 0;
    st->valid_since_set = 0;
    st->valid_since_ns = 0;
    st->fallback_start_ns = now_ns;
    st->s = s0;
    st->v = v0;
    st->a = 0.0;
    st->s_ref = s0;
    st->v_ref = v0;
    st->plan_age_s = 0.0;
    st->fallback_elapsed_s = 0.0;
}

static void enter_fallback(QssSafety *st, int64_t now_ns)
{
    st->mode = QSS_MODE_FALLBACK;
    st->fallback_start_ns = now_ns;
    st->valid_since_set = 0;
    st->switch_count++;
}

void qss_safety_step(QssSafety *st, const QssPlanFrame *plan, int plan_valid,
                     double plan_age_s, int64_t now_ns, double dt,
                     double track_len, QssControlStep *out)
{
    if (st == NULL || out == NULL) {
        return;
    }

    const uint32_t prev_mode = st->mode;
    int plan_ok = (plan_valid && plan != NULL);

    if (plan_ok) {
        if (st->mode == QSS_MODE_AI) {
            st->valid_since_set = 0;
        } else {
            if (!st->valid_since_set) {
                st->valid_since_set = 1;
                st->valid_since_ns = now_ns;
            }
            if (now_ns - st->valid_since_ns >=
                (int64_t)QSS_REARM_MS * QSS_NS_PER_MS) {
                st->mode = QSS_MODE_AI;
                st->valid_since_set = 0;
                st->switch_count++;
            }
        }
    } else {
        st->valid_since_set = 0;
        if (st->mode == QSS_MODE_AI) {
            if (st->v <= QSS_STOP_EPS_MPS) {
                st->mode = QSS_MODE_STOPPED;
                st->fallback_start_ns = now_ns;
                st->switch_count++;
            } else {
                enter_fallback(st, now_ns);
            }
        } else if (st->mode == QSS_MODE_BOOT && st->v > QSS_STOP_EPS_MPS) {
            enter_fallback(st, now_ns);
        }
    }

    double s_ref = st->s;
    double v_ref = st->v;
    double a_ref = 0.0;

    if (st->mode == QSS_MODE_AI && plan_ok) {
        if (qss_plan_interp(plan, plan_age_s, &s_ref, &v_ref, &a_ref) != 0) {
            plan_ok = 0;
            st->valid_since_set = 0;
            if (st->v <= QSS_STOP_EPS_MPS) {
                st->mode = QSS_MODE_STOPPED;
                st->fallback_start_ns = now_ns;
                st->switch_count++;
            } else {
                enter_fallback(st, now_ns);
            }
        }
    }

    double a_des;
    if (st->mode == QSS_MODE_AI && plan_ok) {
        a_des = a_ref + QSS_KV * (v_ref - st->v) +
                QSS_KS * (s_ref - st->s);
        a_des = clamp_double(a_des, -QSS_MAX_ACCEL_MPS2, QSS_MAX_ACCEL_MPS2);
    } else if (st->mode == QSS_MODE_FALLBACK ||
               (st->mode == QSS_MODE_BOOT && st->v > QSS_STOP_EPS_MPS)) {
        a_des = -QSS_FALLBACK_DECEL_MPS2;
    } else {
        a_des = 0.0;
    }

    const double max_da = QSS_MAX_JERK_MPS3 * dt;
    double a_new = st->a;
    if (a_des > a_new + max_da) {
        a_new += max_da;
    } else if (a_des < a_new - max_da) {
        a_new -= max_da;
    } else {
        a_new = a_des;
    }
    a_new = clamp_double(a_new, -QSS_MAX_DECEL_MPS2, QSS_MAX_ACCEL_MPS2);

    double v_new = st->v + a_new * dt;
    if (v_new < 0.0) {
        v_new = 0.0;
        a_new = 0.0;
    } else if (v_new > QSS_MAX_SPEED_MPS) {
        v_new = QSS_MAX_SPEED_MPS;
        a_new = 0.0;
    }

    double s_new = st->s + 0.5 * (st->v + v_new) * dt;
    if (s_new < 0.0) {
        s_new = 0.0;
        v_new = 0.0;
        a_new = 0.0;
    } else if (s_new >= track_len) {
        s_new = track_len;
        v_new = 0.0;
        a_new = 0.0;
    }

    st->s = s_new;
    st->v = v_new;
    st->a = a_new;

    if (st->mode == QSS_MODE_FALLBACK && st->v <= QSS_STOP_EPS_MPS) {
        st->mode = QSS_MODE_STOPPED;
        st->switch_count++;
    }

    st->s_ref = s_ref;
    st->v_ref = v_ref;
    st->plan_age_s = (plan_ok && st->mode == QSS_MODE_AI) ? plan_age_s : 0.0;
    st->fallback_elapsed_s = 0.0;
    if (st->mode == QSS_MODE_FALLBACK || st->mode == QSS_MODE_STOPPED) {
        const double elapsed =
            (double)(now_ns - st->fallback_start_ns) / (double)QSS_NS_PER_SEC;
        st->fallback_elapsed_s = elapsed > 0.0 ? elapsed : 0.0;
    }

    out->s = st->s;
    out->v = st->v;
    out->a = st->a;
    out->s_ref = st->s_ref;
    out->v_ref = st->v_ref;
    out->plan_age_s = st->plan_age_s;
    out->fallback_elapsed_s = st->fallback_elapsed_s;
    out->mode = st->mode;
    out->switch_count = st->switch_count;
    out->plan_ok = plan_ok;
    out->switched = (st->mode != prev_mode) ? 1 : 0;
}
