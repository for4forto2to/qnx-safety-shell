# QNX 8.0 + QEMU setup and runbook

## Status in this workspace

QNX SDP 8.0 is installed at `~/qnx800`; `qcc` is available after sourcing
`qnxsdp-env.sh`; the QSTI for QEMU is installed and the failover and baseline
scenarios were run inside QNX. Results are in
[QNX_RESULTS.md](QNX_RESULTS.md).

QSC 2.0.4 is installed at `~/qnx/qnxsoftwarecenter`. The QNX SDP 8.0
license key is activated. The official license walkthrough is
<https://qnx.software/en/blog/2026/how-to-get-a-free-qnx-license>.

### Setup pitfalls seen in this workspace

- `qnxsoftwarecenter -application com.qnx.tools.swcenter.headless.application`
  is not a valid QSC application ID in 2.0.4. Use the provided
  `qnxsoftwarecenter_clt` wrapper; it selects
  `com.qnx.swupdate.core.commandline`.
- `-install` is not a QSC option. Use `-installBaseline` for SDP and
  `-installPackage` for the QSTI package.
- `com.qnx.sdp.target.base` and `com.qnx.sdp.host.linux.x86_64` are not the
  QNX 8.0 package IDs. The SDP baseline is
  `com.qnx.qnx800/8.0.0.00141T202311271501L`; the QSTI package is
  `com.qnx.qnx800.quickstart.qemu`.
- The QSC GUI log contains an initial `401 Unauthorized` on its session test;
  the CLI login and metadata mirror are the reliable path here. You do not need
  the GUI.
- QSC 2.0.4 logs command-line arguments, including `-myqnx.password`. After
  installation, clean the QSC logs and consider rotating the myQNX password.

If `-installBaseline` reports
`License key check failed: <key>: License key is not activated`, the license
entitlement is deployed but the key still needs activation. Run:

```bash
$CLT -myqnx.user "$MYQNX_USER" -myqnx.password "$MYQNX_PASS" \
  -addLicenseKey <key from the error>
$CLT -myqnx.user "$MYQNX_USER" -myqnx.password "$MYQNX_PASS" \
  -installBaseline com.qnx.qnx800/8.0.0.00141T202311271501L \
  -destination "$HOME/qnx800"
```

This is a QSC licensing step, not a source/build issue. The helper now calls
`-activateAll` before checking the license directory.

### Headless QSTI boot note

The stock `mkqnximage --run=-h` path required libvirt, a setuid
`qemu-bridge-helper`, and `/etc/qemu/bridge.conf` allowing `virbr0`. On this
WSL2 host the generated launcher also mixed `-nographic` with an SDL display
option and exited without serial output. The working headless command was:

```bash
cd ~/qnx800/images/qemu/qemu
qemu-system-x86_64 -smp 8 -enable-kvm -cpu host -m 4G \
  -drive file=output/disk-qemu.vmdk,if=ide,id=drv0 \
  -netdev bridge,br=virbr0,id=net0 \
  -device virtio-net-pci,netdev=net0,mac=52:54:00:cf:bf:ed \
  -pidfile output/qemu.pid -kernel output/ifs.bin \
  -serial file:output/qemu.out \
  -object rng-random,filename=/dev/urandom,id=rng0 \
  -device virtio-rng-pci,rng=rng0 \
  -display none -vga none
```

The guest IP was obtained from `/var/lib/libvirt/dnsmasq/virbr0.status` (or
`ip neigh`). The QSTI image had `root` SSH disabled; `qnxuser`/`qnxuser` worked
and had passwordless sudo. The desktop/screen server is not required for the
headless run.

## 1. Install the QNX software

Before installing, run the host readiness check:

```bash
./qnx/check_host.sh
```

It reports QEMU, KVM, QSC, license keys, qcc, QNX SDP, QSTI, mkqnximage, and
optional libvirt/bridge state.

