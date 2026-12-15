# Voiceover script

Voice: `en-US-GuyNeural`, rate `+5%`, via `edge-tts`.
The narration is split into four segments so the scene changes line up with
the measured audio durations.

The final MP4 is supplied separately for YouTube. Source audio and the frame
renderer are not stored in this public repository, keeping the repository
small.

| Scene | Audio file | Measured duration | Scene start |
|---|---|---:|---:|
| 0 — dual-track hook | `audio/s0.mp3` | 25.584 s | 0.000 s |
| 1 — trust boundary | `audio/s1.mp3` | 29.448 s | 26.884 s |
| 2 — QNX console evidence | `audio/s2.mp3` | 39.840 s | 57.032 s |
| 3 — A/B result | `audio/s3.mp3` | 31.608 s | 97.572 s |
| Closing card | silence | 3.000 s | 129.180 s |

There is a 0.6 s lead-in and 0.7 s between narration segments; the final file
is 132.18 s (2:12), 24 fps, 1920×1080.

## Scene 0 — 0:00–0:26

> An AI planner can be late, wrong, or dead. When it runs inline with a
> 100-hertz control loop, a two-second freeze becomes a two-second blind spot.
> Watch two cars on the same fault window. The inline baseline loses two
> hundred control periods and freezes. The QNX 8.0 safety shell drops to local
> fallback and keeps every deadline. The planner proposes; the safety shell
> disposes.

## Scene 1 — 0:26–0:57

> The safety case is a process boundary, not a promise. The untrusted planner
> proposes one-point-five-second trajectories over a lock-free double buffer
> on CPU zero. The QNX executor runs at one hundred hertz on CPU three,
> validates every plan as a whole, owns a local constant-deceleration
> fallback, and never waits on the planner. On invalid, stale, or missing
> plans, it rejects the proposal and switches to fallback. It re-arms only
> after a sustained window of valid plans.

## Scene 2 — 0:57–1:37

> We tested the same C sources on QNX 8.0, inside the Quick Start Target Image
> for QEMU. Here is the captured QNX console. The guest reports the QNX
> platform mask: CPU affinity, SCHED_FIFO, and mlock all enabled. Across one
> thousand four hundred control cycles, with an invalid plan, a planner
> freeze, and a SIGKILL, the executor logged zero deadline misses. P99 wake
> latency was zero point seven seven milliseconds. The inline baseline, on the
> same two-second stall, lost two hundred periods and produced a two-second
> wake spike. These are guest numbers on QEMU, not silicon measurements.

## Scene 3 — 1:37–2:09

> The comparison is the point. With no process boundary, the control thread
> blocks, and the car stops updating. With the QNX safety shell, the planner
> dies, the executor falls back, and the vehicle stops smoothly. Every mode
> transition is measured on the same timeline: AI, fallback, stop, then a
> controlled re-arm. Same two-second stall: two hundred lost periods versus
> zero deadline misses. No trust in the model is required for the stop. AI
> proposes; the QNX safety shell disposes.

## Closing card — 2:09–2:12

No narration. The card repeats "AI proposes. The QNX safety shell disposes."
and the measured headline numbers.

## Data provenance

- QNX failover telemetry: `results/qnx_failover/telemetry.csv`
- QNX inline baseline telemetry: `results/qnx_baseline/baseline_telemetry.csv`
- QNX summaries and mode transitions: `results/qnx_failover/summary.json`
- QNX console capture: `results/qnx_failover/console.log`
- The QNX baseline was recorded with its 2 s stall at 5 s to align with the
  QNX failover freeze window for the dual-track comparison.
