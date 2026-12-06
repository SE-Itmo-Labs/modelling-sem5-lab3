#!/usr/bin/env python3
"""Compare grouped GPSS observations with waiting and sojourn laws (UIR 3 §3.5)."""

import csv
from math import ceil, exp
from pathlib import Path
import re
import subprocess
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
REPORT_ID = "Untitled Model 6.3.1"
REPORT_HEADER = r"GPSS World Simulation Report\s+-\s*([^\n]+)"
BIN = re.compile(r"^\s*([\d.]+|_)\s+-\s+([\d.]+|_)\s+(\d+)\s+[\d.]+\s*$")


def read_table(report, name):
    lines = report.splitlines()
    a = next(i for i, line in enumerate(lines) if re.match(rf"^\s*{name}\s+\d+\.\d+\s+\d+\.\d+", line))
    _, mean, sd, *_ = lines[a].split()
    bins = []
    for line in lines[a + 1:]:
        match = BIN.fullmatch(line)
        if not match:
            break
        low, high, count = match.groups()
        bins.append((float(low) if low != "_" else 0.0,
                     float(high) if high != "_" else float("inf"), int(count)))
    return float(mean), float(sd), bins


def load_report():
    log = (HERE.parent / "results.txt").read_text(encoding="utf-8-sig")
    parts = re.split(REPORT_HEADER, log)
    report = next(text for name, text in zip(parts[1::2], parts[2::2]) if name.strip() == REPORT_ID)
    queue = re.search(r"^\s*ALLWAIT\s+\d+\s+\d+\s+(\d+)\s+(\d+)\s+\d+\.\d+", report, re.M)
    return report, *map(int, queue.groups())


def grouped_cdf_distance(bins, cdf):
    total = sum(count for _, _, count in bins)
    cumulative = 0
    distances = []
    for _, upper, count in bins:
        cumulative += count
        distances.append(abs(cumulative / total - cdf(upper)))
    return max(distances)


def label(x, y, value, *, size=17, anchor="start", bold=False):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{700 if bold else 400}">{escape(value)}</text>')


def panel(x, title, note, bins, maximum, curves):
    left, top, width, bottom = x + 65, 150, 490, 419
    total = sum(n for _, _, n in bins)
    visible = [(low, high, n) for low, high, n in bins if high <= maximum]
    vals = [100 * n / total for _, _, n in visible]
    model_peaks = [100 * (cdf(hi) - cdf(lo)) for _, cdf, _, _ in curves for lo, hi, _ in visible]
    ceiling = ceil(max(vals + model_peaks) / 2) * 2

    def xx(t):
        return left + width * t / maximum

    def yy(p):
        return bottom - (bottom - top - 8) * p / ceiling

    svg = [
        label(left, 89, title, size=23, bold=True),
        label(left, 117, note, size=15),
        label(left, 142, "Доля в интервале, %", size=15),
    ]
    for p in range(0, ceiling + 1, 2):
        y = yy(p)
        svg.append(f'<path d="M {left} {y} h {width}" stroke="#dce4ec"/>')
        svg.append(label(left - 9, y + 5, str(p), size=15, anchor="end"))
    for t in range(0, maximum + 1, 25 if maximum <= 150 else 50):
        svg.append(label(xx(t), bottom + 21, str(t), size=15, anchor="middle"))
    svg.append(f'<path d="M {left} {top} V {bottom} h {width}" fill="none" stroke="#66758a"/>')
    for (lo, hi, _), p in zip(visible, vals):
        x0, x1, y = xx(lo), xx(hi), yy(p)
        svg.append(f'<rect x="{x0+0.6}" y="{y}" width="{x1-x0-1.2}" height="{bottom-y}" fill="#9ab8e1"/>')
    for i, (name, cdf, color, dash) in enumerate(curves):
        coords = " ".join(
            f"{xx((lo+hi)/2):.2f},{yy(100*(cdf(hi)-cdf(lo))):.2f}"
            for lo, hi, _ in visible
        )
        stroke = f' stroke-dasharray="{dash}"' if dash else ""
        svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2.7"{stroke}/>')
        key_y = 500 + i * 27
        svg.append(f'<path d="M {left} {key_y-5} h 28" stroke="{color}" stroke-width="3"{stroke}/>')
        svg.append(label(left + 36, key_y, name, size=16))
    svg.append(label(left + width / 2, 467, "Время, с", size=17, anchor="middle"))
    return svg


