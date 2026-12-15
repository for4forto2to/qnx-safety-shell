#!/usr/bin/env python3
"""Drive the executor and adversarial mock planner under a fault-injection
scenario. The executor and planner are separate OS processes; this script
only plays the role of the test harness.
"""

import argparse
import csv
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def wait_until_ns(target_ns: int) -> None:
    while True:
        now = time.monotonic_ns()
        remaining = target_ns - now
        if remaining <= 0:
            return
        if remaining > 2_000_000:
            time.sleep((remaining - 1_000_000) / 1e9)
        else:
            time.sleep(0.0002)


def read_key_values(path: Path) -> dict:
    out = {}
    for line in path.read_text().splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip()
    return out


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    pos = (len(ordered) - 1) * pct / 100.0
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    frac = pos - lo
    return ordered[lo] * (1.0 - frac) + ordered[hi] * frac


def load_telemetry(path: Path) -> list[dict]:
    rows = []
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            rows.append(row)
    return rows


def summarize(rows: list[dict], events: list[dict], ready: dict,
              planner_start_rel: float) -> dict:
    wake = [float(r["wake_late_us"]) for r in rows]
    compute = [float(r["compute_us"]) for r in rows]
    probe = [float(r.get("probe_us", 0.0)) for r in rows]
    probe_enabled = any(v > 0.0 for v in probe)
    backpressure_events = 0
    previous_backpressure = 0
    modes = {}
    transitions = []
    fallback_episodes = 0
    rearm_episodes = 0
    for r in rows:
        mode = r["mode"]
        modes[mode] = modes.get(mode, 0) + 1
        current_backpressure = int(r.get("backpressure", "0"))
        if current_backpressure and not previous_backpressure:
            backpressure_events += 1
        previous_backpressure = current_backpressure
        if r["switched"] == "1":
            transitions.append(
                {"time_s": float(r["time_s"]), "mode": int(mode),
                 "switch_count": int(r["switch_count"])}
            )
            if int(mode) == 2:
                fallback_episodes += 1
            elif int(mode) == 1 and int(r["switch_count"]) > 1:
                rearm_episodes += 1

    mask = int(ready.get("platform_mask", "0"))
    summary = {
        "cycles": len(rows),
        "duration_s": float(rows[-1]["time_s"]) if rows else 0.0,
        "deadline_limit_ms": 10.0,
        "deadline_misses": sum(1 for r in rows if r["deadline_miss"] == "1"),
        "missed_periods": sum(
            int(float(r["wake_late_us"]) / 10_000.0) for r in rows
        ),
        "wake_late_us": {
            "p50": percentile(wake, 50),
            "p99": percentile(wake, 99),
            "max": max(wake) if wake else 0.0,
        },
        "compute_us": {
            "p50": percentile(compute, 50),
            "p99": percentile(compute, 99),
            "max": max(compute) if compute else 0.0,
        },
        "probe_enabled": probe_enabled,
        "probe_us": {
            "p50": percentile(probe, 50) if probe_enabled else 0.0,
            "p99": percentile(probe, 99) if probe_enabled else 0.0,
            "max": max(probe) if probe_enabled else 0.0,
        },
        "backpressure_events": backpressure_events,
        "max_speed_mps": max((float(r["v"]) for r in rows), default=0.0),
        "max_plan_age_ms": max((float(r["plan_age_ms"]) for r in rows),
                               default=0.0),
        "mode_counts": modes,
        "mode_transitions": transitions,
        "mode_switch_count": max((int(r["switch_count"]) for r in rows),
                                 default=0),
        "fallback_episodes": fallback_episodes,
        "rearm_episodes": rearm_episodes,
        "platform_mask": mask,
        "platform_recorded": bool(ready),
        "platform": {
            "affinity": bool(mask & 1),
            "rt": bool(mask & 2),
            "mlock": bool(mask & 4),
        },
        "cpu": ready.get("cpu", "?"),
        "priority": ready.get("priority", "?"),
        "planner_start_s": planner_start_rel,
        "events": events,
    }
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--outdir", default="results")
    parser.add_argument("--duration", type=float, default=12.0)
    parser.add_argument("--invalid-at", type=float, default=1.5)
    parser.add_argument("--invalid-duration", type=float, default=0.4)
    parser.add_argument("--freeze-at", type=float, default=4.0)
    parser.add_argument("--resume-at", type=float, default=6.5)
    parser.add_argument("--kill-at", type=float, default=8.5)
    parser.add_argument("--executor-cpu", type=int, default=3)
    parser.add_argument("--planner-cpu", type=int, default=0)
    parser.add_argument("--priority", type=int, default=90)
    parser.add_argument("--no-mlock", action="store_true")
    parser.add_argument("--no-rt", action="store_true")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--probe-mb", type=int, default=8)
    parser.add_argument("--probe-steps", type=int, default=64)
    parser.add_argument("--stress-mb", type=int, default=0)
    parser.add_argument("--stress-at", type=float, default=0.0)
    parser.add_argument("--stress-duration", type=float, default=0.0)
    parser.add_argument("--respect-backpressure", action="store_true")
    parser.add_argument("--report-variant",
                        choices=["failover", "contention"],
                        default="failover")
    args = parser.parse_args()

    outdir = (REPO / args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    execute = REPO / "bin" / "rt_tube_executor"
    planner = REPO / "bin" / "mock_planner"
    if not execute.exists() or not planner.exists():
        print("build first: make", file=sys.stderr)
        return 2

    telemetry_path = outdir / "telemetry.csv"
    ready_path = outdir / "ready.txt"
    planner_events_path = outdir / "planner_events.txt"
    events_path = outdir / "events.csv"
    summary_path = outdir / "summary.json"
    report_path = outdir / "report.html"
    executor_log_path = outdir / "executor.log"
    planner_log_path = outdir / "planner.log"

    for path in (telemetry_path, ready_path, planner_events_path, events_path,
                 summary_path, report_path, executor_log_path,
                 planner_log_path):
        path.unlink(missing_ok=True)

    shm_name = f"/qss_{os.getpid()}_{time.monotonic_ns() & 0xFFFFFFFF:08x}"
    events = []
    process_exec = None
    process_plan = None
    exec_log = planner_log = None

    try:
        exec_cmd = [
            str(execute), "--shm", shm_name,
            "--duration", str(args.duration),
            "--cpu", str(args.executor_cpu),
            "--priority", str(args.priority),
            "--telemetry", str(telemetry_path),
            "--ready-file", str(ready_path),
        ]
        if args.no_mlock:
            exec_cmd.append("--no-mlock")
        if args.no_rt:
            exec_cmd.append("--no-rt")
        if args.probe:
            exec_cmd.extend([
                "--probe", "--probe-mb", str(args.probe_mb),
                "--probe-steps", str(args.probe_steps),
            ])

        exec_log = executor_log_path.open("w")
        process_exec = subprocess.Popen(
            exec_cmd, cwd=REPO, stdout=exec_log, stderr=subprocess.STDOUT,
            text=True,
        )

        deadline = time.monotonic() + 10.0
        while not ready_path.exists() and time.monotonic() < deadline:
            if process_exec.poll() is not None:
                print("executor exited before ready", file=sys.stderr)
                return 1
            time.sleep(0.01)
        if not ready_path.exists():
            print("executor did not write ready file", file=sys.stderr)
            return 1

        ready = read_key_values(ready_path)
        start_ns = int(ready["start_ns"])

        plan_cmd = [
            str(planner), "--shm", shm_name,
            "--cpu", str(args.planner_cpu),
            "--duration", "0",
            "--invalid-at", str(args.invalid_at),
            "--invalid-duration", str(args.invalid_duration),
            "--event-file", str(planner_events_path),
        ]
        if args.stress_mb > 0:
            plan_cmd.extend([
                "--stress-mb", str(args.stress_mb),
                "--stress-at", str(args.stress_at),
                "--stress-duration", str(args.stress_duration),
            ])
        if args.respect_backpressure:
            plan_cmd.append("--respect-backpressure")
        planner_log = planner_log_path.open("w")
        process_plan = subprocess.Popen(
            plan_cmd, cwd=REPO, stdout=planner_log, stderr=subprocess.STDOUT,
            text=True,
        )
        planner_start_rel = (time.monotonic_ns() - start_ns) / 1e9

        scheduled = [
            (args.freeze_at, "SIGSTOP", signal.SIGSTOP, "freeze planner"),
            (args.resume_at, "SIGCONT", signal.SIGCONT, "resume planner"),
            (args.kill_at, "SIGKILL", signal.SIGKILL, "kill planner"),
        ]
        scheduled.sort(key=lambda item: item[0])
        for at_s, label, sig, detail in scheduled:
            if at_s < 0.0 or at_s >= args.duration:
                continue
            wait_until_ns(start_ns + int(at_s * 1e9))
            if process_plan.poll() is not None:
                events.append({
                    "time_s": (time.monotonic_ns() - start_ns) / 1e9,
                    "label": label + "_skipped",
                    "detail": "planner already exited",
                })
                continue
            os.kill(process_plan.pid, sig)
            events.append({
                "time_s": (time.monotonic_ns() - start_ns) / 1e9,
                "label": label,
                "detail": detail,
            })

        try:
            process_exec.wait(timeout=args.duration + 10.0)
        except subprocess.TimeoutExpired:
            process_exec.terminate()
            process_exec.wait(timeout=5.0)

        if process_plan.poll() is None:
            process_plan.terminate()
            try:
                process_plan.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                process_plan.kill()
                process_plan.wait(timeout=2.0)

        if planner_events_path.exists():
            for line in planner_events_path.read_text().splitlines():
                parts = line.split()
                if len(parts) == 2:
                    label, ns = parts
                    events.append({
                        "time_s": (int(ns) - start_ns) / 1e9,
                        "label": label,
                        "detail": "injected by planner",
                    })

        events.sort(key=lambda item: item["time_s"])
        with events_path.open("w", newline="") as f:
            writer = csv.DictWriter(
                f, fieldnames=["time_s", "label", "detail"],
                lineterminator="\n")
            writer.writeheader()
            writer.writerows(events)

        rows = load_telemetry(telemetry_path)
        summary = summarize(rows, events, ready, planner_start_rel)
        summary_path.write_text(json.dumps(summary, indent=2))

        sys.path.insert(0, str(REPO / "tools"))
        from make_report import generate_report
        baseline_summary = None
        baseline_href = None
        baseline_rows = []
        baseline_events = []
        baseline_path = outdir / "baseline_summary.json"
        if args.report_variant == "failover" and baseline_path.exists():
            baseline_summary = json.loads(baseline_path.read_text())
            baseline_href = "baseline_report.html"
            baseline_telemetry_path = outdir / "baseline_telemetry.csv"
            if baseline_telemetry_path.exists():
                baseline_rows = load_telemetry(baseline_telemetry_path)
            baseline_events_path = outdir / "baseline_events.csv"
            if baseline_events_path.exists():
                with baseline_events_path.open(newline="") as f:
                    baseline_events = list(csv.DictReader(f))
        generate_report(telemetry_path, events_path, summary, report_path,
                        variant=args.report_variant,
                        baseline_summary=baseline_summary,
                        baseline_rows=baseline_rows,
                        baseline_events=baseline_events,
                        baseline_href=baseline_href)

        print(f"cycles: {summary['cycles']}")
        print(f"deadline misses: {summary['deadline_misses']}")
        print(f"wake late us: p50={summary['wake_late_us']['p50']:.2f} "
              f"p99={summary['wake_late_us']['p99']:.2f} "
              f"max={summary['wake_late_us']['max']:.2f}")
        print(f"compute us: p50={summary['compute_us']['p50']:.2f} "
              f"p99={summary['compute_us']['p99']:.2f} "
              f"max={summary['compute_us']['max']:.2f}")
        print(f"mode switches: {summary['mode_switch_count']}")
        print(f"platform: {summary['platform']}")
        print(f"report: {report_path}")
        print(f"telemetry: {telemetry_path}")
        return 0 if process_exec.returncode == 0 else 1
    finally:
        for proc in (process_plan, process_exec):
            if proc is not None and proc.poll() is None:
                proc.kill()
        for log in (exec_log, planner_log):
            if log is not None:
                log.close()
        try:
            os.unlink("/dev/shm/" + shm_name.lstrip("/"))
        except FileNotFoundError:
            pass
        except OSError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
