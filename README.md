# QNX 8.0 Deterministic Safety Shell

**AI proposes. The QNX safety shell disposes.**

A process-isolated safety shell that lets an unreliable AI planner propose
trajectories while a 100 Hz QNX 8.0 executor validates every plan and owns the
fallback.

[QNX Global Hackathon 2026](https://qnx.devpost.com/) · [Devpost project](https://devpost.com/software/qnx-8-0-deterministic-safety-shell) · [GitHub](https://github.com/for4forto2to/qnx-safety-shell) ·
Category recommendation: **Automotive & Mobility** · **QNX 8.0** · **MIT License**

| Demo video | Core A/B result |
| --- | --- |
| [![Watch the 2:12 demo](video/thumbnail_1280x720.jpg)](https://youtu.be/XG_zb78IxGU) | ![Inline baseline to QNX safety shell comparison](docs/assets/qnx-ab.png) |

The demo is a data-driven motion-graphics replay of captured QNX telemetry; it
is not a live screen recording.

## 30 seconds to understand

```mermaid
flowchart LR
    P["Untrusted AI planner<br/>CPU 0 · 20 Hz"] -->|latest complete plan| M[("Lock-free mailbox")]
    M -->|process boundary| E["QNX 8.0 safety shell<br/>CPU 3 · 100 Hz"]
    E -->|validated command| V["Vehicle / plant"]
    E -.->|invalid · stale · frozen · dead| F["Local constant-deceleration fallback"]
    F --> V
```

The planner never supplies the emergency trajectory. The executor rejects a
plan as a whole, enters fallback, and re-arms only after a valid-plan window.
The QNX platform layer uses `ThreadCtl` CPU affinity, `SCHED_FIFO` priority 90,
and `mlockall`.

| Metric | Inline baseline | QNX 8.0 safety shell |
|---|---:|---:|
| Control cycles | 1,000 | **1,400** |
| Deadline misses | 1 | **0** |
| Lost control periods | **200** | **0** |
| Worst wake-late | 2.00 s | **1.72 ms** |
| Wake-late P99 | 883.8 µs | **772.4 µs** |
| Platform mask | 0x7 | **0x7** (affinity · SCHED_FIFO · mlockall) |

The QNX inline baseline was recorded with its 2 s stall at 5 s so the A/B fault
window aligns with the QNX failover freeze. QNX measurements are guest
timings on QSTI for QEMU, not silicon timing.

## One-click reproduction

```bash
make verify
source ~/qnx800/qnxsdp-env.sh && make -f Makefile.qnx
# inside QSTI: copy bin-qnx/* and qnx/run_demo.sh, then run `sudo sh run_demo.sh`
```

`make verify` rebuilds the C sources and reruns the Linux/WSL2 failover,
baseline, and contention checks, then validates the saved QNX 8.0 evidence.
QSTI copy/launch details are in [docs/QNX_SETUP.md](docs/QNX_SETUP.md).

## QNX 8.0 result

- QNX SDP 8.0 `qcc` (GCC 12.2.0) build.
- QSTI for QEMU, headless QEMU 10.2.1 with KVM.
- **1,400** control cycles, **0** deadline misses.
- Injected fault sequence: invalid plan, planner freeze, resume, SIGKILL.
- **200** control periods lost for the inline baseline on the same 2 s stall.
- Platform mask `0x7`: CPU affinity, `SCHED_FIFO`, `mlockall`.

QNX reports:

- [QNX 8.0 failover report](results/qnx_failover/report.html)
- [QNX 8.0 inline-baseline report](results/qnx_baseline/report.html)
- [QNX run details](docs/QNX_RESULTS.md)
- [Architecture](docs/ARCHITECTURE.md)

## What is and is not claimed

- The current planner is a **deterministic adversarial mock**, not a real LLM.
  It is used to inject late, wrong, and dead-planner faults at the trust
  boundary. The shell is planner-agnostic.
- The QNX runtime is a **guest measurement on QEMU**. The project does not claim
  silicon memory-bus behavior, cycle-accurate L3 timing, or a hard real-time
  hardware guarantee.
- The optional synthetic contention probe is a diagnostic mechanism, not a
  safety dependency.

### Technical scope and reviewer clarifications

- The console's `platform_mask=0x7` is a **capability bitmask**
  (`QSS_PLATFORM_AFFINITY|RT|MLOCK`), not a CPU runmask. The actual QNX CPU
  runmask is `1ULL << cpu`; the executor is bound to CPU 3 and the planner to
  CPU 0. `results/qnx_failover/ready.txt` records `cpu=3` and `priority=90`.
- The shared-memory mailbox is **not a seqlock**. A SIGKILLed writer cannot
  make the reader spin on an odd sequence word. The reader currently uses a
  bounded eight-attempt generation check and returns `-EBUSY` if it cannot
  obtain a stable copy; the executor treats that as "no plan" and enters
  fallback. A single-attempt read is a possible future WCET hardening.
- The fallback is a **1-D constant-deceleration stop along the known track**.
  It is not an obstacle-aware reachability tube or a CBF; the
  `rt_tube_executor` name predates that future safety-tube design. A real
  automotive deployment also needs an external hardware watchdog and
  deterministic CAN/Ethernet output, which this software-in-the-loop prototype
  does not claim.
- The QNX evidence is a **14 s / 1,400-cycle** guest run on QSTI for QEMU,
  not a long-duration production stress test. The repository's `make verify`
  covers the functional fault sequence; longer high-load runs remain future
  work.

## Submission package

- [Devpost copy](docs/SUBMISSION_COPY.md) — elevator pitch, inspiration, build
  story, challenges, built-with, and YouTube copy.
- [Submission checklist](docs/SUBMISSION_CHECKLIST.md).
- [Video metadata](video/metadata.md) and [voiceover](video/voiceover.md).
- [Video thumbnail](video/thumbnail_1280x720.jpg).

## Repository layout

```text
src/                 C sources: executor, planner, protocol, safety, telemetry
tests/               validation, interpolation, fallback, and re-arm tests
tools/               scenario harness, report renderer, verification
qnx/                 QNX host readiness, setup, and in-guest run scripts
results/             final QNX reports, baselines, telemetry, summaries
docs/                architecture, QNX setup/results, submission copy
video/               thumbnail, voiceover script, video metadata
```

## License

MIT for the code in this repository. QNX and BlackBerry QNX are trademarks of
BlackBerry Limited. QNX SDP binaries, QSTI images, license keys, and model
weights are not distributed here.
