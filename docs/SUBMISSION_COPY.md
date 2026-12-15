# Devpost submission copy

Copy the plain-text blocks below into the Devpost form.

Suggested category: **Automotive & Mobility**.  
If the form offers a low-level category, the project is user-space safety
software, not a QNX driver/DDK submission.

## Elevator Pitch

```text
AI planners are probabilistic. A 100 Hz safety shell cannot be. We isolate the
planner in an untrusted process, keep the QNX 8.0 executor on CPU 3 at
100 Hz, and let it validate every plan and own a local fallback. In the QNX
guest run, 1,400 control cycles with injected invalid plans, a planner freeze,
and a SIGKILL produced zero deadline misses.
```

## Inspiration

```text
An AI planner can be late, wrong, or dead. When it is coupled directly to a
control loop, a planner freeze becomes a control-loop freeze. We wanted to
make the trust boundary the product, not a coding convention: the planner
should be allowed to propose, while a separate safety shell decides whether
that proposal is safe and what happens when it is not.
```

## What it does

```text
The project is a deterministic safety shell prototype for QNX 8.0. An untrusted
mock planner publishes 1.5 s trajectories over a lock-free double-buffer
mailbox. The 100 Hz QNX executor validates the complete plan, rejects stale or
kinematically invalid input, and falls back to a local constant-deceleration
stop. It re-arms only after a sustained valid-plan window.

We inject three faults: an invalid plan, a planner freeze, and a SIGKILL. The
executor keeps its 100 Hz deadline through all three. In the QNX 8.0 QSTI for
QEMU run, it completed 1,400 control cycles with zero deadline misses and a
P99 wake latency of 772 microseconds. The inline single-process baseline, on
the same two-second stall, lost 200 control periods and produced a 2.00
second worst wake-late.
```

## How we built it

```text
The safety shell is portable C11 with POSIX shared memory. The QNX-specific
platform layer uses ThreadCtl for CPU affinity, SCHED_FIFO priority 90, and
mlockall. The executor runs on CPU 3 at 100 Hz; the planner runs on CPU 0 at
20 Hz. Only the executor publishes vehicle state, and only the planner
publishes plans. Plans are accepted or rejected as a whole; the executor never
clamps untrusted output or consumes an AI-supplied emergency trajectory.

We built and ran the same sources with QNX SDP 8.0 qcc (GCC 12.2.0) in the
Quick Start Target Image for QEMU. The host-side Python tools generate the
adversarial scenario, collect telemetry, and render self-contained HTML/SVG
reports. A CSV-driven Canvas 2D playback visualizes the recorded trajectory
and mode transitions. We also wrote a standalone MIT-licensed verification
harness (make verify) and captured the QNX 8.0 guest telemetry, mode
transitions, and baseline comparison in the repository.
```

## Challenges we ran into

```text
The hard part was not making the planner fast. It was making the executor
provably independent of the planner. A seqlock-style handoff can make the
reader spin forever if the writer is SIGKILLed, so we designed the mailbox as
a latest-complete-plan handoff with no reader wait and no planner-owned
emergency data.

We also had to separate "the planner is alive" from "the plan is safe." An
alive planner can publish a kinematically invalid trajectory, so the executor
validates value, freshness, and consistency before accepting a plan. The
re-arm window is a measured state-machine transition, not a timer that hides
the failure.

Finally, QNX 8.0 was exercised as a guest on QEMU. We labeled those numbers as
guest measurements and did not turn them into silicon memory-bus or
cycle-accurate claims.
```

## Accomplishments we're proud of

```text
- A real QNX 8.0 build and QSTI guest run, not a Linux-only mock.
- 1,400 QNX control cycles with zero deadline misses under invalid-plan,
  freeze, and SIGKILL faults.
- A local fallback that executes without planner output and a controlled
  re-arm after a valid-plan window.
- A measured A/B: 0 lost periods for the QNX safety shell versus 200 lost
  periods for the inline baseline on the same 2 s stall.
- Self-contained, auditable reports with telemetry, mode transitions, and a
  CSV-driven visual replay.
```

## What we learned

```text
The safety claim is about the boundary, not about trusting the model. A
watchdog notices a dead process; this design also rejects a live planner that
is wrong. The useful question is not "is the planner accurate?" but "what can
the executor do without it?" On QNX, process isolation, priority scheduling,
and memory locking make that question testable.
```

## What's next

