#!/usr/bin/env python3
"""Discrete-event experiments for UIR 3, part 1, section 2.2.2."""

from collections import deque
import csv
from dataclasses import asdict, dataclass
from math import sqrt
from pathlib import Path
from random import Random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "part2_graphics"))
from plot_transition import draw_plot, read_runs

COUNTS = (10, 50, 100, 200, 300, 500, 1000, 2000, 5000, 10000, 20000, 50000)
LOADS = (0.30, 0.50, 0.70)
ROUTING = (0.60, 0.25, 0.15)
CAPACITY = (2, 2, 1)  # Includes the job in service.
SEED = 29
TOLERANCE = 0.05


@dataclass(frozen=True)
class Result:
    target_load: float
    mean_service_s: float
    arrivals: int
    losses: int
    loss_percent: float
    mean_queue: float
    utilization_p1: float
    mean_wait: float
    std_wait_s: float
    mean_sojourn_s: float
    std_sojourn_s: float
    end_time_s: float
    seed: int


def simulate(load: float, count: int, seed: int = SEED, *, mean_gap: float = 1.0) -> Result:
    mean_service = load * mean_gap / ROUTING[0]
    gaps = Random(seed)
    routing = Random(seed + 1)
    service = [Random(seed + 2 + i) for i in range(len(ROUTING))]
    completions = [deque() for _ in ROUTING]
    busy = [0.0] * len(ROUTING)
    now = last_completion = 0.0
    wait_sum = wait_sq = sojourn_sum = sojourn_sq = 0.0
    losses = 0

    for _ in range(count):
        now += gaps.expovariate(1.0 / mean_gap)
        choice = routing.random()
        branch = 0 if choice < ROUTING[0] else 1 if choice < sum(ROUTING[:2]) else 2
        queue = completions[branch]
        while queue and queue[0] <= now:
            queue.popleft()
        if len(queue) == CAPACITY[branch]:
            losses += 1
            continue

        wait = queue[-1] - now if queue else 0.0
        duration = service[branch].expovariate(1.0 / mean_service)
        sojourn = wait + duration
        finish = now + sojourn
        queue.append(finish)
        last_completion = max(last_completion, finish)
        busy[branch] += duration
        wait_sum += wait
        wait_sq += wait * wait
        sojourn_sum += sojourn
        sojourn_sq += sojourn * sojourn

    accepted = count - losses
    horizon = max(now, last_completion)
    mean_wait = wait_sum / accepted
    mean_sojourn = sojourn_sum / accepted
    return Result(
        load, mean_service, count, losses, 100 * losses / count, wait_sum / horizon,
        busy[0] / horizon, mean_wait, sqrt(max(0.0, wait_sq / accepted - mean_wait**2)),
        mean_sojourn, sqrt(max(0.0, sojourn_sq / accepted - mean_sojourn**2)), horizon, seed,
    )


def stationary_metrics(load: float) -> tuple[float, float, float]:
    """Independently check the simulation against M/M/1/K branch formulas."""
    loss = accepted = waiting = 0.0
    busy = []
    service = load / ROUTING[0]
    for route, capacity in zip(ROUTING, CAPACITY):
        offered = route * service
        weights = [offered**n for n in range(capacity + 1)]
        total = sum(weights)
        lost = route * weights[-1] / total
        loss += lost
        accepted += route - lost
        busy.append(1 - weights[0] / total)
        waiting += route * service * sum(n * weights[n] for n in range(1, capacity)) / total
    return 100 * loss, waiting / accepted, busy[0]


def stabilization(runs) -> int:
    reference = runs[-1]
    last_outside = -1
    for i, run in enumerate(runs):
        if any(abs(value / target - 1) > TOLERANCE for value, target in (
            (run.loss_percent, reference.loss_percent),
            (run.mean_wait, reference.mean_wait),
        )):
            last_outside = i
    return runs[last_outside + 1].arrivals


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    runs_by_load = {load: [simulate(load, count) for count in COUNTS] for load in LOADS}
    write_csv(HERE / "results.csv", [asdict(run) for runs in runs_by_load.values() for run in runs])

    comparison = {
        0.10: read_runs(HERE.parent / "p_2_2_2_results.txt"),
        **runs_by_load,
        0.90: read_runs(HERE.parent / "p0_9" / "results.txt"),
    }
    write_csv(HERE / "stabilization.csv", [
        {"target_load": load, "source": "Python" if load in LOADS else "GPSS World",
         "arrivals_5pct": stabilization(runs), "reference_arrivals": runs[-1].arrivals}
        for load, runs in comparison.items()
    ])
    baseline = comparison[0.10]
    for field, title, filename, step, digits in (
        ("mean_wait", "Среднее время ожидания, с", "mean_wait_comparison.png", 0.1, 1),
        ("loss_percent", "Доля потерянных заявок, %", "loss_rate_comparison.png", 5, 0),
    ):
        for runs in comparison.values():
            if [run.arrivals for run in runs] != list(COUNTS):
                raise ValueError("Runs must use the same arrival counts for the comparison")
        colors = ("#2357a6", "#00786c", "#ad4f16", "#7143a2", "#a52b49")
        curves = [(f"{load:.2f}".replace(".", ","), color, [getattr(run, field) for run in runs])
                  for (load, runs), color in zip(comparison.items(), colors)]
        draw_plot(baseline, curves, title=title, series="Целевая нагрузка П1",
                  tick_step=step, tick_digits=digits, output=HERE / filename, renderer="rsvg-convert")


if __name__ == "__main__":
    main()
