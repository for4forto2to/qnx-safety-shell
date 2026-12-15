"""Comparison and Canvas 2D animation helpers for self-contained reports.

The animation is intentionally a *visualization* of the one-dimensional
arc-length telemetry, not a second physics simulation.  Every plotted state is
read from the telemetry CSV rows; the fixed track mapping only turns arc length
into a 2-D picture.
"""

from __future__ import annotations

import html
import json
from typing import Any, Iterable


MODE_NAMES = {0: "BOOT", 1: "AI", 2: "FALLBACK", 3: "STOPPED"}
MODE_COLORS = {
    0: "#9ca3af",
    1: "#2563eb",
    2: "#d97706",
    3: "#4b5563",
}


def _num(row: dict[str, Any], key: str, default: float = 0.0) -> float:
    try:
        return float(row.get(key, default))
    except (TypeError, ValueError):
        return default


def _fmt_us(value: float) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.2f} s"
    return f"{value:,.1f} µs"


def _cmp_row(label: str, main: Any, base: Any, main_bad: bool = False,
             base_bad: bool = False) -> str:
    main_class = ' class="cmp-bad"' if main_bad else ""
    base_class = ' class="cmp-bad"' if base_bad else ""
    return (
        f"<tr><th>{html.escape(label)}</th>"
        f"<td{main_class}>{html.escape(str(main))}</td>"
        f"<td{base_class}>{html.escape(str(base))}</td></tr>"
    )


def comparison_section(summary: dict[str, Any],
                       baseline: dict[str, Any],
                       current_label: str,
                       baseline_label: str,
                       baseline_href: str | None = None) -> str:
    """Return a baseline-vs-scheme section built from two summaries."""

    main_missed = int(summary.get("missed_periods", 0))
    base_missed = int(baseline.get("missed_periods", 0))
    main_max = float(summary.get("wake_late_us", {}).get("max", 0.0))
    base_max = float(baseline.get("wake_late_us", {}).get("max", 0.0))
    max_missed = max(1, main_missed, base_missed)

    def missed_width(value: int) -> str:
        return f"{100.0 * value / max_missed:.1f}%"

    rows = [
        _cmp_row(
            "Control cycles",
            summary.get("cycles", 0),
            baseline.get("cycles", 0),
        ),
        _cmp_row(
            "Deadline misses",
            summary.get("deadline_misses", 0),
            baseline.get("deadline_misses", 0),
            base_bad=baseline.get("deadline_misses", 0) > 0,
        ),
        _cmp_row(
            "Control periods lost",
            main_missed,
            base_missed,
            base_bad=base_missed > 0,
        ),
        _cmp_row(
            "Wake-late P99",
            _fmt_us(float(summary.get("wake_late_us", {}).get("p99", 0.0))),
            _fmt_us(float(baseline.get("wake_late_us", {}).get("p99", 0.0))),
        ),
        _cmp_row(
            "Wake-late max",
            _fmt_us(main_max),
            _fmt_us(base_max),
            base_bad=base_max > main_max * 2.0 and base_max > 100_000.0,
        ),
        _cmp_row(
            "Compute P99",
            _fmt_us(float(summary.get("compute_us", {}).get("p99", 0.0))),
            _fmt_us(float(baseline.get("compute_us", {}).get("p99", 0.0))),
        ),
        _cmp_row(
            "AI-to-fallback entries",
            summary.get("fallback_episodes", 0),
            baseline.get("fallback_episodes", 0),
        ),
        _cmp_row(
            "Controlled re-arms",
            summary.get("rearm_episodes", 0),
            baseline.get("rearm_episodes", 0),
        ),
        _cmp_row(
            "Mode transitions",
            summary.get("mode_switch_count", 0),
            baseline.get("mode_switch_count", 0),
        ),
    ]

    link = ""
    if baseline_href:
        link = (
            f' <a href="{html.escape(baseline_href)}">Open the baseline '
            "report</a>."
        )
    return (
        '<section class="compare">'
        '<div class="compare-head">'
        "<h2>Two-process vs inline baseline</h2>"
        '<span class="small">Same control code, same 2 s inline stall; '
        "the baseline has no separate planner process.</span>"
        "</div>"
        '<div class="cmp-hero">'
        '<div class="cmp-hero-item">'
        '<div class="label">Control periods lost</div>'
        f'<div class="cmp-hero-value">{main_missed}'
        '<span class="cmp-vs">vs</span>'
        f'{base_missed}</div>'
        f'<div class="small">{html.escape(current_label)} · '
        f'{html.escape(baseline_label)}</div>'
        "</div>"
        '<div class="cmp-hero-item">'
        '<div class="label">Worst wake-late</div>'
        f'<div class="cmp-hero-value">{html.escape(_fmt_us(main_max))}'
        '<span class="cmp-vs">vs</span>'
        f'{html.escape(_fmt_us(base_max))}</div>'
        '<div class="small">one bad plan vs one blocked control thread</div>'
        "</div>"
        "</div>"
        '<div class="cmp-bars" aria-label="Control periods lost comparison">'
        f'<div class="cmp-bar-row"><span>{html.escape(current_label)}</span>'
        f'<div class="cmp-track"><div class="cmp-fill cmp-good" '
        f'style="width:{missed_width(main_missed)}"></div></div>'
        f'<strong>{main_missed}</strong></div>'
        f'<div class="cmp-bar-row"><span>{html.escape(baseline_label)}</span>'
        f'<div class="cmp-track"><div class="cmp-fill cmp-bad" '
        f'style="width:{missed_width(base_missed)}"></div></div>'
        f"<strong>{base_missed}</strong></div>"
        "</div>"
        '<div class="panel cmp-table-panel"><table>'
        f"<thead><tr><th>Metric</th><th>{html.escape(current_label)}</th>"
        f"<th>{html.escape(baseline_label)}</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table></div>"
        f'<p class="small cmp-caption">{link}</p>'
        "</section>"
    )


