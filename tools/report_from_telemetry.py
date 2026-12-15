#!/usr/bin/env python3
"""Build the same HTML report from a telemetry file collected elsewhere
(for example, from the QNX target). No scenario is run."""

import argparse
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

from make_report import generate_report  # noqa: E402
from run_scenario import load_telemetry, read_key_values, summarize  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--telemetry", required=True)
    parser.add_argument("--events", default=None)
    parser.add_argument("--ready", default=None)
    parser.add_argument("--outdir", default="results/qnx")
    parser.add_argument("--variant",
                        choices=["failover", "imported", "contention",
                                 "baseline", "qnx"],
                        default="imported")
    parser.add_argument("--title", default=None)
    parser.add_argument("--subtitle", default=None)
    parser.add_argument("--baseline-summary", default=None)
    parser.add_argument("--baseline-telemetry", default=None)
    parser.add_argument("--baseline-events", default=None)
    parser.add_argument("--baseline-label", default=None)
    parser.add_argument("--baseline-href", default=None)
    parser.add_argument("--animation-label", default=None)
    parser.add_argument("--animation-source", default=None)
    args = parser.parse_args()

    telemetry_path = Path(args.telemetry).resolve()
    outdir = (REPO / args.outdir).resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    rows = load_telemetry(telemetry_path)
    events = []
    if args.events:
        events_path = Path(args.events).resolve()
        if events_path.exists():
            with events_path.open(newline="") as f:
                events = list(csv.DictReader(f))
    ready = {}
    if args.ready:
        ready_path = Path(args.ready).resolve()
        if ready_path.exists():
            ready = read_key_values(ready_path)

    summary = summarize(rows, events, ready, 0.0)
    summary_path = outdir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2))
    baseline_summary = None
    if args.baseline_summary:
        baseline_path = Path(args.baseline_summary).resolve()
        if baseline_path.exists():
            baseline_summary = json.loads(baseline_path.read_text())
    baseline_rows = []
    if args.baseline_telemetry:
        baseline_telemetry_path = Path(args.baseline_telemetry).resolve()
        if baseline_telemetry_path.exists():
            baseline_rows = load_telemetry(baseline_telemetry_path)
    baseline_events = []
    if args.baseline_events:
        baseline_events_path = Path(args.baseline_events).resolve()
        if baseline_events_path.exists():
            with baseline_events_path.open(newline="") as f:
                baseline_events = list(csv.DictReader(f))

    events_path = outdir / "events.csv"
    with events_path.open("w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["time_s", "label", "detail"],
            lineterminator="\n")
        writer.writeheader()
        writer.writerows(events)

    report_path = outdir / "report.html"
    if args.variant == "failover":
        generate_report(telemetry_path, events_path, summary, report_path,
                        variant="failover", title=args.title,
                        subtitle=args.subtitle,
                        baseline_summary=baseline_summary,
                        baseline_rows=baseline_rows,
                        baseline_events=baseline_events,
                        baseline_label=args.baseline_label,
                        baseline_href=args.baseline_href,
                        animation_label=args.animation_label,
                        animation_source=args.animation_source)
    elif args.variant == "contention":
        generate_report(telemetry_path, events_path, summary, report_path,
                        variant="contention", title=args.title,
                        subtitle=args.subtitle,
                        baseline_summary=baseline_summary,
                        baseline_rows=baseline_rows,
                        baseline_events=baseline_events,
                        baseline_label=args.baseline_label,
                        baseline_href=args.baseline_href,
                        animation_label=args.animation_label,
                        animation_source=args.animation_source)
    elif args.variant == "baseline":
        generate_report(telemetry_path, events_path, summary, report_path,
                        variant="baseline", title=args.title,
                        subtitle=args.subtitle,
                        baseline_summary=baseline_summary,
                        baseline_rows=baseline_rows,
                        baseline_events=baseline_events,
                        baseline_label=args.baseline_label,
                        baseline_href=args.baseline_href,
                        animation_label=args.animation_label,
                        animation_source=args.animation_source)
    elif args.variant == "qnx":
        generate_report(telemetry_path, events_path, summary, report_path,
                        variant="qnx", title=args.title,
                        subtitle=args.subtitle,
                        baseline_summary=baseline_summary,
                        baseline_rows=baseline_rows,
                        baseline_events=baseline_events,
                        baseline_label=args.baseline_label,
                        baseline_href=args.baseline_href,
                        animation_label=args.animation_label,
                        animation_source=args.animation_source)
    else:
        generate_report(
            telemetry_path, events_path, summary, report_path,
            variant="imported",
            title=args.title or "Deterministic Safety Shell — telemetry report",
            subtitle=args.subtitle or "Imported guest telemetry · replay only",
            baseline_summary=baseline_summary,
            baseline_rows=baseline_rows,
            baseline_events=baseline_events,
            baseline_label=args.baseline_label,
            baseline_href=args.baseline_href,
            animation_label=args.animation_label,
            animation_source=args.animation_source,
        )
    print(f"cycles: {summary['cycles']}")
    print(f"deadline misses: {summary['deadline_misses']}")
    print(f"wake late p99: {summary['wake_late_us']['p99']:.2f} us")
    print(f"report: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