1. Get a free, non-commercial QNX SDP 8.0 license at
   <https://www.qnx.com/getqnx>.
2. If not already done, accept and **deploy** the Named User license in myQNX License Manager:
   find the QNX SDP 8.0 product with status `Available`, click its `Users`
   field, click `Deploy`, enter your myQNX email, and save. Wait a few minutes.
3. Run the helper after deployment:

   ```bash
   MYQNX_USER='<myqnx-email>' MYQNX_PASS='<password>' ./qnx/install_qnx_sdp.sh
   ```

   Or run the equivalent QSC CLI commands manually:

   ```bash
   CLT="$HOME/qnx/qnxsoftwarecenter/qnxsoftwarecenter_clt"
   $CLT -myqnx.user "$MYQNX_USER" -myqnx.password "$MYQNX_PASS" -syncLicenseKeys
   $CLT -myqnx.user "$MYQNX_USER" -myqnx.password "$MYQNX_PASS" -mirror
   $CLT -myqnx.user "$MYQNX_USER" -myqnx.password "$MYQNX_PASS" \
     -installBaseline com.qnx.qnx800/8.0.0.00141T202311271501L \
     -destination "$HOME/qnx800"
   $CLT -myqnx.user "$MYQNX_USER" -myqnx.password "$MYQNX_PASS" \
     -installPackage com.qnx.qnx800.quickstart.qemu \
     -destination "$HOME/qnx800"
   ```

4. The default install root is `~/qnx800`.

The official QSTI guide is
<https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti_qemu/about.html>.

Host-version note: the QSTI guide currently lists Ubuntu 22.04/24.04, while
this workspace is Ubuntu 26.04. QEMU 10.2.1 and `/dev/kvm` are available here.
If `mkqnximage` rejects the host version, use the QSTI's QEMU launch options
directly or run the QSTI from an Ubuntu 24.04 WSL2 distribution. Do not let
this become a multi-hour yak shave: the QNX target run is now complete, but the
same mechanism is also demonstrated on the Linux build.

## 2. Install QEMU dependencies on the WSL2 host

The QSTI guide recommends QEMU 10. On Ubuntu 24.04 the official package list is:

```bash
sudo apt install qemu-system qemu-utils qemu-user qemu-user-binfmt \
  qemu-block-extra libvirt-daemon-system libvirt-clients \
  libguestfs-tools bridge-utils
```

Check:

```bash
qemu-system-x86_64 --version
```

WSL2 note: if QEMU needs `/dev/kvm`, check that nested virtualization is
available. The QSTI can run under TCG without KVM, but it will be slow. For the
safety-shell demo, TCG is acceptable; the result is still a virtual-platform
measurement, not a silicon measurement.

## 3. Unpack and boot the QSTI

```bash
source ~/qnx800/qnxsdp-env.sh
cd ~/qnx800/images/qemu
./unpack_qemu_image.sh
cd qemu
mkqnximage --run
```

The QSTI defaults to 8 vCPUs and 4 GB RAM. The executor is pinned to CPU 3 and
the planner to CPU 0; the exact vCPU count is not part of the safety claim. If
you prefer a smaller VM, use the QNX-provided options in the QSTI guide rather
than hand-editing its launcher.

From another terminal, in the same `qemu` directory:

```bash
source ~/qnx800/qnxsdp-env.sh
mkqnximage --getip
```

Use that IP (or the QSTI serial console) to reach the guest.

## 4. Build for QNX

From this repository, on the host:

```bash
source ~/qnx800/qnxsdp-env.sh
make -f Makefile.qnx
```

This produces:

```text
bin-qnx/rt_tube_executor
bin-qnx/mock_planner
bin-qnx/baseline_inline
bin-qnx/test_safety
```

The QNX build is the same source as the Linux build. `src/platform.c` switches
the CPU-affinity call to `ThreadCtl(_NTO_TCTL_RUNMASK, ...)` under
`__QNX__`; everything else uses POSIX APIs that QNX 8.0 provides.