def _telemetry_arrays(rows: Iterable[dict[str, Any]]) -> list[list[float | int]]:
    out: list[list[float | int]] = []
    for row in rows:
        out.append([
            round(_num(row, "time_s"), 4),
            round(_num(row, "s"), 4),
            round(_num(row, "s_ref"), 4),
            round(_num(row, "v"), 4),
            round(_num(row, "v_ref"), 4),
            int(_num(row, "mode")),
            int(_num(row, "plan_ok")),
            round(_num(row, "plan_age_ms"), 2),
            round(_num(row, "wake_late_us"), 1),
            int(_num(row, "deadline_miss")),
            int(_num(row, "backpressure")),
        ])
    return out


def vehicle_animation(rows: list[dict[str, Any]],
                      events: list[dict[str, Any]],
                      label: str,
                      source_label: str) -> str:
    """Return a self-contained Canvas 2D vehicle animation section."""

    data_rows = _telemetry_arrays(rows)
    if not data_rows:
        return ""
    max_s = max(
        max(row[1] for row in data_rows),
        max(row[2] for row in data_rows),
        0.0,
    )
    duration = max(0.1, float(data_rows[-1][0]))
    data = {
        "rows": data_rows,
        "events": [
            {
                "t": round(_num(event, "time_s"), 3),
                "label": str(event.get("label", "")),
            }
            for event in events
        ],
        "duration": round(duration, 3),
        "sMax": round(max(1.0, max_s * 1.08 + 0.15), 3),
        "modeNames": {str(k): v for k, v in MODE_NAMES.items()},
        "modeColors": {str(k): v for k, v in MODE_COLORS.items()},
    }
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=True)
    payload = payload.replace("</", "<\\/")

    template = """<section class="anim-section">
  <div class="compare-head">
    <h2>Vehicle animation</h2>
    <span class="small">Canvas 2D · driven by CSV telemetry rows</span>
  </div>
  <div class="panel anim-panel">
    <div class="anim-hud">
      <span id="qss-anim-mode" class="badge">BOOT</span>
      <span class="anim-reading">time <strong id="qss-anim-time">0.00</strong> s</span>
      <span class="anim-reading">speed <strong id="qss-anim-speed">0.00</strong> m/s</span>
      <span class="anim-reading">s <strong id="qss-anim-s">0.00</strong> m</span>
      <span class="anim-reading">ref <strong id="qss-anim-ref">0.00</strong> m</span>
      <span class="anim-reading">plan age <strong id="qss-anim-age">0</strong> ms</span>
      <span class="anim-reading">wake late <strong id="qss-anim-late">0</strong> µs</span>
      <span id="qss-anim-gap" class="anim-alert" hidden>NO TELEMETRY · CONTROL GAP</span>
      <span id="qss-anim-miss" class="anim-alert" hidden>DEADLINE MISS</span>
    </div>
    <canvas id="qss-anim-canvas" width="1180" height="430"
            aria-label="Vehicle animation driven by telemetry"></canvas>
    <div class="anim-controls">
      <button id="qss-anim-play" type="button">Play</button>
      <button id="qss-anim-reset" type="button">Reset</button>
      <label>Speed
        <select id="qss-anim-rate">
          <option value="0.5">0.5×</option>
          <option value="1" selected>1×</option>
          <option value="2">2×</option>
          <option value="4">4×</option>
        </select>
      </label>
      <input id="qss-anim-scrub" type="range" min="0" max="__DURATION__"
             step="0.01" value="0" aria-label="Telemetry time">
      <span class="small"><span id="qss-anim-scrub-label">0.00</span> s</span>
    </div>
    <p class="small anim-caption">
      <strong>__LABEL__</strong> · data source <code>__SOURCE__</code>.
      The 2-D road is a fixed visualization mapping of the one-dimensional
      arc-length telemetry; lateral dynamics are not simulated. The car turns
      orange in FALLBACK and gray in STOPPED. The lower strip shows mode
      occupancy, red bands mark a missing telemetry gap, and vertical ticks
      mark recorded events.
    </p>
  </div>
</section>
<script id="qss-anim-data" type="application/json">__DATA__</script>
<script>
(function () {
  "use strict";
  const data = JSON.parse(document.getElementById("qss-anim-data").textContent);
  const rows = data.rows;
  const events = data.events || [];
  const canvas = document.getElementById("qss-anim-canvas");
  const ctx = canvas.getContext("2d");
  const modeNames = data.modeNames || {};
  const modeColors = data.modeColors || {};
  const W = canvas.width;
  const H = canvas.height;
  const roadX0 = 80;
  const roadX1 = 1120;
  const roadY = 220;
  const roadAmp = 58;
  const sMax = data.sMax;
  const tMax = data.duration;
  const track = (s) => {
    const u = Math.max(0, Math.min(1, s / sMax));
    const x = roadX0 + u * (roadX1 - roadX0);
    const y = roadY + Math.sin(u * Math.PI * 2 * 1.5) * roadAmp;
    return {x: x, y: y};
  };
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const roundRect = (x, y, w, h, r) => {
    const rr = Math.min(r, Math.abs(w) / 2, Math.abs(h) / 2);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  };
  const modeRuns = [];
  let runStart = rows[0][0];
  let runMode = rows[0][5];
  for (let i = 1; i < rows.length; i++) {
    if (rows[i][5] !== runMode) {
      modeRuns.push([runStart, rows[i][0], runMode]);
      runStart = rows[i][0];
      runMode = rows[i][5];
    }
  }
  modeRuns.push([runStart, rows[rows.length - 1][0], runMode]);

  const gaps = [];
  for (let i = 0; i < rows.length - 1; i++) {
    if (rows[i + 1][0] - rows[i][0] > 0.05) {
      gaps.push([rows[i][0], rows[i + 1][0]]);
    }
  }

  function frameAt(t) {
    let lo = 0;
    let hi = rows.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (rows[mid][0] <= t) lo = mid; else hi = mid - 1;
    }
    const a = rows[lo];
    const b = rows[Math.min(lo + 1, rows.length - 1)];
    const hasGap = t > a[0] && t < b[0] && (b[0] - a[0] > 0.05);
    if (hasGap || b[0] <= a[0]) {
      return {
        s: a[1], sr: a[2], v: a[3], vr: a[4], mode: a[5], planOk: a[6],
        age: a[7], late: a[8], miss: a[9], bp: a[10], gap: hasGap,
      };
    }
    const u = clamp((t - a[0]) / (b[0] - a[0]), 0, 1);
    const lerp = (x, y) => x + (y - x) * u;
    return {
      s: lerp(a[1], b[1]), sr: lerp(a[2], b[2]),
      v: lerp(a[3], b[3]), vr: lerp(a[4], b[4]), mode: a[5],
      planOk: u < 0.5 ? a[6] : b[6],
      age: lerp(a[7], b[7]), late: lerp(a[8], b[8]),
      miss: a[9] || b[9], bp: a[10] || b[10], gap: false,
    };
  }

  function drawTrack() {
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.beginPath();
    for (let i = 0; i <= 180; i++) {
      const p = track(sMax * i / 180);
      if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y);
    }
    ctx.strokeStyle = "#cbd5e1";
    ctx.lineWidth = 98;
    ctx.stroke();
    ctx.strokeStyle = "#f8fafc";
    ctx.lineWidth = 88;
    ctx.stroke();
    ctx.setLineDash([16, 16]);
    ctx.strokeStyle = "#94a3b8";
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.setLineDash([]);
    const start = track(0);
    const finish = track(sMax);
    ctx.fillStyle = "#64748b";
    ctx.font = "600 12px system-ui, sans-serif";
    ctx.fillText("START", start.x - 68, start.y + 4);
    ctx.fillText("FINISH", finish.x + 12, finish.y + 4);
  }

  function drawTrail(t) {
    ctx.beginPath();
    let started = false;
    for (let i = 0; i < rows.length; i++) {
      if (rows[i][0] > t) break;
      const p = track(rows[i][1]);
      if (!started) { ctx.moveTo(p.x, p.y); started = true; }
      else ctx.lineTo(p.x, p.y);
    }
    if (started) {
      ctx.strokeStyle = "rgba(37,99,235,0.18)";
      ctx.lineWidth = 10;
      ctx.lineJoin = "round";
      ctx.stroke();
    }
  }

  function drawReference(frame) {
    const p = track(frame.sr);
    const color = frame.gap ? "#dc2626" : "#64748b";
    ctx.beginPath();
    ctx.arc(p.x, p.y, 13, 0, Math.PI * 2);
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = color;
    ctx.font = "600 11px system-ui, sans-serif";
    ctx.fillText(frame.gap ? "no telemetry" : "ref", p.x + 16, p.y - 14);
  }

  function drawCar(frame) {
    const p = track(frame.s);
    const ahead = track(Math.min(sMax, frame.s + 0.04));
    const behind = track(Math.max(0, frame.s - 0.04));
    const angle = Math.atan2(ahead.y - behind.y, ahead.x - behind.x);
    const color = modeColors[String(frame.mode)] || "#9ca3af";
    ctx.save();
    ctx.translate(p.x, p.y);
    ctx.rotate(angle);
    ctx.fillStyle = "rgba(15,23,42,0.18)";
    roundRect(-30, -18, 60, 36, 9);
    ctx.fill();
    ctx.fillStyle = "#0f172a";
    roundRect(-24, -21, 14, 7, 3);
    ctx.fill();
    roundRect(10, -21, 14, 7, 3);
    ctx.fill();
    roundRect(-24, 14, 14, 7, 3);
    ctx.fill();
    roundRect(10, 14, 14, 7, 3);
    ctx.fill();
    ctx.fillStyle = color;
    roundRect(-26, -15, 52, 30, 9);
    ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,0.82)";
    roundRect(-12, -10, 17, 20, 4);
    ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,0.45)";
    roundRect(-22, -9, 5, 18, 2);
    ctx.fill();
    ctx.fillStyle = "#fef3c7";
    roundRect(21, -10, 4, 6, 2);
    ctx.fill();
    roundRect(21, 4, 4, 6, 2);
    ctx.fill();
    if (frame.gap) {
      ctx.strokeStyle = "#dc2626";
      ctx.lineWidth = 3;
      ctx.setLineDash([5, 4]);
      roundRect(-31, -20, 62, 40, 11);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    ctx.restore();
  }

  function drawTimeline(t) {
    const y = 372;
    const h = 18;
    ctx.fillStyle = "#e5e7eb";
    ctx.fillRect(roadX0, y, roadX1 - roadX0, h);
    const xAt = (time) => roadX0 + (clamp(time / tMax, 0, 1)) * (roadX1 - roadX0);
    for (const run of modeRuns) {
      ctx.fillStyle = modeColors[String(run[2])] || "#9ca3af";
      ctx.globalAlpha = 0.8;
      ctx.fillRect(xAt(run[0]), y, Math.max(1, xAt(run[1]) - xAt(run[0])), h);
    }
    ctx.globalAlpha = 1;
    for (const gap of gaps) {
      ctx.fillStyle = "rgba(220,38,38,0.35)";
      ctx.fillRect(xAt(gap[0]), y, Math.max(1, xAt(gap[1]) - xAt(gap[0])), h);
    }
    for (const event of events) {
      if (event.t < 0 || event.t > tMax) continue;
      ctx.strokeStyle = String(event.label || "").startsWith("SIG")
        ? "#b91c1c" : "#a16207";
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(xAt(event.t), y - 6);
      ctx.lineTo(xAt(event.t), y + h + 6);
      ctx.stroke();
    }
    ctx.setLineDash([]);
    const px = xAt(t);
    ctx.strokeStyle = "#111827";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(px, y - 9);
    ctx.lineTo(px, y + h + 9);
    ctx.stroke();
    ctx.fillStyle = "#111827";
    ctx.font = "600 11px system-ui, sans-serif";
    ctx.fillText("mode + recorded events", roadX0, y - 10);
  }

  function updateHud(frame, t) {
    const modeEl = document.getElementById("qss-anim-mode");
    const color = modeColors[String(frame.mode)] || "#9ca3af";
    modeEl.textContent = modeNames[String(frame.mode)] || String(frame.mode);
    modeEl.style.background = color + "22";
    modeEl.style.color = color;
    document.getElementById("qss-anim-time").textContent = t.toFixed(2);
    document.getElementById("qss-anim-speed").textContent = frame.v.toFixed(2);
    document.getElementById("qss-anim-s").textContent = frame.s.toFixed(2);
    document.getElementById("qss-anim-ref").textContent = frame.sr.toFixed(2);
    document.getElementById("qss-anim-age").textContent = frame.age.toFixed(0);
    document.getElementById("qss-anim-late").textContent = frame.late.toFixed(0);
    document.getElementById("qss-anim-gap").hidden = !frame.gap;
    document.getElementById("qss-anim-miss").hidden = !(frame.miss === 1);
    document.getElementById("qss-anim-scrub-label").textContent = t.toFixed(2);
    const scrub = document.getElementById("qss-anim-scrub");
    if (document.activeElement !== scrub) scrub.value = String(t);
  }

  function render(t) {
    const frame = frameAt(t);
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = "#f8fafc";
    ctx.fillRect(0, 0, W, H);
    drawTrack();
    drawTrail(t);
    drawReference(frame);
    drawCar(frame);
    drawTimeline(t);
    updateHud(frame, t);
  }

  let simTime = 0;
  let playing = false;
  let rate = 1;
  let last = 0;
  const playBtn = document.getElementById("qss-anim-play");
  const resetBtn = document.getElementById("qss-anim-reset");
  const scrub = document.getElementById("qss-anim-scrub");
  const rateSel = document.getElementById("qss-anim-rate");
  const params = new URLSearchParams(window.location.search);
  if (params.has("t")) {
    simTime = clamp(parseFloat(params.get("t")) || 0, 0, tMax);
  }
  function setPlaying(value) {
    playing = value;
    playBtn.textContent = playing ? "Pause" : "Play";
  }
  playBtn.addEventListener("click", () => setPlaying(!playing));
  resetBtn.addEventListener("click", () => {
    simTime = 0;
    setPlaying(false);
    render(simTime);
  });
  rateSel.addEventListener("change", () => { rate = parseFloat(rateSel.value) || 1; });
  scrub.addEventListener("input", () => {
    simTime = clamp(parseFloat(scrub.value) || 0, 0, tMax);
    setPlaying(false);
    render(simTime);
  });
  function loop(ts) {
    if (!last) last = ts;
    const dt = Math.min(0.1, (ts - last) / 1000);
    last = ts;
    if (playing) {
      simTime += dt * rate;
      if (simTime >= tMax) {
        simTime = tMax;
        setPlaying(false);
      }
      render(simTime);
    }
    window.requestAnimationFrame(loop);
  }
  render(simTime);
  if (params.get("play") === "1") setPlaying(true);
  window.requestAnimationFrame(loop);
})();
</script>
"""
    return (
        template
        .replace("__DURATION__", f"{duration:.2f}")
        .replace("__LABEL__", html.escape(label))
        .replace("__SOURCE__", html.escape(source_label))
        .replace("__DATA__", payload)
    )


