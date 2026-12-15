#!/bin/sh
# Run inside QNX 8.0 (QSTI for QEMU). This is the synthetic memory-contention
# experiment, not a silicon memory-bus measurement.
set -u

SHM=${SHM:-/qnx_safety_shell}
DUR=${DUR:-10}

rm -f /dev/shmem/contention_telemetry.csv \
      /dev/shmem/contention_ready.txt \
      /dev/shmem/contention_events.txt

./rt_tube_executor \
    --shm "$SHM" \
    --duration "$DUR" \
    --cpu 3 \
    --priority 90 \
    --probe --probe-mb 16 --probe-steps 128 \
    --telemetry /dev/shmem/contention_telemetry.csv \
    --ready-file /dev/shmem/contention_ready.txt \
    > /dev/shmem/contention_executor.log 2>&1 &
EXEC=$!

i=0
while [ ! -s /dev/shmem/contention_ready.txt ]; do
    i=$((i + 1))
    if [ "$i" -gt 15 ]; then
        echo "executor did not become ready" >&2
        exit 1
    fi
    sleep 1
done

./mock_planner \
    --shm "$SHM" \
    --cpu 0 \
    --duration 0 \
    --stress-mb 256 \
    --stress-at 2 \
    --stress-duration 4 \
    --respect-backpressure \
    --event-file /dev/shmem/contention_events.txt \
    > /dev/shmem/contention_planner.log 2>&1 &
PLAN=$!

wait "$EXEC"
kill -9 "$PLAN" 2>/dev/null || true

echo "executor log:"
cat /dev/shmem/contention_executor.log
echo "files:"
ls -l /dev/shmem/contention_telemetry.csv \
      /dev/shmem/contention_ready.txt \
      /dev/shmem/contention_events.txt 2>/dev/null || true
