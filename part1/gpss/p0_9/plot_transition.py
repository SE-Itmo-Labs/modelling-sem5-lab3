#!/usr/bin/env python3
"""Build the three per-server plots for the P1 load of 0.90."""

from pathlib import Path
import sys

# Reuse the GPSS report reader and drawing code from the 0.10 experiments.
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "part2_graphics"))
from plot_transition import draw_plot, read_runs


def main() -> None:
    runs = read_runs(HERE / "results.txt")
    metrics = (
        ("observed_wait", "Среднее ожидание по приборам, с", "mean_wait_by_server.png", 0.1, 1),
        ("loss_percent", "Доля потерь по приборам, %", "loss_rate_by_server.png", 5, 0),
        ("utilization", "Загрузка отдельных приборов", "utilization_by_server.png", 0.1, 1),
    )
    colors = ("#2357a6", "#00786c", "#ad4f16")
    for field, title, filename, step, digits in metrics:
        curves = [
            (f"П{index + 1}", color, [getattr(run.servers[index], field) for run in runs])
            for index, color in enumerate(colors)
        ]
        draw_plot(
            runs, curves, title=title, series="Вариант 5 · Целевая нагрузка П1 0,90",
            tick_step=step, tick_digits=digits, output=HERE / filename, renderer="rsvg-convert",
        )


if __name__ == "__main__":
    main()
