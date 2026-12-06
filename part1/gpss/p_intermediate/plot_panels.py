#!/usr/bin/env python3
"""Build a four-panel comparison from the saved GPSS and Python runs."""

import csv
from collections import defaultdict
from math import ceil, log10
from pathlib import Path
import re
import subprocess
import sys
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "part2_graphics"))
from plot_transition import read_runs

SERIES = (
    (0.10, "#2156a2", ""),
    (0.30, "#00796b", "8 5"),
    (0.50, "#a4480e", "2 4"),
    (0.70, "#7043a2", "11 4 2 4"),
    (0.90, "#a32248", "13 5"),
)


def load_data():
    values = defaultdict(list)
    with (HERE / "results.csv").open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            values[float(row["target_load"])].append((
                int(row["arrivals"]), float(row["mean_wait"]), float(row["mean_sojourn_s"]),
                float(row["loss_percent"]), float(row["utilization_p1"]),
            ))
    for load, name in ((0.10, "p_2_2_2_results.txt"), (0.90, "p0_9/results.txt")):
        path = HERE.parent / name
        sojourns = re.findall(r"^\s*SOJOURN\s+(\d+\.\d+)\s+\d+\.\d+", path.read_text(), re.M)
        for run, sojourn in zip(read_runs(path), sojourns, strict=True):
            values[load].append((
                run.arrivals, run.mean_wait, float(sojourn), run.loss_percent, run.servers[0].utilization,
            ))
    counts = [point[0] for point in values[0.10]]
    for load, _, _ in SERIES:
        if [point[0] for point in values[load]] != counts:
            raise ValueError(f"Arrival counts differ for load {load:.2f}")
    return values, counts


def label(x, y, value, *, size=17, anchor="start", bold=False):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{700 if bold else 400}">{escape(value)}</text>')


def panel(x, y, title, values, counts, field, step):
    width, height = 528, 256
    left, top = x + 53, y + 49
    right, bottom = left + width, top + height
    low, high = map(log10, (counts[0], counts[-1]))
    intervals = ceil(max(p[field] for runs in values.values() for p in runs) / step)

    def px(count):
        return left + 6 + (log10(count) - low) * (width - 12) / (high - low)

    def py(value):
        return bottom - value * (height - 8) / (intervals * step)

    svg = [label(left, y + 26, title, size=23, bold=True)]
    for i in range(intervals + 1):
        tick = i * step
        yy = py(tick)
        tick_label = f"{tick:.2f}".rstrip("0").rstrip(".").replace(".", ",")
        svg.extend([
            f'<path d="M {left} {yy} H {right}" stroke="#dce4ec"/>',
            label(left - 8, yy + 5, tick_label, anchor="end"),
        ])
    for count in (10, 50, 100, 500, 1000, 10000, 50000):
        xx = px(count)
        svg.extend([
            f'<path d="M {xx} {top} V {bottom}" stroke="#eef2f6"/>',
            label(xx, bottom + 24, f"{count:,}".replace(",", " "), size=15, anchor="middle"),
        ])
    svg.append(f'<path d="M {left} {top} V {bottom} H {right}" fill="none" stroke="#66758a"/>')
    for load, color, dash in SERIES:
        coords = [(px(p[0]), py(p[field])) for p in values[load]]
        points = " ".join(f"{xx:.2f},{yy:.2f}" for xx, yy in coords)
        stroke = f' stroke-dasharray="{dash}"' if dash else ""
        svg.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.7"{stroke}/>')
        svg.extend(f'<circle cx="{xx:.2f}" cy="{yy:.2f}" r="3" fill="{color}" stroke="white" stroke-width="0.7"/>'
                   for xx, yy in coords)
    return svg


def main():
    values, counts = load_data()
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1240" height="880" viewBox="0 0 1240 880">',
           '<rect width="1240" height="880" fill="white"/>',
           '<g fill="#1e293b" font-family="DejaVu Sans, sans-serif">',
           label(620, 47, "Влияние нагрузки на переходный режим", size=34, anchor="middle", bold=True),
           label(158, 91, "Целевая нагрузка П1", size=19, bold=True)]
    for i, (load, color, dash) in enumerate(SERIES):
        x = 420 + i * 128
        stroke = f' stroke-dasharray="{dash}"' if dash else ""
        svg.extend([f'<path d="M {x} 84 h 37" stroke="{color}" stroke-width="3"{stroke}/>',
                    label(x + 45, 91, f"{load:.2f}".replace(".", ","), size=19)])
    for args in (
        (20, 112, "Среднее ожидание, с", 1, 0.1),
        (628, 112, "Среднее пребывание, с", 2, 0.5),
        (20, 471, "Доля потерянных заявок, %", 3, 5),
        (628, 471, "Фактическая загрузка П1", 4, 0.1),
    ):
        x, y, title, field, step = args
        svg.extend(panel(x, y, title, values, counts, field, step))
    svg.append(label(620, 840, "Число поступивших заявок N (логарифмическая шкала)", size=21, anchor="middle"))
    svg.append("</g></svg>")
    output = HERE / "transition_comparison.svg"
    output.write_text("\n".join(svg), encoding="utf-8")
    subprocess.run(["rsvg-convert", "--zoom=2", "--output",
                    str(HERE / "transition_comparison.png"), str(output)], check=True)


if __name__ == "__main__":
    main()
