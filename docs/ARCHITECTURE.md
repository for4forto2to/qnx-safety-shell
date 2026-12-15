# Architecture: deterministic safety shell for an unreliable planner

## One-sentence claim

On a deterministic real-time base, an untrusted AI planner can be late, killed,
or wrong without blocking a 100 Hz control loop, because the executor owns the
safety envelope, the fallback trajectory, and every mode transition.

## Trust boundary

```
┌─────────────────────────────┐
│ planner (untrusted, core 0) │  20 Hz, 1.5 s look-ahead
│ may freeze / die / be wrong │  no authority over fallback
└──────────────┬──────────────┘
               │ shared-memory mailbox (latest complete plan)
               ▼
┌─────────────────────────────┐
│ rt_tube_executor (trusted)  │  100 Hz, SCHED_FIFO, core 3
│ validate → track / fallback │  mlockall, no hot-path malloc
│ local stop trajectory       │  owns all mode transitions
└──────────────┬──────────────┘
               ▼
        commanded speed/acceleration
```

The planner is a **sensor of suggestions**, not a branch of government. It can
propose where to go; it cannot define what "safe" means, supply the emergency
trajectory, or decide when to re-arm.

This is intentionally different from a design where the AI computes both the
primary path and the emergency path. If the AI is untrusted and then killed,
the last thing it supplied must not be the only thing standing between the
plant and an unsafe state. The executor therefore has a local fallback that
does not depend on any planner output.

## Process and timing model

### planner (`mock_planner`)

- Updates at 20 Hz.
- Reads the executor's published state, builds a 1.5 s plan, and publishes it.
- Can be frozen with `SIGSTOP`, resumed with `SIGCONT`, killed with `SIGKILL`,
  or made to publish a deliberately invalid plan.
- Runs without real-time priority. It is not trusted to be punctual.

### executor (`rt_tube_executor`)

- 100 Hz, absolute monotonic deadlines, one control thread.
- Tries `SCHED_FIFO` priority 90, pins itself to CPU 3, and calls `mlockall`.
- The control path reads one complete plan, validates it, updates the local
  plant model, publishes state, and enqueues one telemetry record.
- The telemetry writer is a separate, non-real-time thread with a preallocated
  ring buffer. Nothing in the control path waits for disk I/O, a console, or
  the planner.
- The control path performs no dynamic allocation. The last allocation happens
  during process startup, before the first deadline.

## Communication: a mailbox, not a blocking rendezvous

The QNX message-passing APIs (`MsgSend` / `MsgReceive` / `MsgReply`) are a good
fit for a request/response gateway, but a blocking `MsgSend` in a 100 Hz
control thread would couple the executor's deadline to the planner's
readiness. The MVP therefore uses a shared-memory plan mailbox:

```
struct QssPlanMailbox {
    uint64_t word;              // low bit: active buffer; upper 63: generation
    QssPlanFrame frames[2];
};
```

The writer fills the inactive buffer, then publishes a new 64-bit word with a
release store. The reader copies the active buffer, re-reads the word, and
retries if the generation changed. If the planner is killed while writing, the
word is untouched and the last complete buffer remains readable. The reader
uses a bounded retry count; if it cannot get a stable copy, it treats the plan
as invalid and falls back. It never spins forever on a dead writer.

This protocol is deliberately not a seqlock. A seqlock's odd sequence number
would let a SIGKILLed writer make the reader spin forever, which is exactly the
kind of coupling a safety shell must avoid.

For a QNX-specific demonstration, a separate ingress gateway can use
`MsgSend`/`MsgReceive` to accept planner messages and then publish into this
mailbox. The safety property does not depend on the gateway being real-time;
it depends on the executor never blocking on it. The QNX target build is
verified with `qcc` through `Makefile.qnx`; the runtime was verified on the
QSTI for QEMU (see [QNX_RESULTS.md](QNX_RESULTS.md)).

## Plan validation

`qss_plan_validate()` rejects the whole plan unless all of these hold:

- valid magic/version/size and point count;
- timestamps consistent with `now`, and a bounded freshness window;
- enough look-ahead horizon (at least 0.8 s);
- sample spacing in a sane range;
- finite values everywhere;
- position is non-decreasing and inside the track;
- speed and acceleration are inside the configured envelope;
- the plan's interpolated state at its current age is close to the executor's
  current state.

The executor never repairs an untrusted plan. "Clamp the bad AI output" is a
hidden policy decision; "reject and fall back" is auditable.

## Mode machine

```
BOOT ──valid plan for 500 ms──▶ AI
  │                             │
  │                          invalid / stale / dead
  │                             ▼
  └──speed > 0? ────────────▶ FALLBACK ──speed = 0──▶ STOPPED
                                 ▲                      │
                                 └──valid plan for 500 ms┘
```

The re-arm window is 500 ms. It prevents a transient valid frame from
immediately handing control back to a planner that is still failing. Each
injected fault should produce one fallback entry, one stop, and at most one
controlled re-arm; there is no fallback/AI chatter.

## Fallback

The fallback is a local constant-deceleration stop along the known track, with
an acceleration slew limit. It does not consume any planner-supplied emergency
trajectory. The jerk limit makes the transition from AI to fallback continuous
in speed and bounded in acceleration.

The current MVP is one-dimensional: arc length along a fixed track. The trust
boundary, validation, mailbox, mode machine, and fallback are dimension
agnostic. Lateral/longitudinal 2-D dynamics and a real vehicle model are
future work; keeping the MVP one-dimensional makes the timing and failover
evidence auditable.

## What is verified today

Both WSL2/Linux and QNX 8.0 on QSTI were run:

- WSL2/Linux: 1200 control cycles, 0 missed deadlines, wake-late P99 62.9 µs,
  compute P99 2.6 µs;
- QNX 8.0 on QSTI: 1400 control cycles, 0 missed deadlines, wake-late P99
  772.4 µs, compute P99 22.7 µs, platform mask `0x7`;
- injected invalid plan, planner freeze, and planner kill all produced a
  fallback entry and a stop; no fault produced fallback/AI chatter.

These numbers are guest-observed. They say that the mechanism runs and that
the executor is not blocked by the planner. They do **not** characterize
silicon timing, L3, or memory-controller bandwidth.

The inline baseline (`make baseline`) puts the same planning work in the
control thread and injects the same 2 s stall. It loses 200 periods and sees a
2.0 s wake-late spike, because there is no separate process left to run the
fallback. The contrast is the reason the process boundary exists.

## Roadmap

1. QNX SDP 8.0 + QSTI for QEMU, `Makefile.qnx`, and the QNX guest run are done
   in this workspace; see [QNX_RESULTS.md](QNX_RESULTS.md).
2. Optional: a quantized model or tensor workload as an additional planner
   source. It is not a prerequisite for the safety claim.
3. Optional: a true 2-D lateral/kinematic vehicle model. The report's Canvas
   animation is a fixed 2-D visualization mapping of the 1-D arc-length
   telemetry, not a second physics simulation.