```text
The next step is to replace the deterministic adversarial mock with a real
quantized LLM or tensor planner while keeping the same validation, fallback,
and re-arm boundary. After that, we want a true 2-D lateral/kinematic vehicle
model and a non-QEMU QNX target for hardware timing characterization. The
optional synthetic contention probe is a diagnostic, not a claim about
physical memory bandwidth.
```

## Built With

```text
QNX 8.0
QNX SDP 8.0
QNX Software Center
QNX Quick Start Target Image for QEMU
QEMU
C11
POSIX
Linux/WSL2
Python
HTML5
SVG
Canvas 2D
```

## Try it out

```text
Repository: https://github.com/for4forto2to/qnx-safety-shell
Video: https://youtu.be/XG_zb78IxGU
QNX report: results/qnx_failover/report.html
Baseline report: results/qnx_baseline/report.html
```

## Devpost Additional Info

### Submitter type / country

```text
Individual
Country of residence: choose the country where you actually reside (China if
you are in China; do not leave the default Afghanistan entry).
```

### Category

```text
Automotive & Mobility
```

The project is a vehicle safety shell with a 100 Hz executor and a
planner-to-vehicle trajectory; Robotics & Medical is a weaker fit.

### Build and run instructions (QNX version, target, toolchain)

```text
Target: QNX 8.0 x86_64, running in the QNX Quick Start Target Image (QSTI) for
QEMU; host: Linux/WSL2; QEMU 10.2.1 with KVM.
Toolchain: QNX SDP 8.0 qcc (GCC 12.2.0).

Host verification:
  make verify
QNX cross-build:
  source ~/qnx800/qnxsdp-env.sh && make -f Makefile.qnx
QSTI run:
  copy bin-qnx/* and qnx/run_demo.sh to /tmp/qss on the guest, then run
  `sudo sh run_demo.sh` in the QNX shell.

Setup and QSTI launch details are in docs/QNX_SETUP.md; captured QNX guest
results are in results/qnx_failover/report.html.
```

### How the project meets the main QNX technology requirement

```text
The project builds and runs on QNX SDP 8.0, target QNX 8.0 x86_64 in QSTI for
QEMU. QNX Software Center 2.0.4 installed the SDP and QSTI; qcc 12.2.0 is the
toolchain.

QNX-specific code is in src/platform.c: ThreadCtl(_NTO_TCTL_RUNMASK, ...) pins
the executor to CPU 3, sched_setscheduler uses SCHED_FIFO priority 90, and
mlockall locks the process. src/rt_tube_executor.c is the 100 Hz trusted
control loop; src/safety.c owns the local constant-deceleration fallback and
the 500 ms re-arm window; src/protocol.c validates complete plans and
implements the shared-memory mailbox. src/mock_planner.c is the untrusted
adversarial planner.

The QNX guest run in qnx/run_demo.sh reports backend=qnx and platform mask
0x7 (CPU affinity, SCHED_FIFO, mlockall). The captured QNX console in the demo
(scene 2, about 0:57-1:37) and results/qnx_failover/report.html show 1,400
control cycles, 0 deadline misses, and P99 wake latency 772 microseconds.
```

### AI tools used

```text
DeepSeek (architecture critique, C11 implementation/review, fault-injection
test harness, report generation, and demo script), edge-tts (synthetic English
voiceover), Python/Pillow/ffmpeg (telemetry-driven video rendering).
```

If Claude Code or Google Gemini were used during the project, add them with
their actual role; otherwise leave them out.

## YouTube title

```text
QNX 8.0 Deterministic Safety Shell: Isolating Unreliable AI Planners (QNX Global Hackathon)
```

## YouTube description

```text
https://github.com/for4forto2to/qnx-safety-shell

AI proposes. The QNX safety shell disposes.

This is a data-driven replay of a QNX 8.0 deterministic-safety-shell
prototype. The planner is an untrusted adversarial mock that proposes 1.5 s
trajectories; the 100 Hz QNX executor validates every plan, rejects stale or
kinematically invalid input, and owns a local constant-deceleration fallback.

The demo shows:
- the same 2-second fault window in an inline single-process baseline and a
  two-process QNX safety shell;
- the QNX 8.0 process boundary and a captured QNX guest console;
- QNX guest telemetry: 1,400 control cycles, 0 deadline misses, P99 wake
  latency 772 microseconds;
- the inline baseline: 200 lost control periods and a 2.00 s worst wake-late.

This is a guest measurement on QNX 8.0 QSTI for QEMU, not a silicon
memory-bus characterization. The optional contention probe is a diagnostic
fault-injection mechanism, not a claim about physical memory bandwidth.

Repository: https://github.com/for4forto2to/qnx-safety-shell
```
