# YouTube upload metadata

## Title

QNX 8.0 Deterministic Safety Shell: Isolating Unreliable AI Planners (QNX Global Hackathon)

## Video URL

https://youtu.be/XG_zb78IxGU

## Description

https://github.com/for4forto2to/qnx-safety-shell

The planner is an untrusted process. The QNX executor is not.

This is a data-driven replay of the QNX 8.0 deterministic-safety-shell
prototype. The planner in this demo is a deterministic adversarial mock: it injects
invalid plans, a planner freeze, and a SIGKILL. The inline baseline and the
two-process QNX safety shell both run the same control code under those faults.
The safety shell is planner-agnostic.

What the video shows:

- Dual-track baseline vs QNX safety-shell replay, with the same 2-second fault
  window.
- The QNX 8.0 process boundary: the planner proposes a 1.5 s trajectory; the
  100 Hz executor validates it and owns the local fallback.
- Captured QNX 8.0 guest console from the Quick Start Target Image for QEMU.
- QNX 8.0 guest telemetry: 1,400 control cycles, 0 deadline misses, P99 wake
  latency 772 µs.
- Inline baseline: 200 control periods lost and a 2.00 s worst wake-late on the
  same 2-second stall.

Code and reports: https://github.com/for4forto2to/qnx-safety-shell

This is a guest measurement on QEMU. It is not a silicon memory-bus
characterization. The optional synthetic contention probe is a fault-injection
mechanism, not a claim about physical memory bandwidth.

## Tags

QNX, QNX 8.0, QNX Everywhere, embedded, real-time, safety, deterministic
systems, process isolation, QEMU, AI, hackathon

## Upload settings

1. Upload the final `qss_qnx_demo.mp4` (kept outside this repository; the
   repository contains only the thumbnail, voiceover script, and these notes).
2. Visibility: **Public**. The hackathon rules require a public YouTube video;
   do not use Private or Unlisted.
3. Upload `thumbnail_1280x720.jpg` as the custom thumbnail.
4. Confirm the description uses the public repository URL.
5. Set the video language to English.
6. Use the title above and paste the description.
7. Check the video from a logged-out browser before submitting the Devpost
   entry.

## Video facts

- Duration: about 2:12 (under the 3-minute limit).
- Resolution: 1920×1080, 24 fps.
- Voice: AI, `en-US-GuyNeural`, English.
- No human face, no stock footage, no music.
- The visual sequence is a data-driven motion-graphics cut built from the
  saved QNX telemetry and summaries. It is not a screen recording of the
  browser report.
- The QNX console panel is the captured guest console text. The QNX waveform
  and mode transitions are drawn from the saved QNX telemetry rows.
- The dual-track replay uses QNX failover and QNX baseline telemetry. The QNX
  baseline was recorded with its 2 s stall at 5 s to align with the QNX
  failover freeze window.
- The AI voiceover is synthetic. The numbers and event sequence come from the
  saved data.