def _brief_metrics(summary: dict[str, Any]) -> dict[str, float | int]:
    return {
        "cycles": int(summary.get("cycles", 0)),
        "deadline_misses": int(summary.get("deadline_misses", 0)),
        "missed_periods": int(summary.get("missed_periods", 0)),
        "wake_p99_us": round(
            float(summary.get("wake_late_us", {}).get("p99", 0.0)), 2),
        "wake_max_us": round(
            float(summary.get("wake_late_us", {}).get("max", 0.0)), 2),
        "platform_mask": int(summary.get("platform_mask", 0)),
    }


def _fault_window(events: list[dict[str, Any]],
                  rows: list[dict[str, Any]]) -> tuple[float, float]:
    start = end = None
    for event in events:
        label = str(event.get("label", ""))
        t = _num(event, "time_s")
        if label in ("fault_start", "invalid_start"):
            start = t
        elif label in ("fault_end", "invalid_end") and start is not None:
            end = t
            break
    if start is None:
        for prev, row in zip(rows, rows[1:]):
            if _num(row, "time_s") - _num(prev, "time_s") > 0.05:
                start = _num(prev, "time_s")
                end = _num(row, "time_s")
                break
    if start is None:
        start = 0.0
        end = 0.0
    if end is None:
        end = start + 2.0
    return start, end


