#!/usr/bin/env python3
"""Run the single-process counterfactual: inference is inline in the control
thread, so a long inference stalls the 100 Hz loop and no fallback can run."""

import argparse
import csv
import json
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

from make_report import generate_report  # noqa: E402
from run_scenario import load_telemetry, read_key_values, summarize  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--outdir", default="results")
    parser.add_argument("--duration", type=float, default=12.0)
    parser.add_argument("--fault-at", type=float, default=4.0)
    parser.add_argument("--fault-duration", type=float, default=2.0)
    parser.add_argument("--cpu", type=int, default=0)
    parser.add_argument("--priority", type=int, default=90)
    args = parser.parse_args()

    outdir = (REPO / args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    execute = REPO / "bin" / "baseline_inline"
    if not execute.exists():
        print("build first: make", file=sys.stderr)
        return 2

    telemetry_path = outdir / "baseline_telemetry.csv"
    ready_path = outdir / "baseline_ready.txt"
    events_raw = outdir / "baseline_events_raw.txt"
    events_path = outdir / "baseline_events.csv"
    summary_path = outdir / "baseline_summary.json"
    report_path = outdir / "baseline_report.html"
    log_path = outdir / "baseline.log"
    for path in (telemetry_path, ready_path, events_raw, events_path,
                 summary_path, report_path, log_path):
        path.unlink(missing_ok=True)

    cmd = [
        str(execute),
        "--duration", str(args.duration),
        "--cpu", str(args.cpu),
        "--priority", str(args.priority),
        "--fault-at", str(args.fault_at),
        "--fault-duration", str(args.fault_duration),
        "--telemetry", str(telemetry_path),
        "--ready-file", str(ready_path),
        "--event-file", str(events_raw),
    ]
    log = log_path.open("w")
    process = subprocess.Popen(cmd, cwd=REPO, stdout=log, stderr=subprocess.STDOUT,
                               text=True)
    try:
        deadline = time.monotonic() + 10.0
        while not ready_path.exists() and time.monotonic() < deadline:
            if process.poll() is not None:
                print("baseline exited before ready", file=sys.stderr)
                return 1
            time.sleep(0.01)
        if not ready_path.exists():
            print("baseline did not write ready file", file=sys.stderr)
            return 1
        process.wait(timeout=args.duration + 10.0)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=2.0)
    finally:
        log.close()

    ready = read_key_values(ready_path)
    start_ns = int(ready["start_ns"])
    events = []
    if events_raw.exists():
        for line in events_raw.read_text().splitlines():
            parts = line.split()
            if len(parts) != 2:
                continue
            label, ns = parts
            events.append({
                "time_s": (int(ns) - start_ns) / 1e9,
                "label": label,
                "detail": "inline inference stall",
            })
    events.sort(key=lambda item: item["time_s"])
    with events_path.open("w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["time_s", "label", "detail"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(events)

    rows = load_telemetry(telemetry_path)
    summary = summarize(rows, events, ready, 0.0)
    summary["variant"] = "baseline"
    summary["missed_periods"] = sum(
        int(float(r["wake_late_us"]) / 10_000.0) for r in rows
    )
    summary_path.write_text(json.dumps(summary, indent=2))
    generate_report(
        telemetry_path, events_path, summary, report_path,
        variant="baseline",
        title="Deterministic Safety Shell — inline baseline",
        subtitle="Inference inline in the control thread · same 2 s stall",
    )

    print(f"cycles: {summary['cycles']}")
    print(f"deadline misses: {summary['deadline_misses']}")
    print(f"missed periods: {summary['missed_periods']}")
    print(f"wake late max: {summary['wake_late_us']['max']:.1f} us")
    print(f"report: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
