#!/usr/bin/env python3
"""Render a self-contained HTML report from telemetry and event CSVs.

Only the Python standard library is used. The result has no external CSS,
JavaScript, fonts or network dependencies.
"""

import argparse
import csv
import html
import json
from pathlib import Path

from report_extras import (
    EXTRA_CSS,
    comparison_section,
    dual_vehicle_animation,
    vehicle_animation,
)


MODE_COLORS = {
    0: ("#9ca3af", "BOOT"),
    1: ("#2563eb", "AI"),
    2: ("#d97706", "FALLBACK"),
    3: ("#4b5563", "STOPPED"),
}


def load_rows(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def load_events(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def fnum(row: dict, key: str, default: float = 0.0) -> float:
    try:
        return float(row.get(key, default))
    except (TypeError, ValueError):
        return default


def x_map(t: float, t_end: float, left: float, width: float) -> float:
    if t_end <= 0:
        return left
    return left + (max(0.0, min(t, t_end)) / t_end) * width


def y_map(value: float, y_min: float, y_max: float, top: float,
          height: float) -> float:
    if y_max <= y_min:
        return top + height
    return top + height - ((value - y_min) / (y_max - y_min)) * height


def polyline(rows: list[dict], field: str, t_end: float, x_left: float,
             width: float, y_min: float, y_max: float, top: float,
             height: float, color: str, dash: str = "",
             width_px: float = 2.0) -> str:
    if not rows:
        return ""
    stride = max(1, len(rows) // 1400)
    gap_limit = max(0.05, 0.01 * stride * 2.5)
    segments = []
    current = []
    last_t = None
    for row in rows[::stride]:
        t = fnum(row, "time_s")
        if last_t is not None and t - last_t > gap_limit:
            if len(current) >= 2:
                segments.append(current)
            current = []
        value = fnum(row, field)
        x = x_map(t, t_end, x_left, width)
        y = y_map(value, y_min, y_max, top, height)
        current.append(f"{x:.2f},{y:.2f}")
        last_t = t
    if len(current) >= 2:
        segments.append(current)
    da = f' stroke-dasharray="{dash}"' if dash else ""
    parts = []
    for segment in segments:
        parts.append(
            f'<polyline points="{" ".join(segment)}" fill="none" '
            f'stroke="{color}" stroke-width="{width_px}"{da} '
            f'stroke-linejoin="round" stroke-linecap="round"/>'
        )
    return "".join(parts)


def mode_runs(rows: list[dict]) -> list[tuple[float, float, int]]:
    if not rows:
        return []
    runs = []
    start = fnum(rows[0], "time_s")
    current = int(fnum(rows[0], "mode"))
    for row in rows[1:]:
        mode = int(fnum(row, "mode"))
        if mode != current:
            runs.append((start, fnum(row, "time_s"), current))
            start = fnum(row, "time_s")
            current = mode
    runs.append((start, fnum(rows[-1], "time_s"), current))
    return runs


def mode_band(rows: list[dict], t_end: float, left: float, width: float,
              top: float, height: float) -> str:
    parts = []
    for start, end, mode in mode_runs(rows):
        color = MODE_COLORS.get(mode, ("#9ca3af", "UNKNOWN"))[0]
        x0 = x_map(start, t_end, left, width)
        x1 = x_map(end, t_end, left, width)
        if x1 <= x0:
            continue
        parts.append(
            f'<rect x="{x0:.2f}" y="{top:.2f}" width="{x1 - x0:.2f}" '
            f'height="{height:.2f}" fill="{color}" opacity="0.075"/>'
        )
    return "".join(parts)


def fault_band(events: list[dict], t_end: float, left: float, width: float,
               top: float, height: float) -> str:
    parts = []
    start = None
    for event in events:
        label = event.get("label", "")
        t = fnum(event, "time_s")
        if label == "fault_start":
            start = t
        elif label == "fault_end" and start is not None:
            x0 = x_map(start, t_end, left, width)
            x1 = x_map(t, t_end, left, width)
            if x1 > x0:
                parts.append(
                    f'<rect x="{x0:.2f}" y="{top:.2f}" width="{x1 - x0:.2f}" '
                    f'height="{height:.2f}" fill="#dc2626" opacity="0.06"/>'
                )
            start = None
    return "".join(parts)


def backpressure_band(rows: list[dict], t_end: float, left: float, width: float,
                      top: float, height: float) -> str:
    parts = []
    start = None
    for row in rows:
        t = fnum(row, "time_s")
        active = row.get("backpressure", "0") == "1"
        if active and start is None:
            start = t
        elif not active and start is not None:
            x0 = x_map(start, t_end, left, width)
            x1 = x_map(t, t_end, left, width)
            if x1 > x0:
                parts.append(
                    f'<rect x="{x0:.2f}" y="{top:.2f}" width="{x1 - x0:.2f}" '
                    f'height="{height:.2f}" fill="#f97316" opacity="0.10"/>'
                )
            start = None
    if start is not None:
        x0 = x_map(start, t_end, left, width)
        if t_end > start:
            parts.append(
                f'<rect x="{x0:.2f}" y="{top:.2f}" '
                f'width="{left + width - x0:.2f}" height="{height:.2f}" '
                f'fill="#f97316" opacity="0.10"/>'
            )
    return "".join(parts)


def panel_grid(top: float, height: float, left: float, width: float,
               y_min: float, y_max: float, ticks: int = 4) -> str:
    parts = []
    for i in range(ticks + 1):
        value = y_min + (y_max - y_min) * i / ticks
        y = y_map(value, y_min, y_max, top, height)
        parts.append(
            f'<line x1="{left}" y1="{y:.2f}" x2="{left + width}" '
            f'y2="{y:.2f}" stroke="#e5e7eb" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left - 10}" y="{y + 4:.2f}" text-anchor="end" '
            f'class="tick">{value:.1f}</text>'
        )
    return "".join(parts)


def event_markers(events: list[dict], t_end: float, left: float, width: float,
                  top: float, bottom: float) -> str:
    parts = []
    labels = {
        "SIGSTOP": "freeze",
        "SIGCONT": "resume",
        "SIGKILL": "kill",
        "invalid_start": "invalid plan",
        "invalid_end": "valid plan",
        "fault_start": "inline stall",
        "fault_end": "stall end",
        "stress_start": "memory stress",
        "stress_end": "stress end",
    }
    for i, event in enumerate(events):
        t = fnum(event, "time_s")
        if t < 0 or t > t_end:
            continue
        x = x_map(t, t_end, left, width)
        color = "#b91c1c" if event.get("label", "").startswith("SIG") \
            else "#a16207"
        parts.append(
            f'<line x1="{x:.2f}" y1="{top:.2f}" x2="{x:.2f}" '
            f'y2="{bottom:.2f}" stroke="{color}" stroke-width="1" '
            f'stroke-dasharray="4 4" opacity="0.65"/>'
        )
        raw = event.get("label", "event")
        label = labels.get(raw, raw)
        y = 62 if i % 2 == 0 else 76
        parts.append(
            f'<text x="{x + 4:.2f}" y="{y}" class="event">{html.escape(label)}</text>'
        )
    return "".join(parts)


def make_svg(rows: list[dict], events: list[dict], summary: dict) -> str:
    if not rows:
        return '<p class="empty">No telemetry rows.</p>'

    left, width = 82.0, 1060.0
    t_end = max(0.1, fnum(rows[-1], "time_s"))
    svg_h = 840.0

    timing_fields = [
        ("compute_us", "#0f766e", "4 3", 1.6, "compute time"),
        ("wake_late_us", "#7c3aed", "", 2.2, "wake latency"),
    ]
    if any(fnum(row, "probe_us") > 0.0 for row in rows):
        timing_fields.append(("probe_us", "#dc2626", "2 2", 1.8, "probe latency"))

    panels = [
        {
            "top": 100.0, "height": 220.0,
            "fields": [
                ("v_ref", "#64748b", "6 4", 1.8, "reference speed"),
                ("v", "#2563eb", "", 2.6, "executed speed"),
            ],
            "title": "Speed (m/s)",
            "label_key": "v",
        },
        {
            "top": 380.0, "height": 180.0,
            "fields": [
                ("s_ref", "#64748b", "6 4", 1.8, "reference position"),
                ("s", "#059669", "", 2.6, "executed position"),
            ],
            "title": "Arc-length position (m)",
            "label_key": "s",
        },
        {
            "top": 610.0, "height": 170.0,
            "fields": timing_fields,
            "title": "Timing (us)",
            "label_key": "wake_late_us",
        },
    ]

    parts = [
        f'<svg viewBox="0 0 1200 {svg_h:.0f}" role="img" '
        f'aria-label="Telemetry charts" xmlns="http://www.w3.org/2000/svg">',
        '<rect x="0" y="0" width="1200" height="100%" fill="#ffffff"/>',
        '<style>'
        '.tick{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;fill:#6b7280}'
        '.event{font:11px ui-monospace,SFMono-Regular,Menlo,monospace;fill:#374151}'
        '.axis{font:12px system-ui,sans-serif;fill:#374151}'
        '.title{font:600 13px system-ui,sans-serif;fill:#111827}'
        '</style>',
    ]

    for panel in panels:
        top = panel["top"]
        height = panel["height"]
        values = []
        for field, _, _, _, _ in panel["fields"]:
            values.extend(fnum(row, field) for row in rows)
        y_max = max(values) if values else 1.0
        y_max = max(y_max * 1.15, 0.1)
        y_min = 0.0

        parts.append(mode_band(rows, t_end, left, width, top, height))
        parts.append(fault_band(events, t_end, left, width, top, height))
        if panel["label_key"] == "wake_late_us":
            parts.append(backpressure_band(rows, t_end, left, width, top, height))
        parts.append(panel_grid(top, height, left, width, y_min, y_max))
        parts.append(
            f'<text x="{left}" y="{top - 16:.0f}" class="title">'
            f'{html.escape(panel["title"])}</text>'
        )

        for field, color, dash, width_px, _ in panel["fields"]:
            parts.append(polyline(
                rows, field, t_end, left, width, y_min, y_max, top, height,
                color, dash, width_px,
            ))

        if panel["label_key"] == "wake_late_us":
            for row in rows:
                if row.get("deadline_miss") == "1":
                    t = fnum(row, "time_s")
                    x = x_map(t, t_end, left, width)
                    y = y_map(fnum(row, "wake_late_us"), y_min, y_max, top,
                              height)
                    parts.append(
                        f'<circle cx="{x:.2f}" cy="{y:.2f}" '
                        f'r="3.0" fill="#dc2626"/>'
                    )

    # Event lines run across all three panels.
    parts.append(event_markers(events, t_end, left, width, 100.0, 780.0))

    # Time axis ticks.
    for i in range(9):
        t = t_end * i / 8.0
        x = x_map(t, t_end, left, width)
        parts.append(
            f'<line x1="{x:.2f}" y1="790" x2="{x:.2f}" y2="796" '
            f'stroke="#9ca3af" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{x:.2f}" y="812" text-anchor="middle" class="tick">'
            f'{t:.1f}s</text>'
        )

    # Legend.
    legend_y = 836.0
    legend_x = left
    legends = [
        ("AI", MODE_COLORS[1][0]),
        ("FALLBACK", MODE_COLORS[2][0]),
        ("STOPPED", MODE_COLORS[3][0]),
    ]
    for label, color in legends:
        parts.append(
            f'<rect x="{legend_x:.0f}" y="{legend_y - 10:.0f}" width="12" '
            f'height="12" fill="{color}" opacity="0.75"/>'
        )
        parts.append(
            f'<text x="{legend_x + 18:.0f}" y="{legend_y:.0f}" class="axis">'
            f'{label}</text>'
        )
        legend_x += 120

    parts.append("</svg>")
    return "".join(parts)


def badge(ok: bool, text: str) -> str:
    cls = "ok" if ok else "bad"
    return f'<span class="badge {cls}">{html.escape(text)}</span>'


def generate_report(telemetry_path: Path, events_path: Path, summary: dict,
                    out_path: Path, variant: str = "failover",
                    title: str | None = None,
                    subtitle: str | None = None,
                    baseline_summary: dict | None = None,
                    baseline_rows: list[dict] | None = None,
                    baseline_events: list[dict] | None = None,
                    baseline_label: str | None = None,
                    baseline_href: str | None = None,
                    current_label: str | None = None,
                    animation_label: str | None = None,
                    animation_source: str | None = None) -> None:
    rows = load_rows(telemetry_path)
    events = load_events(events_path)
    svg = make_svg(rows, events, summary)

    platform = summary.get("platform", {})
    wake = summary.get("wake_late_us", {})
    compute = summary.get("compute_us", {})
    mode_counts = summary.get("mode_counts", {})
    transitions = summary.get("mode_transitions", [])
    events_rows = []
    for event in events:
        events_rows.append(
            "<tr>"
            f"<td>{fnum(event, 'time_s'):.3f}</td>"
            f"<td><code>{html.escape(str(event.get('label', '')))}</code></td>"
            f"<td>{html.escape(str(event.get('detail', '')))}</td>"
            "</tr>"
        )
    transition_rows = []
    for tr in transitions:
        mode = int(tr.get("mode", 0))
        transition_rows.append(
            "<tr>"
            f"<td>{float(tr.get('time_s', 0.0)):.3f}</td>"
            f"<td>{html.escape(MODE_COLORS.get(mode, ('', str(mode)))[1])}</td>"
            f"<td>{int(tr.get('switch_count', 0))}</td>"
            "</tr>"
        )
    if not events_rows:
        events_rows.append('<tr><td colspan="3">No events recorded.</td></tr>')
    if not transition_rows:
        transition_rows.append('<tr><td colspan="3">No transitions.</td></tr>')

    mode_summary = ", ".join(
        f"{MODE_COLORS.get(int(k), ('', k))[1]}: {v}"
        for k, v in sorted(mode_counts.items(), key=lambda kv: int(kv[0]))
    )
    is_baseline = variant == "baseline"
    is_imported = variant == "imported"
    is_contention = variant == "contention"
    is_qnx = variant == "qnx"
    if current_label is None:
        current_label = ("QNX 8.0 two-process safety shell" if is_qnx
                         else "Two-process safety shell")
    if baseline_label is None:
        baseline_label = ("QNX 8.0 inline baseline" if is_qnx
                          else "Inline baseline")
    if animation_label is None:
        if is_baseline:
            animation_label = ("Inline baseline · inference inline in the "
                               "100 Hz control thread")
        elif is_qnx:
            animation_label = "QNX 8.0 two-process safety shell"
        elif is_contention:
            animation_label = ("Two-process safety shell · synthetic "
                               "contention")
        elif is_imported:
            animation_label = "Imported guest telemetry"
        else:
            animation_label = "Two-process safety shell"
    if animation_source is None:
        animation_source = telemetry_path.name
    comparison_html = (
        comparison_section(
            summary, baseline_summary, current_label, baseline_label,
            baseline_href,
        )
        if baseline_summary else ""
    )
    dual_html = (
        dual_vehicle_animation(
            rows, baseline_rows, events, baseline_events or [],
            summary, baseline_summary, current_label, baseline_label,
            telemetry_path.name, "baseline_telemetry.csv",
        )
        if baseline_summary and baseline_rows else ""
    )
    animation_html = vehicle_animation(
        rows, events, animation_label, animation_source,
    )
    page_title = title or (
        "Deterministic Safety Shell — inline baseline" if is_baseline
        else ("Deterministic Safety Shell — telemetry report" if is_imported
              else ("Deterministic Safety Shell — synthetic contention"
                    if is_contention
                    else ("Deterministic Safety Shell — QNX 8.0"
                          if is_qnx
                          else "Deterministic Safety Shell — failover report")))
    )
    page_subtitle = subtitle or (
        "Inference inline in the control thread · same 2 s stall" if is_baseline
        else ("Imported guest telemetry · replay only" if is_imported
              else ("Synthetic memory pressure · probe + backpressure signal"
                    if is_contention
                    else ("QNX 8.0 on QSTI for QEMU · guest-observed failover"
                          if is_qnx
                          else "Two processes · 100 Hz executor · local fallback · adversarial planner")))
    )
    if is_baseline:
        note_html = (
            "This is the counterfactual: inference/planning executes inline in "
            "the 100 Hz control thread. During the injected stall no control "
            "cycle can run and no fallback can execute. Same safety shell, same "
            "100 Hz loop, no process boundary."
        )
        last_label = "Missed periods"
        last_value = summary.get("missed_periods", 0)
        demonstrates_html = (
            "<li>Planning/inference is inline in the control thread; the 2 s "
            "fault blocks the 100 Hz loop.</li>"
            "<li>No separate process exists to keep running, so no local "
            "fallback can execute during the stall.</li>"
            "<li>The wake-late spike and missed periods are the cost of mixing "
            "probabilistic work with a hard-real-time loop in one process.</li>"
            f"<li>Mode occupancy: {html.escape(mode_summary)}.</li>"
            "<li>Compare with the failover report: the same executor, separated "
            "from the planner, keeps its deadline.</li>"
        )
        reproduce = ("<code>make</code> · <code>make test</code> · "
                     "<code>python3 tools/run_baseline.py --outdir results</code>")
    elif is_qnx:
        note_html = (
            "This report was generated from telemetry collected inside QNX 8.0 "
            "running on the Quick Start Target Image for QEMU. It shows "
            "guest-observed timings on a virtual platform, not silicon "
            "memory-bus characterization. Platform badges come from the guest "
            "ready file."
        )
        last_label = "Mode transitions"
        last_value = summary.get("mode_switch_count", 0)
        demonstrates_html = (
            "<li>The planner is a separate, untrusted process; QNX process "
            "isolation keeps it away from the 100 Hz executor.</li>"
            "<li>The executor validates or rejects plans, owns the local "
            "fallback, and re-arms only after a sustained valid window.</li>"
            f"<li>QNX guest telemetry: {summary.get('cycles', 0)} cycles, "
            f"{summary.get('deadline_misses', 0)} deadline misses.</li>"
            f"<li>Mode occupancy: {html.escape(mode_summary)}.</li>"
            "<li>CPU affinity, SCHED_FIFO and mlockall were all reported by "
            "the guest platform layer.</li>"
            "<li>Only planner-recorded invalid-plan events have timestamps "
            "here; freeze/resume/kill are visible as mode transitions and in "
            "the console log rather than invented event times.</li>"
            "<li>These are QNX-on-QEMU guest timings, not silicon "
            "measurements.</li>"
        )
        reproduce = ("See <code>docs/QNX_SETUP.md</code>; collect with "
                     "<code>qnx/run_demo.sh</code> inside QSTI.")
    elif is_contention:
        note_html = (
            "The planner streams a large buffer to inject synthetic memory "
            "pressure. The executor runs a pointer-chase probe and asserts a "
            "backpressure signal. This is a virtual-platform fault-injection "
            "experiment, not a silicon memory-bus measurement. The safety claim "
            "does not depend on planner cooperation. The orange band marks the "
            "interval where backpressure was asserted."
        )
        last_label = "Mode transitions"
        last_value = summary.get("mode_switch_count", 0)
        probe = summary.get("probe_us", {})
        demonstrates_html = (
            "<li>The planner is a separate untrusted process; its memory stress "
            "cannot block the executor's control thread.</li>"
            f"<li>Probe P99: {probe.get('p99', 0):.2f} us; probe max: "
            f"{probe.get('max', 0):.2f} us.</li>"
            f"<li>Backpressure assertions: "
            f"{summary.get('backpressure_events', 0)}. Probe latency is logged "
            "with deadline and mode data on the same timeline.</li>"
            f"<li>Mode occupancy: {html.escape(mode_summary)}.</li>"
            "<li>Backpressure is a signal, not a dependency: if the planner "
            "ignores it, staleness and validation still force fallback.</li>"
            "<li>This is synthetic virtual-platform contention, not a QNX or "
            "silicon memory-bus measurement.</li>"
        )
        reproduce = ("<code>make</code> · <code>make test</code> · "
                     "<code>python3 tools/run_contention.py --outdir results/contention</code>")
    elif is_imported:
        note_html = (
            "This report was generated from imported telemetry rather than by "
            "the scenario driver. It does not rerun the faults. Platform "
            "capabilities are shown only if a ready file was provided. It is "
            "not a silicon memory-bus characterization."
        )
        last_label = "Mode transitions"
        last_value = summary.get("mode_switch_count", 0)
        demonstrates_html = (
            "<li>This report replays imported telemetry; it does not rerun the "
            "scenario.</li>"
            f"<li>Mode occupancy: {html.escape(mode_summary)}.</li>"
            "<li>Platform badges appear only when a ready file was imported; "
            "an absent badge means the capability was not recorded.</li>"
            "<li>Only events present in the imported event file appear in the "
            "timeline. Do not infer fault-injection times that were not "
            "recorded.</li>"
            "<li>The report does not claim QNX silicon timing or memory-bus "
            "characterization.</li>"
        )
        reproduce = ("See <code>docs/QNX_SETUP.md</code> for the QNX run; "
                     "regenerate with <code>tools/report_from_telemetry.py</code>.")
    else:
        note_html = (
            "This run is a WSL2/Linux software-in-the-loop prototype. It "
            "validates the safety-shell mechanism and process isolation. It is "
            "not a QNX timing measurement and it does not claim silicon "
            "memory-bus characterization. The same C sources also run on QNX "
            "8.0/QSTI; see <code>docs/QNX_RESULTS.md</code>."
        )
        last_label = "Mode transitions"
        last_value = summary.get("mode_switch_count", 0)
        demonstrates_html = (
            "<li>The planner is a separate, untrusted process; killing it "
            "cannot block the executor.</li>"
            "<li>A stale, expired, malformed, or kinematically bad plan is "
            "rejected as a whole.</li>"
            "<li>The executor owns a local deceleration fallback and only "
            "re-arms the AI after a sustained valid-plan window.</li>"
            f"<li>Mode occupancy: {html.escape(mode_summary)}.</li>"
            f"<li>Injected fault episodes: {summary.get('fallback_episodes', 0)} "
            "AI-to-fallback entries and "
            f"{summary.get('rearm_episodes', 0)} controlled re-arms. Each fault "
            "produces at most one fallback entry; there is no transient "
            "fallback/AI chatter.</li>"
            "<li>The control loop logs wake latency, compute time, deadline "
            "misses, and every mode transition from the same timeline.</li>"
        )
        reproduce = ("<code>make</code> · <code>make test</code> · "
                     "<code>python3 tools/run_scenario.py --outdir results</code>")

    if is_contention:
        probe = summary.get("probe_us", {})
        card3_label, card3_value, card3_unit = (
            "Probe P99", f"{probe.get('p99', 0):.1f}", " us")
        card4_label, card4_value, card4_unit = (
            "Probe max", f"{probe.get('max', 0):.1f}", " us")
        card5_label, card5_value, card5_unit = (
            "Backpressure events", str(summary.get("backpressure_events", 0)), "")
    else:
        card3_label, card3_value, card3_unit = (
            "Wake late P99", f"{wake.get('p99', 0):.1f}", " us")
        wake_max = float(wake.get("max", 0.0))
        if wake_max >= 1_000_000:
            card4_label, card4_value, card4_unit = (
                "Wake late max", f"{wake_max / 1_000_000:.2f}", " s")
        else:
            card4_label, card4_value, card4_unit = (
                "Wake late max", f"{wake_max:.1f}", " us")
        card5_label, card5_value, card5_unit = (
            "Compute P99", f"{compute.get('p99', 0):.1f}", " us")

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(page_title)}</title>
<style>
:root {{ color-scheme: light; }}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; background: #f3f4f6; color: #111827;
  font: 15px/1.55 system-ui, -apple-system, Segoe UI, sans-serif;
}}
main {{ max-width: 1240px; margin: 0 auto; padding: 28px 20px 48px; }}
h1 {{ font-size: 26px; margin: 0 0 4px; letter-spacing: -0.02em; }}
h2 {{ font-size: 17px; margin: 28px 0 10px; }}
.sub {{ color: #4b5563; margin: 0 0 18px; }}
.note {{
  background: #fffbeb; border: 1px solid #fde68a; color: #78350f;
  padding: 10px 12px; border-radius: 8px; margin: 12px 0 18px;
  font-size: 13px;
}}
.cards {{ display: grid; grid-template-columns: repeat(6, minmax(0,1fr));
  gap: 10px; margin: 16px 0 18px; }}
.card {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 10px;
  padding: 12px; }}
.card .label {{ font-size: 11px; text-transform: uppercase;
  letter-spacing: .05em; color: #6b7280; }}
.card .value {{ font-size: 22px; font-weight: 650; margin-top: 4px; }}
.card .unit {{ font-size: 12px; color: #6b7280; font-weight: 400; }}
.panel {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 12px;
  padding: 14px; overflow: hidden; }}
.badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px;
  font-size: 12px; font-weight: 600; margin-right: 6px; }}
.badge.ok {{ background: #dcfce7; color: #166534; }}
.badge.bad {{ background: #fee2e2; color: #991b1b; }}
.badge.warn {{ background: #fef3c7; color: #92400e; }}
table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
th, td {{ text-align: left; padding: 7px 8px; border-bottom: 1px solid #e5e7eb; }}
th {{ color: #6b7280; font-weight: 600; }}
code {{ background: #f3f4f6; padding: 1px 5px; border-radius: 4px; }}
ul {{ margin: 6px 0 0 18px; }}
.small {{ font-size: 13px; color: #4b5563; }}
@media (max-width: 900px) {{
  .cards {{ grid-template-columns: repeat(3, minmax(0,1fr)); }}
}}
{EXTRA_CSS}
</style>
</head>
<body>
<main>
  <h1>{html.escape(page_title)}</h1>
  <p class="sub">{html.escape(page_subtitle)}</p>

  <div class="note">
    {note_html}
  </div>

  <div>
    {(
      badge(platform.get('affinity', False), 'CPU affinity')
      + badge(platform.get('rt', False), 'SCHED_FIFO')
      + badge(platform.get('mlock', False), 'mlockall')
    ) if summary.get('platform_recorded', True) else
      '<span class="badge warn">platform capabilities not recorded; pass --ready</span>'}
    <span class="small">platform mask 0x{int(summary.get('platform_mask', 0)):x},
    cpu {html.escape(str(summary.get('cpu', '?')))},
    priority {html.escape(str(summary.get('priority', '?')))}</span>
  </div>

  <div class="cards">
    <div class="card"><div class="label">Cycles</div>
      <div class="value">{summary.get('cycles', 0)}</div></div>
    <div class="card"><div class="label">Deadline misses</div>
      <div class="value">{summary.get('deadline_misses', 0)}</div></div>
    <div class="card"><div class="label">{card3_label}</div>
      <div class="value">{card3_value}<span class="unit">{card3_unit}</span></div></div>
    <div class="card"><div class="label">{card4_label}</div>
      <div class="value">{card4_value}<span class="unit">{card4_unit}</span></div></div>
    <div class="card"><div class="label">{card5_label}</div>
      <div class="value">{card5_value}<span class="unit">{card5_unit}</span></div></div>
    <div class="card"><div class="label">{last_label}</div>
      <div class="value">{last_value}</div></div>
  </div>

{comparison_html}

{dual_html}

  <div class="panel">{svg}</div>

{animation_html}

  <h2>What this demonstrates</h2>
  <ul>
    {demonstrates_html}
  </ul>

  <h2>Fault timeline</h2>
  <div class="panel"><table>
    <thead><tr><th>time (s)</th><th>event</th><th>detail</th></tr></thead>
    <tbody>{''.join(events_rows)}</tbody>
  </table></div>

  <h2>Mode transitions</h2>
  <div class="panel"><table>
    <thead><tr><th>time (s)</th><th>mode</th><th>switch #</th></tr></thead>
    <tbody>{''.join(transition_rows)}</tbody>
  </table></div>

  <h2>Reproduce</h2>
  <p class="small">
    {reproduce}
  </p>
</main>
</body>
</html>
"""
    out_path.write_text(page)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("telemetry")
    parser.add_argument("events")
    parser.add_argument("summary")
    parser.add_argument("output")
    args = parser.parse_args()
    summary = json.loads(Path(args.summary).read_text())
    generate_report(Path(args.telemetry), Path(args.events), summary,
                    Path(args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
