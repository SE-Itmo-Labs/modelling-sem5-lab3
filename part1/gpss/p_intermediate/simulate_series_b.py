#!/usr/bin/env python3
"""Study the transition regime by varying the mean interarrival interval."""

from dataclasses import asdict
from math import isclose

from simulate import COUNTS, HERE, ROUTING, simulate, stabilization, write_csv

SERVICE_MEAN = 2.0
CONFIGURATIONS = ((6, 0.10), (7, 0.30), (8, 0.50), (9, 0.70))


def verify_scaling(original, scaled, factor):
    if original.losses != scaled.losses:
        raise ValueError(f"Different loss counts at load {original.target_load}, N={original.arrivals}")
    for name in ("utilization_p1", "mean_queue"):
        if not isclose(getattr(original, name), getattr(scaled, name), rel_tol=1e-8, abs_tol=1e-10):
            raise ValueError(f"{name} changed after time scaling")
    for name in ("mean_wait", "std_wait_s", "mean_sojourn_s", "std_sojourn_s", "end_time_s"):
        if not isclose(getattr(original, name) * factor, getattr(scaled, name),
                       rel_tol=1e-8, abs_tol=1e-10):
            raise ValueError(f"{name} did not scale by {factor}")


def main():
    all_runs = []
    summary = []
    for variant, load in CONFIGURATIONS:
        mean_gap = ROUTING[0] * SERVICE_MEAN / load
        baseline = [simulate(load, count) for count in COUNTS]
        series_b = [simulate(load, count, mean_gap=mean_gap) for count in COUNTS]
        for original, scaled in zip(baseline, series_b):
            verify_scaling(original, scaled, mean_gap)
        n_stable = stabilization(series_b)
        assert n_stable == stabilization(baseline)

        def row(result):
            return {"variant": variant, "mean_interarrival_s": mean_gap, **asdict(result)}

        all_runs.extend(row(run) for run in series_b)
        summary.append({
            **row(series_b[-1]), "arrivals_5pct": n_stable,
            "paired_series_a_mean_wait_s": baseline[-1].mean_wait,
            "paired_series_a_mean_sojourn_s": baseline[-1].mean_sojourn_s,
        })
    write_csv(HERE / "series_b_runs.csv", all_runs)
    write_csv(HERE / "series_b_summary.csv", summary)


if __name__ == "__main__":
    main()
