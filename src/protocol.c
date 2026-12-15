#include "protocol.h"

#include <errno.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

const char *qss_mode_name(uint32_t mode)
{
    switch (mode) {
    case QSS_MODE_BOOT:
        return "BOOT";
    case QSS_MODE_AI:
        return "AI";
    case QSS_MODE_FALLBACK:
        return "FALLBACK";
    case QSS_MODE_STOPPED:
        return "STOPPED";
    default:
        return "UNKNOWN";
    }
}

static void set_why(char *why, size_t why_len, const char *text)
{
    if (why != NULL && why_len > 0) {
        (void)snprintf(why, why_len, "%s", text);
    }
}

int qss_plan_interp(const QssPlanFrame *plan, double age_s,
                    double *s_ref, double *v_ref, double *a_ref)
{
    if (plan == NULL || plan->point_count < 2 ||
        plan->point_count > QSS_PLAN_MAX_POINTS) {
        return -1;
    }
    if (!isfinite(age_s) || age_s < 0.0) {
        return -1;
    }

    const double last_t = plan->points[plan->point_count - 1].t_s;
    if (age_s > last_t) {
        return -1;
    }

    for (uint32_t i = 0; i + 1 < plan->point_count; i++) {
        const QssPlanPoint *p0 = &plan->points[i];
        const QssPlanPoint *p1 = &plan->points[i + 1];
        if (age_s <= p1->t_s) {
            const double span = p1->t_s - p0->t_s;
            if (span <= 0.0) {
                return -1;
            }
            const double f = (age_s - p0->t_s) / span;
            if (s_ref != NULL) {
                *s_ref = p0->s_ref + f * (p1->s_ref - p0->s_ref);
            }
            if (v_ref != NULL) {
                *v_ref = p0->v_ref + f * (p1->v_ref - p0->v_ref);
            }
            if (a_ref != NULL) {
                *a_ref = p0->a_ref + f * (p1->a_ref - p0->a_ref);
            }
            return 0;
        }
    }

    const QssPlanPoint *last = &plan->points[plan->point_count - 1];
    if (s_ref != NULL) {
        *s_ref = last->s_ref;
    }
    if (v_ref != NULL) {
        *v_ref = last->v_ref;
    }
    if (a_ref != NULL) {
        *a_ref = last->a_ref;
    }
    return 0;
}

int qss_plan_validate(const QssPlanFrame *plan, int64_t now_ns,
                      double current_s, double current_v, double track_len,
                      double *age_s_out, char *why, size_t why_len)
{
    if (age_s_out != NULL) {
        *age_s_out = 0.0;
    }
    if (why != NULL && why_len > 0) {
        why[0] = '\0';
    }

    if (plan == NULL) {
        set_why(why, why_len, "null plan");
        return -1;
    }
    if (plan->magic != QSS_PLAN_MAGIC || plan->version != QSS_PROTOCOL_VERSION ||
        plan->struct_size != sizeof(QssPlanFrame)) {
        set_why(why, why_len, "bad header");
        return -1;
    }
    if (plan->point_count < 2 || plan->point_count > QSS_PLAN_MAX_POINTS) {
        set_why(why, why_len, "bad point count");
        return -1;
    }
    if (plan->produced_ns <= 0 || plan->valid_until_ns <= plan->produced_ns) {
        set_why(why, why_len, "bad timestamps");
        return -1;
    }
    if (plan->valid_until_ns - plan->produced_ns > 1500LL * QSS_NS_PER_MS) {
        set_why(why, why_len, "validity horizon too long");
        return -1;
    }
    if (now_ns < plan->produced_ns - QSS_NS_PER_MS) {
        set_why(why, why_len, "plan from the future");
        return -1;
    }
    if (now_ns > plan->valid_until_ns) {
        set_why(why, why_len, "plan expired");
        return -1;
    }

    const double age_s = (double)(now_ns - plan->produced_ns) /
                         (double)QSS_NS_PER_SEC;
    if (age_s_out != NULL) {
        *age_s_out = age_s;
    }

    const double first_t = plan->points[0].t_s;
    const double last_t = plan->points[plan->point_count - 1].t_s;
    if (fabs(first_t) > 0.001) {
        set_why(why, why_len, "plan does not start at t=0");
        return -1;
    }
    if (last_t < 0.8 || last_t > QSS_PLAN_HORIZON_S + 0.01) {
        set_why(why, why_len, "bad plan horizon");
        return -1;
    }
    if (age_s > last_t) {
        set_why(why, why_len, "age beyond horizon");
        return -1;
    }

    for (uint32_t i = 0; i < plan->point_count; i++) {
        const QssPlanPoint *p = &plan->points[i];
        if (!isfinite(p->t_s) || !isfinite(p->s_ref) ||
            !isfinite(p->v_ref) || !isfinite(p->a_ref)) {
            set_why(why, why_len, "non-finite point");
            return -1;
        }
        if (i > 0) {
            const QssPlanPoint *prev = &plan->points[i - 1];
            const double dt = p->t_s - prev->t_s;
            if (dt < 0.005 || dt > 0.2) {
                set_why(why, why_len, "bad sample spacing");
                return -1;
            }
            if (p->s_ref + 1e-9 < prev->s_ref) {
                set_why(why, why_len, "position moved backwards");
                return -1;
            }
        }
        if (p->s_ref < 0.0 || p->s_ref > track_len) {
            set_why(why, why_len, "position outside track");
            return -1;
        }
        if (p->v_ref < 0.0 || p->v_ref > QSS_MAX_SPEED_MPS) {
            set_why(why, why_len, "speed outside bounds");
            return -1;
        }
        if (p->a_ref < -QSS_MAX_ACCEL_MPS2 || p->a_ref > QSS_MAX_ACCEL_MPS2) {
            set_why(why, why_len, "acceleration outside bounds");
            return -1;
        }
    }

    double s_at_age = 0.0;
    double v_at_age = 0.0;
    if (qss_plan_interp(plan, age_s, &s_at_age, &v_at_age, NULL) != 0) {
        set_why(why, why_len, "cannot interpolate plan");
        return -1;
    }

    const double s_tol = 0.25 + 0.15 * (current_v > 0.0 ? current_v : 0.0);
    if (fabs(s_at_age - current_s) > s_tol) {
        set_why(why, why_len, "plan start does not match current position");
        return -1;
    }
    if (fabs(v_at_age - current_v) > 0.5) {
        set_why(why, why_len, "plan start does not match current speed");
        return -1;
    }

    return 0;
}