def main():
    report, served, zeros = load_report()
    mean_w, sd_w, waiting = read_table(report, "WAITTIME")
    mean_s, sd_s, sojourn = read_table(report, "SOJOURN")
    assert sum(count for _, _, count in waiting) == served
    # The copied SOJOURN table stops at 340 s with 99.99% reported.
    # Preserve the remaining count as one tail bin without guessing its detail.
    missing_sojourn = served - sum(count for _, _, count in sojourn)
    if missing_sojourn:
        assert missing_sojourn > 0 and sojourn[-1][1] == 340
        sojourn.append((sojourn[-1][1], float("inf"), missing_sojourn))
    a, b, first_count = waiting[0]
    assert a == 0 and first_count >= zeros
    waiting[0] = (a, b, first_count - zeros)
    p0 = zeros / served
    positive_mean = mean_w / (1 - p0)
    service_mean = 0.95 * 19.62616 / 0.60

    def wait_cdf(t):
        return 1 - exp(-t / positive_mean)

    def simple_sojourn_cdf(t):
        return 1 - exp(-t / mean_s)

    def mixture_cdf(t):
        p = t / service_mean
        return 1 if p == float("inf") else 1 - exp(-p) * (1 + (1 - p0) * p)

    with (HERE / "frequencies.csv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["characteristic", "lower_s", "upper_s", "count", "fraction"])
        writer.writerow(["wait_zero", 0, 0, zeros, p0])
        for name, bins, n in (("positive_wait", waiting, served - zeros), ("sojourn", sojourn, served)):
            writer.writerows((name, lo, hi, count, count / n) for lo, hi, count in bins)
    summary = [
        ("wait", mean_w, sd_w, sd_w / mean_w),
        ("sojourn", mean_s, sd_s, sd_s / mean_s),
    ]
    with (HERE / "statistics.csv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["characteristic", "mean_s", "sd_s", "cv"])
        writer.writerows(summary)
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1240" height="573" viewBox="0 0 1240 573">',
        '<rect width="1240" height="573" fill="white"/>',
        '<g fill="#1e293b" font-family="DejaVu Sans, sans-serif">',
        label(620, 39, "Распределения времени при целевой нагрузке П1 = 0,95", size=29, anchor="middle", bold=True),
        '<rect x="653" y="52" width="18" height="12" fill="#9ab8e1"/>',
        label(679, 63, "Частоты GPSS", size=15),
    ]
    svg += panel(13, "Положительное время ожидания", "24 557 заявок (64,95%) начали обслуживание сразу.",
                 waiting, 150, [("Экспоненциальное распределение", wait_cdf, "#174b91", "")])
    svg += panel(619, "Время пребывания в СМО", "Учтены все 37 810 обслуженных заявок.",
                 sojourn, 250, [("Смесь экспоненциального закона и Эрланга-2", mixture_cdf, "#174b91", ""),
                                ("Один экспоненциальный закон", simple_sojourn_cdf, "#a4480e", "7 5")])
    svg.append("</g></svg>")
    output = HERE / "time_distributions.svg"
    output.write_text("\n".join(svg), encoding="utf-8")
    subprocess.run(["rsvg-convert", "--zoom=2", "--output",
                    str(HERE / "time_distributions.png"), str(output)], check=True)
    print("Served:", served, "Zero waits:", zeros, "Positive mean:", positive_mean)
    print("Statistics:", summary, "Sojourn observations in uncopied tail:", missing_sojourn)
    for name, bins, cdf in (("wait_exp", waiting, wait_cdf),
                            ("sojourn_mixture", sojourn, mixture_cdf),
                            ("sojourn_exp", sojourn, simple_sojourn_cdf)):
        print(name, "max CDF bin-edge difference, pp:", 100 * grouped_cdf_distance(bins, cdf))


if __name__ == "__main__":
    main()
