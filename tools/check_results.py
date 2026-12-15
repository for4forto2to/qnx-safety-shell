#!/usr/bin/env python3
"""Validate the representative Linux/WSL2 evidence and the saved QNX
evidence. The QNX scenarios are not re-run here; their saved summaries must
match the expected invariants.
"""

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="results")
    args = parser.parse_args()
    root = Path(args.root)
    if not root.is_absolute():
        root = (REPO / root).resolve()

    errors = []
    warnings = []

    def check(condition: bool, message: str) -> None:
        if not condition:
            errors.append(message)

    failover = load(root / "failover" / "summary.json") \
        if (root / "failover" / "summary.json").exists() \
        else load(root / "summary.json")
    check(failover.get("cycles", 0) >= 1000, "failover: fewer than 1000 cycles")
    check(failover.get("deadline_misses", 1) == 0,
          "failover: deadline misses are nonzero")
    check(failover.get("fallback_episodes", 0) >= 1,
          "failover: no AI-to-fallback entry recorded")
    check(failover.get("rearm_episodes", 0) >= 1,
          "failover: no controlled re-arm recorded")

    baseline = load(root / "baseline" / "baseline_summary.json") \
        if (root / "baseline" / "baseline_summary.json").exists() \
        else load(root / "baseline_summary.json")
    check(baseline.get("missed_periods", 0) >= 100,
          "baseline: expected the inline stall to lose many periods")

    contention = load(root / "contention" / "summary.json") \
        if (root / "contention" / "summary.json").exists() \
        else load(root / "contention_summary.json")
    check(contention.get("cycles", 0) >= 500,
          "contention: fewer than 500 cycles")
    check(contention.get("deadline_misses", 1) == 0,
          "contention: deadline misses are nonzero")
    check(bool(contention.get("probe_enabled")),
          "contention: probe was not enabled")
    if contention.get("backpressure_events", 0) == 0:
        warnings.append(
            "contention: no backpressure assertion in this run "
            "(host-dependent signal)"
        )

    for relative in (
        "README.md",
        "Makefile.qnx",
        "qnx/run_demo.sh",
        "qnx/run_contention.sh",
        "docs/QNX_SETUP.md",
    ):
        check((REPO / relative).exists(), f"missing {relative}")

    qnx_failover_path = REPO / "results" / "qnx_failover" / "summary.json"
    qnx_evidence = qnx_failover_path.exists()
    if qnx_evidence:
        qnx_failover = load(qnx_failover_path)
        check(qnx_failover.get("cycles", 0) >= 1000,
              "QNX failover: fewer than 1000 cycles")
        check(qnx_failover.get("deadline_misses", 1) == 0,
              "QNX failover: deadline misses are nonzero")
        check((qnx_failover.get("platform_mask", 0) & 7) == 7,
              "QNX failover: affinity/RT/mlock not all reported")
        check((REPO / "results" / "qnx_failover" / "report.html").exists(),
              "QNX failover: report.html missing")
        qnx_report = (
            REPO / "results" / "qnx_failover" / "report.html"
        ).read_text(errors="ignore")
        check("qss-anim-canvas" in qnx_report,
              "QNX failover: vehicle animation is missing")
        check("Two-process vs inline baseline" in qnx_report,
              "QNX failover: baseline comparison is missing")
        check("Dual-track comparison" in qnx_report,
              "QNX failover: dual-track comparison is missing")

        qnx_baseline = load(
            REPO / "results" / "qnx_baseline" / "summary.json")
        check(qnx_baseline.get("missed_periods", 0) >= 100,
              "QNX baseline: expected many missed periods")

    else:
        warnings.append("QNX evidence not found in results/qnx_failover")

    main_report_path = REPO / "results" / "report.html"
    if main_report_path.exists():
        main_report = main_report_path.read_text(errors="ignore")
        check("qss-anim-canvas" in main_report,
              "main report: vehicle animation is missing")
        check("Two-process vs inline baseline" in main_report,
              "main report: baseline comparison is missing")
        check("Dual-track comparison" in main_report,
              "main report: dual-track comparison is missing")
    else:
        warnings.append("main report not found in results/report.html")

    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
    for warning in warnings:
        print(f"WARN: {warning}")
    if errors:
        print(f"{len(errors)} verification failure(s)")
        return 1

    print("Linux/WSL2 verification passed.")
    if qnx_evidence:
        print("QNX 8.0 evidence checked (not re-run).")
    else:
        print("QNX 8.0 evidence not present.")
    print(f"failover: {failover.get('cycles')} cycles, "
          f"{failover.get('deadline_misses')} deadline misses")
    print(f"baseline: {baseline.get('missed_periods')} missed periods")
    print(f"contention: {contention.get('cycles')} cycles, "
          f"{contention.get('backpressure_events', 0)} backpressure assertion(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