def dual_vehicle_animation(
    current_rows: list[dict[str, Any]],
    baseline_rows: list[dict[str, Any]],
    current_events: list[dict[str, Any]],
    baseline_events: list[dict[str, Any]],
    current_summary: dict[str, Any],
    baseline_summary: dict[str, Any],
    current_label: str,
    baseline_label: str,
    current_source: str,
    baseline_source: str,
) -> str:
    """Return a two-lane baseline-vs-safety-shell animation.

    Both lanes use the recorded telemetry rows.  Each lane has its own
    arc-length range, so the two vehicles are normalized to their lane for a
    visual side-by-side; absolute positions remain in the data and HUD.
    """

    current_data = _telemetry_arrays(current_rows)
    baseline_data = _telemetry_arrays(baseline_rows)
    if not current_data or not baseline_data:
        return ""
    fault_start, fault_end = _fault_window(baseline_events, baseline_rows)
    duration = max(0.1, float(current_data[-1][0]),
                   float(baseline_data[-1][0]))
    data = {
        "current": {
            "rows": current_data,
            "label": current_label,
            "metrics": _brief_metrics(current_summary),
            "sMax": round(max(
                max(row[1] for row in current_data),
                max(row[2] for row in current_data), 0.0) * 1.08 + 0.15, 3),
        },
        "baseline": {
            "rows": baseline_data,
            "label": baseline_label,
            "metrics": _brief_metrics(baseline_summary),
            "sMax": round(max(
                max(row[1] for row in baseline_data),
                max(row[2] for row in baseline_data), 0.0) * 1.08 + 0.15, 3),
        },
        "fault": {"start": round(fault_start, 3), "end": round(fault_end, 3)},
        "duration": round(duration, 3),
        "modeNames": {str(k): v for k, v in MODE_NAMES.items()},
        "modeColors": {str(k): v for k, v in MODE_COLORS.items()},
    }
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=True)
    payload = payload.replace("</", "<\\/")

    template = """<section class="dual-section">
  <div class="compare-head">
    <h2>Dual-track comparison</h2>
    <span class="small">same 2 s fault window · real telemetry rows · Canvas 2D</span>
  </div>
  <div class="panel dual-panel">
    <div class="dual-hud-row">
      <div class="dual-hud-lane dual-hud-baseline">
        <span class="dual-tag">INLINE BASELINE</span>
        <span>__BASELINE_LABEL__</span>
        <strong>__BASELINE_SUMMARY__</strong>
      </div>
      <div class="dual-hud-lane dual-hud-qnx">
        <span class="dual-tag">QNX SAFETY SHELL</span>
        <span>__CURRENT_LABEL__</span>
        <strong>__CURRENT_SUMMARY__</strong>
      </div>
    </div>
    <div class="dual-hud-row dual-hud-live">
      <span>time <strong id="qss-dual-time">0.00</strong> s</span>
      <span id="qss-dual-baseline-state" class="dual-live-baseline">INLINE PLANNER</span>
      <span>QNX mode <strong id="qss-dual-qnx-mode" class="badge">AI</strong></span>
    </div>
    <canvas id="qss-dual-canvas" width="1180" height="470"
            aria-label="Dual-track baseline and safety-shell animation"></canvas>
    <div class="anim-controls">
      <button id="qss-dual-play" type="button">Play</button>
      <button id="qss-dual-reset" type="button">Reset</button>
      <label>Speed
        <select id="qss-dual-rate">
          <option value="0.5">0.5×</option>
          <option value="1" selected>1×</option>
          <option value="2">2×</option>
          <option value="4">4×</option>
        </select>
      </label>
      <input id="qss-dual-scrub" type="range" min="0" max="__DURATION__"
             step="0.01" value="0" aria-label="Comparison time">
      <span class="small"><span id="qss-dual-scrub-label">0.00</span> s</span>
    </div>
    <p class="small anim-caption">
      <strong>__BASELINE_LABEL__</strong> vs
      <strong>__CURRENT_LABEL__</strong>. Both lanes start at the recorded
      timeline origin. The 2 s fault window is aligned to the planner freeze
      (recorded in the baseline at __FAULT_START__ s); a QNX fallback follows
      when the plan freshness window expires. Each lane is normalized to its
      own arc-length range for visual comparison; absolute values are in the
      HUD and telemetry CSVs.
    </p>
  </div>
</section>
<script id="qss-dual-data" type="application/json">__DATA__</script>
<script>
(function () {
  "use strict";
  const data = JSON.parse(document.getElementById("qss-dual-data").textContent);
  const canvas = document.getElementById("qss-dual-canvas");
  const ctx = canvas.getContext("2d");
  const modeColors = data.modeColors || {};
  const modeNames = data.modeNames || {};
  const current = data.current;
  const baseline = data.baseline;
  const tMax = data.duration;
  const W = canvas.width;
  const H = canvas.height;
  const roadX0 = 80;
  const roadX1 = 1120;
  const lanes = {
    baseline: {y: 126, amp: 27, color: "#64748b", sMax: baseline.sMax},
    current: {y: 292, amp: 27, color: "#059669", sMax: current.sMax},
  };
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const track = (s, lane) => {
    const u = clamp(s / lane.sMax, 0, 1);
    return {
      x: roadX0 + u * (roadX1 - roadX0),
      y: lane.y + Math.sin(u * Math.PI * 2 * 1.3) * lane.amp,
    };
  };
  const roundRect = (x, y, w, h, r) => {
    const rr = Math.min(r, Math.abs(w) / 2, Math.abs(h) / 2);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  };
  function frameAt(rows, t) {
    let lo = 0;
    let hi = rows.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (rows[mid][0] <= t) lo = mid; else hi = mid - 1;
    }
    const a = rows[lo];
    const b = rows[Math.min(lo + 1, rows.length - 1)];
    const hasGap = t > a[0] && t < b[0] && (b[0] - a[0] > 0.05);
    if (hasGap || b[0] <= a[0]) {
      return {
        s: a[1], sr: a[2], v: a[3], mode: a[5], miss: a[9],
        gap: hasGap,
      };
    }
    const u = clamp((t - a[0]) / (b[0] - a[0]), 0, 1);
    const lerp = (x, y) => x + (y - x) * u;
    return {
      s: lerp(a[1], b[1]), sr: lerp(a[2], b[2]),
      v: lerp(a[3], b[3]), mode: a[5], miss: a[9] || b[9], gap: false,
    };
  }
  function modeRuns(rows) {
    const runs = [];
    let start = rows[0][0];
    let mode = rows[0][5];
    for (let i = 1; i < rows.length; i++) {
      if (rows[i][5] !== mode) {
        runs.push([start, rows[i][0], mode]);
        start = rows[i][0];
        mode = rows[i][5];
      }
    }
    runs.push([start, rows[rows.length - 1][0], mode]);
    return runs;
  }
  const baselineRuns = modeRuns(baseline.rows);
  const currentRuns = modeRuns(current.rows);
  function drawRoad(lane) {
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.beginPath();
    for (let i = 0; i <= 140; i++) {
      const p = track(lane.sMax * i / 140, lane);
      if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y);
    }
    ctx.strokeStyle = "#cbd5e1";
    ctx.lineWidth = 72;
    ctx.stroke();
    ctx.strokeStyle = "#f8fafc";
    ctx.lineWidth = 64;
    ctx.stroke();
    ctx.setLineDash([13, 13]);
    ctx.strokeStyle = "#94a3b8";
    ctx.lineWidth = 2.5;
    ctx.stroke();
    ctx.setLineDash([]);
  }
  function drawTrail(rows, lane, t) {
    ctx.beginPath();
    let started = false;
    for (let i = 0; i < rows.length; i++) {
      if (rows[i][0] > t) break;
      const p = track(rows[i][1], lane);
      if (!started) { ctx.moveTo(p.x, p.y); started = true; }
      else ctx.lineTo(p.x, p.y);
    }
    if (started) {
      ctx.strokeStyle = "rgba(37,99,235,0.16)";
      ctx.lineWidth = 9;
      ctx.stroke();
    }
  }
  function drawCar(frame, lane, isBaseline) {
    const p = track(frame.s, lane);
    const ahead = track(Math.min(lane.sMax, frame.s + 0.04), lane);
    const behind = track(Math.max(0, frame.s - 0.04), lane);
    const angle = Math.atan2(ahead.y - behind.y, ahead.x - behind.x);
    const color = isBaseline
      ? "#64748b"
      : (modeColors[String(frame.mode)] || "#9ca3af");
    ctx.save();
    ctx.translate(p.x, p.y);
    ctx.rotate(angle);
    ctx.fillStyle = "rgba(15,23,42,0.16)";
    roundRect(-24, -14, 48, 28, 8);
    ctx.fill();
    ctx.fillStyle = "#0f172a";
    roundRect(-19, -17, 11, 5, 2.5);
    ctx.fill();
    roundRect(8, -17, 11, 5, 2.5);
    ctx.fill();
    roundRect(-19, 12, 11, 5, 2.5);
    ctx.fill();
    roundRect(8, 12, 11, 5, 2.5);
    ctx.fill();
    ctx.fillStyle = color;
    roundRect(-21, -12, 42, 24, 7);
    ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,0.82)";
    roundRect(-9, -8, 14, 16, 3.5);
    ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,0.42)";
    roundRect(-18, -7, 4, 14, 2);
    ctx.fill();
    if (frame.gap) {
      ctx.strokeStyle = "#dc2626";
      ctx.lineWidth = 3;
      ctx.setLineDash([5, 4]);
      roundRect(-26, -16, 52, 32, 9);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    if (!isBaseline && frame.mode !== 1) {
      ctx.strokeStyle = "#059669";
      ctx.lineWidth = 2.5;
      roundRect(-29, -19, 58, 38, 12);
      ctx.stroke();
    }
    ctx.restore();
  }
  function drawFaultBand() {
    const x0 = roadX0 + clamp(data.fault.start / tMax, 0, 1) * (roadX1 - roadX0);
    const x1 = roadX0 + clamp(data.fault.end / tMax, 0, 1) * (roadX1 - roadX0);
    ctx.fillStyle = "rgba(220,38,38,0.065)";
    ctx.fillRect(x0, 72, Math.max(1, x1 - x0), 306);
    ctx.strokeStyle = "#b91c1c";
    ctx.lineWidth = 1.5;
    ctx.setLineDash([5, 4]);
    ctx.beginPath();
    ctx.moveTo(x0, 72);
    ctx.lineTo(x0, 378);
    ctx.moveTo(x1, 72);
    ctx.lineTo(x1, 378);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#991b1b";
    ctx.font = "600 11px system-ui, sans-serif";
    ctx.fillText("2 s fault window", x0 + 6, 86);
  }
  function drawTimeline(t) {
    const xAt = (time) => roadX0 + clamp(time / tMax, 0, 1) * (roadX1 - roadX0);
    const yTop = 398;
    const yBot = 424;
    const h = 14;
    ctx.fillStyle = "#e5e7eb";
    ctx.fillRect(roadX0, yTop, roadX1 - roadX0, h);
    ctx.fillRect(roadX0, yBot, roadX1 - roadX0, h);
    for (const run of baselineRuns) {
      ctx.fillStyle = "#94a3b8";
      ctx.fillRect(xAt(run[0]), yTop, Math.max(1, xAt(run[1]) - xAt(run[0])), h);
    }
    for (const run of currentRuns) {
      ctx.fillStyle = modeColors[String(run[2])] || "#9ca3af";
      ctx.fillRect(xAt(run[0]), yBot, Math.max(1, xAt(run[1]) - xAt(run[0])), h);
    }
    ctx.fillStyle = "rgba(220,38,38,0.45)";
    ctx.fillRect(xAt(data.fault.start), yTop,
      Math.max(1, xAt(data.fault.end) - xAt(data.fault.start)), h);
    const px = xAt(t);
    ctx.strokeStyle = "#111827";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(px, 390);
    ctx.lineTo(px, 450);
    ctx.stroke();
    ctx.fillStyle = "#374151";
    ctx.font = "600 11px system-ui, sans-serif";
    ctx.fillText("baseline", roadX0 - 62, yTop + 11);
    ctx.fillText("QNX", roadX0 - 62, yBot + 11);
  }
  function updateHud(baselineFrame, currentFrame, t) {
    const qnxMode = document.getElementById("qss-dual-qnx-mode");
    const color = modeColors[String(currentFrame.mode)] || "#9ca3af";
    qnxMode.textContent = modeNames[String(currentFrame.mode)] || String(currentFrame.mode);
    qnxMode.style.background = color + "22";
    qnxMode.style.color = color;
    document.getElementById("qss-dual-time").textContent = t.toFixed(2);
    document.getElementById("qss-dual-baseline-state").textContent =
      baselineFrame.gap ? "NO TELEMETRY · CONTROL GAP" : "INLINE PLANNER";
    document.getElementById("qss-dual-scrub-label").textContent = t.toFixed(2);
    const scrub = document.getElementById("qss-dual-scrub");
    if (document.activeElement !== scrub) scrub.value = String(t);
  }
  function render(t) {
    const baselineFrame = frameAt(baseline.rows, t);
    const currentFrame = frameAt(current.rows, t);
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = "#f8fafc";
    ctx.fillRect(0, 0, W, H);
    drawRoad(lanes.baseline);
    drawRoad(lanes.current);
    drawFaultBand();
    drawTrail(baseline.rows, lanes.baseline, t);
    drawTrail(current.rows, lanes.current, t);
    drawCar(baselineFrame, lanes.baseline, true);
    drawCar(currentFrame, lanes.current, false);
    drawTimeline(t);
    updateHud(baselineFrame, currentFrame, t);
  }
  let simTime = 0;
  let playing = false;
  let rate = 1;
  let last = 0;
  const playBtn = document.getElementById("qss-dual-play");
  const resetBtn = document.getElementById("qss-dual-reset");
  const scrub = document.getElementById("qss-dual-scrub");
  const rateSel = document.getElementById("qss-dual-rate");
  const params = new URLSearchParams(window.location.search);
  if (params.has("t")) {
    simTime = clamp(parseFloat(params.get("t")) || 0, 0, tMax);
  }
  function setPlaying(value) {
    playing = value;
    playBtn.textContent = playing ? "Pause" : "Play";
  }
  playBtn.addEventListener("click", () => setPlaying(!playing));
  resetBtn.addEventListener("click", () => {
    simTime = 0;
    setPlaying(false);
    render(simTime);
  });
  rateSel.addEventListener("change", () => { rate = parseFloat(rateSel.value) || 1; });
  scrub.addEventListener("input", () => {
    simTime = clamp(parseFloat(scrub.value) || 0, 0, tMax);
    setPlaying(false);
    render(simTime);
  });
  function loop(ts) {
    if (!last) last = ts;
    const dt = Math.min(0.1, (ts - last) / 1000);
    last = ts;
    if (playing) {
      simTime += dt * rate;
      if (simTime >= tMax) {
        simTime = tMax;
        setPlaying(false);
      }
      render(simTime);
    }
    window.requestAnimationFrame(loop);
  }
  render(simTime);
  if (params.get("play") === "1") setPlaying(true);
  window.requestAnimationFrame(loop);
})();
</script>
"""
    return (
        template
        .replace("__BASELINE_LABEL__", html.escape(baseline_label))
        .replace("__CURRENT_LABEL__", html.escape(current_label))
        .replace("__BASELINE_SUMMARY__", html.escape(
            f"{baseline_summary.get('cycles', 0)} cycles · "
            f"{baseline_summary.get('missed_periods', 0)} periods lost · "
            f"max {_fmt_us(float(baseline_summary.get('wake_late_us', {}).get('max', 0)))}"))
        .replace("__CURRENT_SUMMARY__", html.escape(
            f"{current_summary.get('cycles', 0)} cycles · "
            f"{current_summary.get('deadline_misses', 0)} deadline misses · "
            f"P99 {current_summary.get('wake_late_us', {}).get('p99', 0):.1f} µs"))
        .replace("__FAULT_START__", f"{fault_start:.3f}")
        .replace("__DURATION__", f"{duration:.2f}")
        .replace("__DATA__", payload)
    )


