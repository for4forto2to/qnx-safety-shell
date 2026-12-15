# QNX 8.0 runtime results

## Environment

- QNX SDP baseline: `com.qnx.qnx800/8.0.0.00141T202311271501L`
- Toolchain: `qcc` from QNX SDP 8.0, GCC 12.2.0
- QSTI package: `com.qnx.qnx800.quickstart.qemu` 0.5.0.00050T202609021847L
- QSTI image: `qnx_sdp8.0_qemu_quickstart_20260902`
- Guest: `QNX qnxqemu 8.0.0 2026/06/05-16:26:03EDT x86pc x86_64`
- Host: WSL2 Ubuntu, QEMU 10.2.1, KVM, libvirt `virbr0`
- QSTI was booted headless with `-display none -vga none`; its address came
  from the libvirt bridge. SSH used `qnxuser` (passwordless sudo), not `root`.

The guest platform line from the executor:

```text
[platform] backend=qnx mask=0x7 (affinity=yes rt=yes mlock=yes)
```

`RLIMIT_MEMLOCK` raising returned `Invalid argument` on QNX, but `mlockall`
still succeeded and the platform mask reported `mlock=yes`.

## Build and unit tests

```bash
source ~/qnx800/qnxsdp-env.sh
make -f Makefile.qnx
```

The QNX build produced:

```text
bin-qnx/rt_tube_executor
bin-qnx/mock_planner
bin-qnx/baseline_inline
bin-qnx/test_safety
```

Inside QSTI:

```bash
sudo ./test_safety
```

Result:

```text
all safety tests passed
```

## Failover run

`qnx/run_demo.sh` ran the same invalid-plan / freeze / resume / kill sequence
for 14 s.

```text
[event] t=1.551s mode=AI switch_count=1
[event] t=2.541s mode=FALLBACK switch_count=2
[event] t=3.201s mode=STOPPED switch_count=3
[event] t=3.441s mode=AI switch_count=4
[event] t=5.341s mode=FALLBACK switch_count=5
[event] t=6.211s mode=STOPPED switch_count=6
[event] t=7.581s mode=AI switch_count=7
[event] t=9.371s mode=FALLBACK switch_count=8
[event] t=10.221s mode=STOPPED switch_count=9
[executor] stopped: cycles=1400 platform_mask=0x7
```

Telemetry:

| Metric | QNX 8.0 guest |
|---|---:|
| Control cycles | 1400 |
| Deadline misses | 0 |
| Wake-late P50 / P99 / max | 624.0 / 772.4 / 1724.3 µs |
| Compute P50 / P99 / max | 1.5 / 22.7 / 223.9 µs |
| Platform mask | `0x7` (affinity, SCHED_FIFO, mlockall) |
| Mode transitions | 9 |

The telemetry event file in this run contains the planner-recorded invalid-plan
events. The freeze/resume/kill events were driven by the QNX shell script but
were not separately timestamped into the CSV; their effect is visible in the
mode-transition log and report. Do not infer timestamps that were not recorded.

Report: `results/qnx_failover/report.html`. It includes the QNX baseline
comparison, a dual-track baseline-vs-safety-shell animation, and the Canvas 2D
vehicle animation.

## Inline baseline

`baseline_inline` ran for 12 s and blocked the control thread for 2 s. The
QNX baseline fault was recorded at 5 s so its fault window aligns with the
QNX failover freeze window for the dual-track A/B:

| Metric | QNX 8.0 guest |
|---|---:|
| Control cycles | 1000 |
| Deadline misses (cycles) | 1 |
| Missed periods | 200 |
| Max wake-late | 2.0 s |

Report: `results/qnx_baseline/report.html`.

## Interpretation notes

- `platform_mask=0x7` in the console is a capability bitmask
  (`QSS_PLATFORM_AFFINITY|RT|MLOCK`), not a CPU runmask. The executor is bound
  to CPU 3 (`1 << 3`) and the planner to CPU 0; `ready.txt` records `cpu=3`.
- The shared-memory mailbox is not a seqlock. The reader uses a bounded
  eight-attempt generation check and returns `-EBUSY` if it cannot obtain a
  stable copy; the executor treats that as no plan and falls back. A
  single-attempt read is future WCET hardening, not a current claim.
- The fallback is a 1-D constant-deceleration stop on the known track. It is
  not an obstacle-aware reachability tube or a CBF. The prototype also has no
  external hardware watchdog or CAN/Ethernet output loop.
- The QNX evidence here is a 14 s / 1,400-cycle guest run on QSTI for QEMU;
  longer high-load runs are not claimed.

## Reproduce

1. Boot the QSTI.
2. Copy `bin-qnx/*` and `qnx/run_demo.sh` to `/tmp/qss`.
3. Run `sudo sh run_demo.sh` inside QSTI.
4. Copy `/dev/shmem/telemetry.csv` / `planner_events.txt` back and run
   `tools/report_from_telemetry.py`.

The QSTI default image's `mkqnximage --run` path required libvirt, a setuid
`qemu-bridge-helper`, and `/etc/qemu/bridge.conf` allowing `virbr0`. In this
workspace the official headless launcher exited without serial output, so the
image was booted with an explicit headless QEMU command using
`-display none -vga none`; see `docs/QNX_SETUP.md`.

## Security

QSC 2.0.4 logs command-line arguments, including `-myqnx.password` and license
keys. Clean those logs after setup and consider rotating the myQNX password.
Do not commit the QNX SDP image, license key, or QSC logs.
