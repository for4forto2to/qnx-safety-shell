# AGENTS.md

This repository is a deterministic safety-shell prototype. Treat the trust
boundary as the product; do not trade it away for demo convenience.

## Build and test

```bash
make
make test
make verify
python3 tools/run_scenario.py --outdir results
```

QNX target (requires QNX SDP 8.0):

```bash
source ~/qnx800/qnxsdp-env.sh
make -f Makefile.qnx
```

## Invariants

1. The planner is untrusted. The executor must never depend on planner-provided
   fallback/emergency data.
2. The 100 Hz control thread must not block on the planner, disk, console, or
   network.
3. The control path must not call `malloc`, `fopen`, `printf`, JSON
   serialization, or any unbounded operation. Allocate at startup.
4. Only the executor may publish state. Only the planner may publish plans.
   The shared-memory mailboxes are single-writer.
5. Plans are accepted or rejected as a whole. Do not silently clamp an
   untrusted plan; rejection is auditable and triggers fallback.
6. The executor owns the fallback trajectory and the re-arm decision.
7. Do not add Linux-only syscalls to shared code. Use the `__QNX__` guards in
   `src/platform.c`; keep the rest POSIX.
8. Do not claim QNX silicon timing, L3 bandwidth, or memory-controller
   behavior from QEMU measurements. Label virtual-platform fault injection as
   such.
9. Every safety claim needs a measurement or a test. Add a test before adding
   a new mode transition.
10. Do not add a real LLM/tensor workload until the mock fault-injection path
    and the mode machine are green.
11. The contention probe and backpressure signal are diagnostics. The safety
    case must not depend on the planner honoring backpressure.

## Key files

- `src/protocol.c`: mailbox, plan validation, interpolation.
- `src/safety.c`: mode machine, local fallback, jerk-limited plant update.
- `src/rt_tube_executor.c`: 100 Hz trusted process.
- `src/mock_planner.c`: untrusted process and fault injection.
- `src/platform.c`: affinity, `SCHED_FIFO`, `mlockall`, monotonic time.
- `src/probe.c`: pointer-chase contention probe and backpressure hysteresis.
- `tools/run_scenario.py`: host-side adversarial scenario.
- `tools/run_contention.py`: synthetic memory-contention experiment.
- `tools/make_report.py`: self-contained HTML/SVG report.

## Review checklist

- Does the change preserve non-blocking plan handoff?
- Can a SIGKILLed planner leave the executor spinning?
- Can a bad but alive planner still cause fallback?
- Is every new allocation outside the control loop?
- Does the mode machine still avoid fallback/AI chatter?
- Are new claims backed by telemetry or a test?
