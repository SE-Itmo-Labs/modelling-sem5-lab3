#!/usr/bin/env python3
"""Build system-level and per-server transition-regime plots from GPSS World reports."""

import argparse
import math
from pathlib import Path
import re
import subprocess
from dataclasses import dataclass
from xml.sax.saxutils import escape


@dataclass(frozen=True)
class Server:
    routed: int
    admitted: int
    utilization: float
    mean_wait: float

    @property
    def loss_percent(self) -> float | None:
        if self.routed:
            return 100 * (self.routed - self.admitted) / self.routed
        return None

    @property
    def observed_wait(self) -> float | None:
        return self.mean_wait if self.admitted else None


@dataclass(frozen=True)
class Run:
    arrivals: int
    losses: int
    mean_wait: float
    servers: tuple[Server, ...]

    @property
    def loss_percent(self) -> float:
        return 100 * self.losses / self.arrivals


def read_servers(report: str) -> tuple[Server, ...]:
    lines = {fields[0]: fields[1:] for line in report.splitlines() if (fields := line.split())}
    servers = []
    for suffix in ("ONE", "TWO", "THREE"):
        routed = int(lines[f"ROUTE{suffix}"][2])
        entries, utilization, *_ = lines[f"SERVER{suffix}"]
        queue = lines.get(f"LINE{suffix}")
        mean_wait = float(queue[5]) if queue else 0.0
        servers.append(Server(routed, int(entries), float(utilization), mean_wait))
    return tuple(servers)


def read_runs(log: Path) -> list[Run]:
    reports = re.split(r"GPSS World Simulation Report\s+-[^\n]*", log.read_text(encoding="utf-8-sig"))
    runs = []
    for report in reports[1:]:
        arrivals = re.search(r"^\s*\d+[ \t]+GENERATE[ \t]+(\d+)", report, re.MULTILINE)
        losses = re.search(r"^\s*LOST[ \t]+\d+[ \t]+TERMINATE[ \t]+(\d+)", report, re.MULTILINE)
        wait = re.search(
            r"^\s*ALLWAIT[ \t]+(?:\d+[ \t]+){4}\d+\.\d+[ \t]+(\d+\.\d+)",
            report,
            re.MULTILINE,
        )
        if not (arrivals and losses and wait):
            raise ValueError(f"{log}: missing GENERATE, LOST or ALLWAIT statistics in report {len(runs) + 1}")
        servers = read_servers(report)
        count, lost = int(arrivals[1]), int(losses[1])
        if sum(server.routed for server in servers) != count or sum(
            server.routed - server.admitted for server in servers
        ) != lost:
            raise ValueError(f"{log}: inconsistent route counts in report {len(runs) + 1}")
        runs.append(Run(count, lost, float(wait[1]), servers))

    counts = {run.arrivals for run in runs}
    if len(runs) < 2 or len(counts) != len(runs) or min(counts) <= 0:
        raise ValueError(f"{log}: expected at least two reports with distinct positive arrival counts")
    return sorted(runs, key=lambda run: run.arrivals)


def label(x: float, y: float, text: str, *, size: int = 17, anchor: str = "start",
          weight: int = 400) -> str:
    return (
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
        f'font-weight="{weight}">{escape(text)}</text>'
    )