void qss_plan_mailbox_publish(QssPlanMailbox *mb, const QssPlanFrame *frame)
{
    if (mb == NULL || frame == NULL) {
        return;
    }
    const uint64_t word = __atomic_load_n(&mb->word, __ATOMIC_ACQUIRE);
    const uint32_t active = (uint32_t)(word & 1u);
    const uint32_t next = active ^ 1u;

    /* Only one writer exists. The reader never reads this inactive slot. */
    memcpy(&mb->frames[next], frame, sizeof(*frame));
    __atomic_thread_fence(__ATOMIC_RELEASE);

    const uint64_t generation = (word >> 1) + 1u;
    __atomic_store_n(&mb->word, (generation << 1) | next, __ATOMIC_RELEASE);
}

int qss_plan_mailbox_read(const QssPlanMailbox *mb, QssPlanFrame *out)
{
    if (mb == NULL || out == NULL) {
        return -EINVAL;
    }
    for (int attempt = 0; attempt < 8; attempt++) {
        const uint64_t w1 = __atomic_load_n(&mb->word, __ATOMIC_ACQUIRE);
        const uint32_t active = (uint32_t)(w1 & 1u);
        memcpy(out, &mb->frames[active], sizeof(*out));
        __atomic_thread_fence(__ATOMIC_ACQUIRE);
        const uint64_t w2 = __atomic_load_n(&mb->word, __ATOMIC_ACQUIRE);
        if (w1 == w2) {
            return 0;
        }
    }
    return -EBUSY;
}

void qss_state_mailbox_publish(QssStateMailbox *mb, const QssStateFrame *frame)
{
    if (mb == NULL || frame == NULL) {
        return;
    }
    const uint64_t word = __atomic_load_n(&mb->word, __ATOMIC_ACQUIRE);
    const uint32_t active = (uint32_t)(word & 1u);
    const uint32_t next = active ^ 1u;

    memcpy(&mb->frames[next], frame, sizeof(*frame));
    __atomic_thread_fence(__ATOMIC_RELEASE);

    const uint64_t generation = (word >> 1) + 1u;
    __atomic_store_n(&mb->word, (generation << 1) | next, __ATOMIC_RELEASE);
}

int qss_state_mailbox_read(const QssStateMailbox *mb, QssStateFrame *out)
{
    if (mb == NULL || out == NULL) {
        return -EINVAL;
    }
    for (int attempt = 0; attempt < 8; attempt++) {
        const uint64_t w1 = __atomic_load_n(&mb->word, __ATOMIC_ACQUIRE);
        const uint32_t active = (uint32_t)(w1 & 1u);
        memcpy(out, &mb->frames[active], sizeof(*out));
        __atomic_thread_fence(__ATOMIC_ACQUIRE);
        const uint64_t w2 = __atomic_load_n(&mb->word, __ATOMIC_ACQUIRE);
        if (w1 == w2) {
            return 0;
        }
    }
    return -EBUSY;
}