EXTRA_CSS = """
.compare-head { display: flex; align-items: baseline; justify-content: space-between;
  gap: 12px; flex-wrap: wrap; }
.compare-head h2 { margin-bottom: 6px; }
.compare { margin-top: 26px; }
.cmp-hero { display: grid; grid-template-columns: 1fr 1fr; gap: 10px;
  margin: 12px 0; }
.cmp-hero-item { background: #fff; border: 1px solid #e5e7eb;
  border-radius: 10px; padding: 12px 14px; }
.cmp-hero-item .label { font-size: 11px; text-transform: uppercase;
  letter-spacing: .05em; color: #6b7280; }
.cmp-hero-value { font-size: 24px; font-weight: 700; letter-spacing: -0.02em;
  margin: 2px 0 4px; }
.cmp-vs { font-size: 13px; font-weight: 500; color: #6b7280;
  margin: 0 8px; }
.cmp-bars { background: #fff; border: 1px solid #e5e7eb;
  border-radius: 10px; padding: 12px 14px; margin: 10px 0; }
.cmp-bar-row { display: grid; grid-template-columns: 210px 1fr 44px;
  align-items: center; gap: 10px; margin: 7px 0; font-size: 13px; }
.cmp-track { height: 12px; background: #eef2f7; border-radius: 999px;
  overflow: hidden; }
.cmp-fill { height: 100%; border-radius: 999px; }
.cmp-fill.cmp-good { background: #059669; }
.cmp-fill.cmp-bad { background: #dc2626; }
.cmp-table-panel { margin-top: 12px; }
.cmp-table-panel td.cmp-bad { color: #b91c1c; font-weight: 700; }
.cmp-caption { margin: 10px 0 0; }
.anim-section { margin-top: 26px; }
.anim-panel { padding: 12px; }
.anim-hud { display: flex; align-items: center; flex-wrap: wrap; gap: 7px 14px;
  margin: 2px 0 10px; }
.anim-reading { font-size: 13px; color: #4b5563; }
.anim-reading strong { color: #111827; font-weight: 650; }
.anim-alert { background: #fee2e2; color: #991b1b; border-radius: 6px;
  padding: 2px 8px; font-size: 12px; font-weight: 700; }
.anim-panel canvas { display: block; width: 100%; height: auto;
  border-radius: 8px; background: #f8fafc; }
.anim-controls { display: flex; align-items: center; flex-wrap: wrap;
  gap: 10px; margin-top: 10px; }
.anim-controls button { font: inherit; padding: 5px 14px; border-radius: 7px;
  border: 1px solid #cbd5e1; background: #fff; cursor: pointer; }
.anim-controls button:hover { background: #f8fafc; }
.anim-controls select { font: inherit; padding: 4px 6px; border-radius: 6px;
  border: 1px solid #cbd5e1; background: #fff; }
.anim-controls input[type=range] { flex: 1; min-width: 180px; }
.anim-caption { margin: 10px 0 0; }
.dual-section { margin-top: 26px; }
.dual-panel { padding: 12px; }
.dual-hud-row { display: flex; gap: 10px; flex-wrap: wrap;
  margin-bottom: 9px; }
.dual-hud-lane { flex: 1; min-width: 280px; display: flex; gap: 8px;
  align-items: baseline; flex-wrap: wrap; padding: 8px 10px;
  border-radius: 8px; font-size: 13px; }
.dual-hud-baseline { background: #f1f5f9; border: 1px solid #cbd5e1; }
.dual-hud-qnx { background: #ecfdf5; border: 1px solid #a7f3d0; }
.dual-tag { background: #0f172a; color: #fff; border-radius: 5px;
  padding: 2px 6px; font-size: 10px; font-weight: 700;
  letter-spacing: .04em; }
.dual-hud-live { align-items: center; font-size: 13px; color: #4b5563; }
.dual-live-baseline { background: #fee2e2; color: #991b1b;
  border-radius: 6px; padding: 2px 8px; font-weight: 650; }
.dual-panel canvas { display: block; width: 100%; height: auto;
  border-radius: 8px; background: #f8fafc; }
@media (max-width: 700px) {
  .cmp-hero { grid-template-columns: 1fr; }
  .cmp-bar-row { grid-template-columns: 130px 1fr 36px; }
  .anim-hud { gap: 6px 10px; }
}
"""