## 5. Transfer and run inside QSTI

Transfer the two binaries and `qnx/run_demo.sh` into the guest. The QSTI has a
network interface and may have `scp`/`sshd`; if it does not, use the QSTI's
shared disk and copy the binaries into `/tmp` or `/dev/shmem` before executing.
Do not run them directly from a FAT/shared disk: QNX may refuse execution from
that filesystem.

In the QNX terminal:

```bash
cd /tmp
chmod +x rt_tube_executor mock_planner run_demo.sh
./run_demo.sh
```

`run_demo.sh` starts the executor, waits for its ready file, starts the mock
planner, freezes it, resumes it, then kills it. The executor keeps its 100 Hz
loop running and logs the mode transitions.

The binaries write to `/dev/shmem`:

```text
/dev/shmem/telemetry.csv
/dev/shmem/ready.txt
/dev/shmem/planner_events.txt
```

Copy those files back to the host. If `scp` is available:

```bash
scp <qnx-ip>:/dev/shmem/telemetry.csv results/qnx_telemetry.csv
scp <qnx-ip>:/dev/shmem/ready.txt results/qnx_ready.txt
scp <qnx-ip>:/dev/shmem/planner_events.txt results/qnx_planner_events.txt
```

If the QSTI has no SSH, use the shared disk to copy the files out.

## 6. QNX-specific checks

Look at the executor's stderr lines:

```text
[platform] backend=qnx mask=0x7 (affinity=yes rt=yes mlock=yes)
```

- **`mlockall` needs `PROCMGR_AID_MEM_LOCK`.** Run as root or grant the ability
  in the QNX startup configuration. If it fails, the log says `mlock=no`.
- **Priority 90 needs `PROCMGR_AID_PRIORITY`.** QNX has 256 priority levels;
  90 is not the maximum. If the ability is unavailable, use priority 63 or
  change the runbook; do not claim "highest priority".
- **CPU affinity is a thread runmask, not an interrupt mask.** CPU 3 can still
  receive kernel timers and interrupts. Measure what you claim.
- **`shm_open` is backed by `/dev/shmem`.** The shared memory mailbox is not a
  QNX message channel; it is a deliberate non-blocking handoff. A future QNX
  ingress gateway can use `MsgSend`/`MsgReceive` and publish into the same
  mailbox.
- **QNX 8.0 has no on-demand paging.** This is why the hot path is
  preallocated. The code still uses `mlockall` to keep pages resident.

## 7. Generate a report from QNX telemetry

The scenario driver in `tools/run_scenario.py` is designed for the Linux run.
For a QNX telemetry file copied to the host, use:

```bash
python3 tools/report_from_telemetry.py \
  --telemetry results/qnx_telemetry.csv \
  --events results/qnx_events.csv \
  --ready results/qnx_ready.txt \
  --outdir results/qnx
```

If `qnx_events.csv` is absent, the report still shows the mode transitions and
timing data. The signal-injection times can be reconstructed from the mode
transitions; do not invent event timestamps.

## 8. What the QNX run established

The Linux run already demonstrates:

- separate planner/executor processes;
- non-blocking plan handoff;
- validated plan acceptance/rejection;
- local fallback independent of planner output;
- bounded fallback and controlled re-arm.

The QNX run on QSTI established:

- `ThreadCtl` affinity, `SCHED_FIFO`, and `mlockall` succeeded (platform mask
  `0x7`);
- 1400 control cycles with 0 deadline misses during invalid-plan, freeze,
  resume, and kill faults;
- the mode transitions match the fault sequence;
- the measured numbers are from QNX guest telemetry (wake-late P99 772.4 µs);
- the inline baseline loses 200 periods on the same 2 s stall.

See [QNX_RESULTS.md](QNX_RESULTS.md) for the tables and report links.

Do not turn the QEMU run into a silicon memory-bandwidth claim. QEMU is not a
cycle-accurate L3/memory-controller model.
