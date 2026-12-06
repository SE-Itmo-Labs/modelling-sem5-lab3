#!/usr/bin/env python3
"""Compare equal waiting capacities in the three branches of UIR 3's queue."""

from collections import deque
import csv
from dataclasses import dataclass
from math import sqrt
from pathlib import Path
from random import Random

HERE = Path(__file__).resolve().parent
LOADS = (0.50, 0.90)
SEEDS = (29, 30, 31, 32, 33)
ARRIVALS = 50_000
MEAN_GAP = 1.0
ROUTING = (0.60, 0.25, 0.15)
BASELINE = (1, 1, 0)


@dataclass
class Run:
    losses: int = 0
    wait: float = 0.0
    wait_sq: float = 0.0
    sojourn: float = 0.0
    sojourn_sq: float = 0.0
    max_waiting: int = 0


def generate_arrivals(seed):
    gaps, routes, service = (Random(10 * seed + i) for i in range(3))
    time = 0.0
    jobs = []
    for _ in range(ARRIVALS):
        time += gaps.expovariate(1 / MEAN_GAP)
        choice = routes.random()
        branch = 0 if choice < ROUTING[0] else 1 if choice < sum(ROUTING[:2]) else 2
        jobs.append((time, branch, service.expovariate(1)))
    return jobs


def simulate(jobs, mean_service, capacity=None):
    """Reuse the same arrival, routing and service draws at each capacity."""
    departures = [deque() for _ in ROUTING]
    result = Run()
    for arrival, branch, service_draw in jobs:
        queue = departures[branch]
        while queue and queue[0] <= arrival:
            queue.popleft()
        if capacity is not None and len(queue) >= capacity[branch] + 1:
            result.losses += 1
            continue
        wait = queue[-1] - arrival if queue else 0.0
        sojourn = wait + mean_service * service_draw
        queue.append(arrival + sojourn)
        result.max_waiting = max(result.max_waiting, len(queue) - 1)
        result.wait += wait
        result.wait_sq += wait * wait
        result.sojourn += sojourn
        result.sojourn_sq += sojourn * sojourn
    return result


def summarize(load, capacity, runs):
    losses = sum(run.losses for run in runs)
    accepted = ARRIVALS * len(runs) - losses
    wait = sum(run.wait for run in runs) / accepted
    sojourn = sum(run.sojourn for run in runs) / accepted
    return {
        "target_load_p1": load,
        "waiting_slots_p1_p2_p3": "/".join(map(str, capacity)),
        "arrivals_per_run": ARRIVALS,
        "runs": len(runs),
        "total_losses": losses,
        "loss_percent": 100 * losses / (ARRIVALS * len(runs)),
        "mean_wait_s": wait,
        "wait_sd_s": sqrt(max(0.0, sum(run.wait_sq for run in runs) / accepted - wait**2)),
        "mean_sojourn_s": sojourn,
        "sojourn_sd_s": sqrt(max(0.0, sum(run.sojourn_sq for run in runs) / accepted - sojourn**2)),
    }


def write_csv(name, rows):
    with (HERE / name).open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def main():
    job_sets = [generate_arrivals(seed) for seed in SEEDS]
    summaries, thresholds, details = [], [], []
    for load in LOADS:
        mean_service = load * MEAN_GAP / ROUTING[0]
        unlimited = [simulate(jobs, mean_service) for jobs in job_sets]
        # Up to the first rejection, the finite and unlimited trajectories coincide.
        # Therefore their maximum number of waiting jobs is the exact threshold
        # for zero losses on these fixed arrival and service samples.
        minimum = max(run.max_waiting for run in unlimited)
        checkpoints = {0, minimum - 1, minimum}
        capacity = 1
        while capacity < minimum:
            checkpoints.add(capacity)
            capacity *= 2
        by_capacity = {}
        for slots in [BASELINE, *((e,) * 3 for e in sorted(checkpoints))]:
            runs = [simulate(jobs, mean_service, slots) for jobs in job_sets]
            by_capacity[slots] = runs
            summaries.append(summarize(load, slots, runs))
            for seed, run in zip(SEEDS, runs):
                details.append({"target_load_p1": load, "waiting_slots_p1_p2_p3":
                                "/".join(map(str, slots)), "seed": seed,
                                "arrivals": ARRIVALS, "losses": run.losses,
                                "max_waiting": run.max_waiting})
        full = by_capacity[(minimum,) * 3]
        previous = by_capacity[(minimum - 1,) * 3]
        assert full == unlimited
        assert sum(run.losses for run in previous) > 0
        thresholds.append({"target_load_p1": load, "minimum_equal_waiting_slots": minimum,
                           "losses_at_previous_capacity": sum(run.losses for run in previous),
                           "losses_at_minimum": sum(run.losses for run in full)})
    write_csv("capacity_results.csv", summaries)
    write_csv("capacity_runs.csv", details)
    write_csv("capacity_thresholds.csv", thresholds)


if __name__ == "__main__":
    main()
