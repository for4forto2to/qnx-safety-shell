#!/bin/sh
# Run inside QNX 8.0 (QSTI for QEMU). Binaries are expected in the current
# directory. The executor is the trusted 100 Hz process; the planner is
# untrusted and is deliberately frozen, resumed, and killed.
set -u

SHM=${SHM:-/qnx_safety_shell}
DUR=${DUR:-14}

rm -f /dev/shmem/telemetry.csv /dev/shmem/ready.txt \
      /dev/shmem/planner_events.txt

./rt_tube_executor \
    --shm "$SHM" \
    --duration "$DUR" \
    --cpu 3 \
    --priority 90 \
    --telemetry /dev/shmem/telemetry.csv \
    --ready-file /dev/shmem/ready.txt \
    > /dev/shmem/executor.log 2>&1 &
EXEC=$!

i=0
while [ ! -s /dev/shmem/ready.txt ]; do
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
    --invalid-at 1.5 \
    --invalid-duration 0.4 \
    --event-file /dev/shmem/planner_events.txt \
    > /dev/shmem/planner.log 2>&1 &
PLAN=$!

echo "planner pid=$PLAN; invalid plan at +1.5s, freeze at +4s, resume at +6s, kill at +8s"
sleep 4
kill -STOP "$PLAN" 2>/dev/null || true
sleep 2
kill -CONT "$PLAN" 2>/dev/null || true
sleep 2
kill -9 "$PLAN" 2>/dev/null || true

wait "$EXEC"
echo "executor log:"
cat /dev/shmem/executor.log
echo "files:"
ls -l /dev/shmem/telemetry.csv /dev/shmem/ready.txt \
      /dev/shmem/planner_events.txt 2>/dev/null || true
