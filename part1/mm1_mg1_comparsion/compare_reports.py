#!/usr/bin/env python3
"""Compare GPSS World reports with single-server queue formulas."""

import argparse
import csv
from math import ceil
from pathlib import Path
import re
import shutil
import subprocess
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
EXPECTED_COUNT = 50_000


def load_report(path: Path) -> dict[str, float]:
    report = path.read_text(encoding="utf-8-sig", errors="replace")
    if report.count("GPSS World Simulation Report") != 1:
        raise ValueError(f"{path}: expected one GPSS World text report")
    for block in ("GENERATE", "TERMINATE"):
        row = re.search(rf"^\s*\d+[ \t]+{block}[ \t]+(\d+)", report, re.MULTILINE)
        if not row or int(row[1]) != EXPECTED_COUNT:
            raise ValueError(f"{path}: {block} must show {EXPECTED_COUNT} transactions")
    values = {}
    for symbol in ("WAITTIME", "SOJOURN"):
        row = re.search(rf"^\s*{symbol}[ \t]+(\d+\.\d+)[ \t]+\d+\.\d+", report, re.MULTILINE)
        if not row:
            raise ValueError(f"{path}: missing {symbol} mean in TABLE")
        values[symbol] = float(row[1])
    return values


def comparison_rows(mm1: Path, mg1: Path) -> list[dict]:
    arrival_rate, service_mean = 0.5, 1.0
    rho = arrival_rate * service_mean
    rows = []
    for model, report, service_variance in (
        ("M/M/1", mm1, 1.0),
        ("M/G/1 (Эрланг-2)", mg1, 0.5),
    ):
        measured = load_report(report)
        second_moment = service_variance + service_mean**2
        expected_wait = arrival_rate * second_moment / (2 * (1 - rho))
        for code, metric, expected in (
            ("WAITTIME", "Ожидание", expected_wait),
            ("SOJOURN", "Пребывание", expected_wait + service_mean),
        ):
            actual = measured[code]
            rows.append({"model": model, "metric": metric, "theory_s": expected,
                         "gpss_s": actual, "relative_deviation_percent": 100 * (actual / expected - 1)})
    return rows


def label(x, y, value, *, size=18, anchor="start"):
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}">{escape(value)}</text>'


def write_chart(path: Path, rows: list[dict]) -> None:
    colors = ("#2458a6", "#008474")
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="510" viewBox="0 0 1000 510">',
        '<rect width="1000" height="510" fill="white"/>',
        '<g font-family="DejaVu Sans, sans-serif" fill="#17283c">',
        label(500, 48, "Сравнение расчёта и имитации", size=32, anchor="middle"),
    ]
    for x, color, name in zip((339, 552), colors, ("Расчёт", "GPSS World")):
        svg.append(f'<rect x="{x}" y="73" width="23" height="15" rx="2" fill="{color}"/>')
        svg.append(label(x + 33, 87, name))
    for panel_index, metric in enumerate(("Ожидание", "Пребывание")):
        data = [row for row in rows if row["metric"] == metric]
        left, top, bottom = 65 + 488 * panel_index, 150, 425
        right = left + 393
        scale_max = ceil(2 * max(row[key] for row in data for key in ("theory_s", "gpss_s"))) / 2

        def y(value):
            return bottom - (bottom - top - 12) * value / scale_max

        svg.append(label((left + right) / 2, 128, f"Среднее {metric.lower()}, с", size=23, anchor="middle"))
        for tick in range(round(2 * scale_max) + 1):
            value = tick / 2
            yy = y(value)
            svg.append(f'<path d="M {left} {yy} H {right}" stroke="#dce4ec"/>')
            svg.append(label(left - 10, yy + 5, f"{value:g}".replace(".", ","), size=15, anchor="end"))
        for i, row in enumerate(data):
            center = left + 104 + i * 184
            svg.append(label(center, 461, row["model"], size=17, anchor="middle"))
            for key, x, color in zip(("theory_s", "gpss_s"), (center - 64, center + 5), colors):
                value = row[key]
                yy = y(value)
                svg.append(f'<rect x="{x}" y="{yy}" width="59" height="{bottom - yy}" fill="{color}"/>')
                svg.append(label(x + 29.5, yy - 8, f"{value:.3f}".replace(".", ","), size=15, anchor="middle"))
    svg.append("</g></svg>")
    path.write_text("\n".join(svg), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mm1", type=Path, default=HERE / "mm1_report.txt")
    parser.add_argument("--mg1", type=Path, default=HERE / "mg1_report.txt")
    parser.add_argument("--output-dir", type=Path, default=HERE)
    args = parser.parse_args()
    try:
        rows = comparison_rows(args.mm1, args.mg1)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with (args.output_dir / "comparison.csv").open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        for row in rows:
            writer.writerow({key: f"{value:.3f}" if isinstance(value, float) else value
                             for key, value in row.items()})
    chart = args.output_dir / "comparison.svg"
    write_chart(chart, rows)
    renderer = shutil.which("rsvg-convert")
    if renderer:
        subprocess.run(
            [renderer, "--zoom=2", "--output", str(args.output_dir / "comparison.png"), str(chart)],
            check=True,
        )


if __name__ == "__main__":
    main()
