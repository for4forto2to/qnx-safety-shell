#!/usr/bin/env python3
"""Run the optional synthetic memory-contention experiment.

The planner streams 128 MB in a loop. The executor runs a pointer-chase probe
and asserts a backpressure signal. This is virtual-platform fault injection,
not a silicon memory-bus measurement.
"""

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--outdir", default="results/contention")
    parser.add_argument("--stress-mb", type=int, default=256)
    parser.add_argument("--stress-at", type=float, default=2.0)
    parser.add_argument("--stress-duration", type=float, default=4.0)
    parser.add_argument("--probe-mb", type=int, default=16)
    parser.add_argument("--probe-steps", type=int, default=128)
    parser.add_argument("--respect-backpressure", action="store_true",
                        default=True)
    args = parser.parse_args()

    cmd = [
        sys.executable, str(REPO / "tools" / "run_scenario.py"),
        "--outdir", args.outdir,
        "--duration", "10",
        "--invalid-at", "-1",
        "--freeze-at", "-1",
        "--resume-at", "-1",
        "--kill-at", "-1",
        "--probe",
        "--probe-mb", str(args.probe_mb),
        "--probe-steps", str(args.probe_steps),
        "--stress-mb", str(args.stress_mb),
        "--stress-at", str(args.stress_at),
        "--stress-duration", str(args.stress_duration),
        "--report-variant", "contention",
    ]
    if args.respect_backpressure:
        cmd.append("--respect-backpressure")
    return subprocess.call(cmd, cwd=REPO)


if __name__ == "__main__":
    raise SystemExit(main())
