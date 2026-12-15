#ifndef QSS_PROTOCOL_H
#define QSS_PROTOCOL_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define QSS_SHM_MAGIC 0x51535348u   /* "QSSH" */
#define QSS_PLAN_MAGIC 0x5153504Cu  /* "QSPL" */
#define QSS_STATE_MAGIC 0x51535354u /* "QSST" */
#define QSS_PROTOCOL_VERSION 2u

#define QSS_NS_PER_SEC 1000000000LL
#define QSS_NS_PER_MS 1000000LL

#define QSS_PLAN_MAX_POINTS 64
#define QSS_PLAN_HZ 20
#define QSS_PLAN_DT_S 0.05
#define QSS_PLAN_HORIZON_S 1.5
#define QSS_PLAN_HORIZON_POINTS 31

#define QSS_PLAN_FRESH_MS 300
#define QSS_REARM_MS 500

#define QSS_TRACK_LENGTH_M 30.0
#define QSS_MAX_SPEED_MPS 2.0
#define QSS_MAX_ACCEL_MPS2 1.2
#define QSS_MAX_DECEL_MPS2 1.8
#define QSS_MAX_JERK_MPS3 8.0
#define QSS_FALLBACK_DECEL_MPS2 1.5
#define QSS_STOP_EPS_MPS 0.01

#define QSS_CONTROL_HZ 100
#define QSS_CONTROL_PERIOD_NS (QSS_NS_PER_SEC / QSS_CONTROL_HZ)
#define QSS_DEADLINE_TOLERANCE_NS QSS_NS_PER_MS

#define QSS_TELEMETRY_RING 8192

typedef enum {
    QSS_MODE_BOOT = 0,
    QSS_MODE_AI = 1,
    QSS_MODE_FALLBACK = 2,
    QSS_MODE_STOPPED = 3
} QssMode;

/* A single point of the planner's 1.5 s look-ahead trajectory.
 * s_ref is arc length on the fixed demo track, not a 2-D pose.
 * The executor owns the final speed and acceleration command.
 */
typedef struct {
    double t_s;
    double s_ref;
    double v_ref;
    double a_ref;
} QssPlanPoint;

typedef struct {
    uint32_t magic;
    uint16_t version;
    uint16_t reserved0;
    uint64_t seq;
    int64_t produced_ns;
    int64_t valid_until_ns;
    uint32_t point_count;
    uint32_t flags;
    uint64_t struct_size;
    QssPlanPoint points[QSS_PLAN_MAX_POINTS];
} QssPlanFrame;

typedef struct {
    uint32_t magic;
    uint16_t version;
    uint16_t reserved0;
    uint64_t seq;
    int64_t time_ns;
    double s;
    double v;
    double a;
    uint32_t mode;
    uint32_t plan_ok;
    uint64_t plan_seq;
    double plan_age_s;
    uint32_t switch_count;
    uint32_t backpressure;
    uint64_t struct_size;
} QssStateFrame;

/* The low bit of word is the active buffer; the upper 63 bits are a
 * generation counter. A dead writer leaves word untouched, so the last
 * complete buffer remains readable. This is deliberately not a seqlock:
 * an untrusted planner may be SIGKILLed while writing, and the executor
 * must never spin forever on an odd sequence number.
 */
typedef struct {
    uint64_t word;
    QssPlanFrame frames[2];
} QssPlanMailbox;

typedef struct {
    uint64_t word;
    QssStateFrame frames[2];
} QssStateMailbox;

typedef struct {
    uint32_t magic;
    uint32_t version;
    uint64_t struct_size;
    QssPlanMailbox plan;
    QssStateMailbox state;
} QssShared;

const char *qss_mode_name(uint32_t mode);

int qss_plan_interp(const QssPlanFrame *plan, double age_s,
                    double *s_ref, double *v_ref, double *a_ref);

/* Checks protocol shape, freshness and kinematic sanity. A plan that
 * fails this check must be rejected as a whole; the executor does not
 * "repair" untrusted input.
 */
int qss_plan_validate(const QssPlanFrame *plan, int64_t now_ns,
                      double current_s, double current_v, double track_len,
                      double *age_s_out, char *why, size_t why_len);

void qss_plan_mailbox_publish(QssPlanMailbox *mb, const QssPlanFrame *frame);
int qss_plan_mailbox_read(const QssPlanMailbox *mb, QssPlanFrame *out);
void qss_state_mailbox_publish(QssStateMailbox *mb, const QssStateFrame *frame);
int qss_state_mailbox_read(const QssStateMailbox *mb, QssStateFrame *out);

#ifdef __cplusplus
}
#endif

#endif
