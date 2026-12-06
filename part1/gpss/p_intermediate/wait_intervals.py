#!/usr/bin/env python3
"""Compute wait-time dispersion and 95% CIs from independent replications."""

import csv
from math import sqrt
from random import Random
from statistics import mean, stdev

from simulate import COUNTS, HERE, simulate

LOADS = (0.10, 0.30, 0.50, 0.70, 0.90)
REPLICATIONS = 10
T_95_DF9 = 2.26215716274


def summarize(load: float, count: int, seeds: list[int]) -> list[float | None]:
    runs = [simulate(load, count, seed) for seed in seeds]
    means = [run.mean_wait for run in runs]
    average = mean(means)
    half_width = T_95_DF9 * stdev(means) / sqrt(REPLICATIONS)

    # Pool waiting observations using each run's population moments.
    accepted = [run.arrivals - run.losses for run in runs]
    total = sum(accepted)
    pooled_mean = sum(n * run.mean_wait for n, run in zip(accepted, runs)) / total
    centered_squares = sum(
        n * (run.std_wait_s**2 + (run.mean_wait - pooled_mean)**2)
        for n, run in zip(accepted, runs)
    )
    pooled_sd = sqrt(centered_squares / (total - 1))
    relative = 100 * half_width / average if average else None
    return [average, pooled_sd, half_width, relative]


def decimal(value: float | None) -> str:
    return "" if value is None else f"{value:.8f}".replace(".", ",")


def main() -> None:
    seed_generator = Random(20261207)
    combinations = [(load, count) for load in LOADS for count in COUNTS]
    # Multiples of five reserve distinct seeds for all five random streams.
    seeds = iter(seed_generator.sample(range(1, 2**59), len(combinations) * REPLICATIONS))
    with (HERE / "wait_intervals.csv").open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output, delimiter=";")
        writer.writerow([
            "Целевая нагрузка П1", "Заявок на прогон", "Повторов", "Среднее ожидание, с",
            "СКО ожидания, с", "Полуширина 95% ДИ, с", "Д, %",
        ])
        for load, count in combinations:
            group = [5 * next(seeds) for _ in range(REPLICATIONS)]
            writer.writerow([
                f"{load:.2f}".replace(".", ","), count, REPLICATIONS,
                *(decimal(value) for value in summarize(load, count, group)),
            ])


if __name__ == "__main__":
    main()