def draw_plot(runs: list[Run], curves: list[tuple[str, str, list[float | None]]],
              *, title: str, series: str,
              tick_step: float, tick_digits: int, output: Path, renderer: str) -> None:
    left, top, right, bottom = 105, 115, 984, 465
    low, high = math.log10(runs[0].arrivals), math.log10(runs[-1].arrivals)
    peak = max((value for _, _, values in curves for value in values if value is not None), default=0)
    intervals = max(1, math.ceil(peak / tick_step))
    ceiling = intervals * tick_step

    def x(count: int) -> float:
        return left + 14 + (math.log10(count) - low) / (high - low) * (right - left - 28)

    def y(value: float) -> float:
        return bottom - value / ceiling * (bottom - top - 8)

    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="555" viewBox="0 0 1040 555">',
        '<rect width="1040" height="555" fill="#ffffff"/>',
        '<g font-family="DejaVu Sans, sans-serif" fill="#1e293b">',
        label(left, 49, title, size=34, weight=700),
        label(left, 82, series, size=18),
    ]

    for index in range(intervals + 1):
        value = index * tick_step
        tick_y = y(value)
        tick_label = "0" if index == 0 else f"{value:.{tick_digits}f}".replace(".", ",")
        svg.append(f'<path d="M {left} {tick_y} H {right}" stroke="#dbe3eb"/>')
        svg.append(label(left - 13, tick_y + 6, tick_label, anchor="end"))

    for run in runs:
        tick_x = x(run.arrivals)
        svg.append(f'<path d="M {tick_x} {top} V {bottom}" stroke="#edf1f5"/>')
        svg.append(f'<path d="M {tick_x} {bottom} v 6" stroke="#66758a"/>')
        svg.append(label(tick_x, bottom + 27, str(run.arrivals), anchor="middle"))

    svg.append(f'<path d="M {left} {top} V {bottom} H {right}" fill="none" stroke="#66758a"/>')
    for index, (name, color, values) in enumerate(curves):
        points = [(x(run.arrivals), y(value)) for run, value in zip(runs, values) if value is not None]
        coords = " ".join(f"{px:.2f},{py:.2f}" for px, py in points)
        stroke = ('', ' stroke-dasharray="9 5"', ' stroke-dasharray="3 5"')[index % 3]
        svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="3"{stroke}/>')
        for px, py in points:
            svg.append(
                f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{max(3, 5 - index)}" '
                f'fill="{color}" stroke="#fff" stroke-width="1"/>'
            )
        if name:
            key_x = right - 74 * len(curves) + 74 * index + 7
            svg.append(f'<path d="M {key_x} 78 h 21" stroke="{color}" stroke-width="3"{stroke}/>')
            svg.append(label(key_x + 26, 84, name))
    svg.append(label((left + right) / 2, 530, "Число поступивших заявок N (логарифмическая шкала)",
                     anchor="middle", size=18))
    svg.append("</g></svg>")
    subprocess.run(
        [renderer, "--format=png", "--zoom=2", "--output", str(output)],
        input="\n".join(svg).encode("utf-8"),
        check=True,
    )


def main() -> None:
    directory = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, default=directory.parent / "p_2_2_2_results.txt")
    parser.add_argument("--output-dir", type=Path, default=directory)
    parser.add_argument("--series-label", default="Вариант 1 · Целевая нагрузка П1 0,10")
    args = parser.parse_args()
    runs = read_runs(args.log)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    draw_plot(runs, [("", "#2357a6", [run.mean_wait for run in runs])],
              title="Среднее время ожидания, с", series=args.series_label,
              tick_step=0.005, tick_digits=3, output=args.output_dir / "mean_wait.png",
              renderer="rsvg-convert")
    draw_plot(runs, [("", "#00786c", [run.loss_percent for run in runs])],
              title="Доля потерянных заявок, %", series=args.series_label,
              tick_step=1, tick_digits=0, output=args.output_dir / "loss_rate.png",
              renderer="rsvg-convert")

    metrics = [
        ("observed_wait", "Среднее ожидание по приборам, с", "mean_wait_by_server.png", 0.005, 3),
        ("loss_percent", "Доля потерь по приборам, %", "loss_rate_by_server.png", 1, 0),
        ("utilization", "Загрузка отдельных приборов", "utilization_by_server.png", 0.02, 2),
    ]
    colors = ("#2357a6", "#00786c", "#ad4f16")
    for field, title, filename, step, digits in metrics:
        curves = [
            (f"П{index + 1}", color, [getattr(run.servers[index], field) for run in runs])
            for index, color in enumerate(colors)
        ]
        draw_plot(runs, curves, title=title, series="Вариант 1 · Разбивка по приборам"
                  if args.series_label == parser.get_default("series_label") else args.series_label,
                  tick_step=step, tick_digits=digits, output=args.output_dir / filename,
                  renderer="rsvg-convert")


if __name__ == "__main__":
    main()
