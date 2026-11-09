#!/usr/bin/env python3
"""Laufzeit aller drei Systeme: ein Plot fuer 4-Byte- und einer fuer 64-Byte-Elemente.

Aufruf (neben plot_results.py, Ordner results/dlieber, results/niliev, results/luhaupt):
    python3 plot_systemvergleich.py
    python3 plot_systemvergleich.py --M 262144 --B 4096 --metric ns
"""

import argparse
import csv
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"

# Feste Reihenfolge, Farbe und Linienstil je System.
SYSTEMS = [
    ("messung_dlieber", "System 1: Apple M5 Pro (macOS)", "tab:blue", "o", "-"),
    ("messung_niliev", "System 2: Ryzen 3 3300X (Windows)", "tab:green", "s", "--"),
    ("luhaupt", "System 3: Ryzen 7 5800X (Linux)", "tab:red", "^", "-."),
]


def load(folder):
    with (RESULTS / folder / "summary.csv").open(newline="") as f:
        return [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]


def n_label(value, _=None):
    e = math.log2(value)
    return rf"$2^{{{int(round(e))}}}$"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--M", type=int, default=256 * 1024, help="M in Bytes (Standard 256 KiB)"
    )
    parser.add_argument(
        "--B", type=int, default=4096, help="B in Bytes (Standard 4096)"
    )
    parser.add_argument(
        "--metric",
        choices=["s", "ns"],
        default="s",
        help="s = Gesamtlaufzeit in Sekunden, ns = Zeit pro Schluessel",
    )
    args = parser.parse_args()

    if args.metric == "s":
        col, scale, ylabel, log_y = (
            "median_seconds",
            lambda r: 1.0,
            "Median der Laufzeit [s]",
            True,
        )
    else:
        col, scale, ylabel, log_y = (
            "median_ns_per_key",
            lambda r: 1e9 / r["n"],
            "Median der Zeit pro Schlüssel [ns]",
            False,
        )

    data = {}
    for folder, *_ in SYSTEMS:
        try:
            data[folder] = load(folder)
        except FileNotFoundError:
            print(
                f"Hinweis: results/{folder}/summary.csv fehlt, System wird ausgelassen."
            )

    # Gemeinsame y-Grenzen ueber beide Elementgroessen, damit 4 B und 64 B vergleichbar sind.
    selected = {}
    for folder, rows in data.items():
        for elem in (4, 64):
            sel = sorted(
                (
                    r
                    for r in rows
                    if r["element_bytes"] == elem
                    and r["M_bytes"] == args.M
                    and r["B_bytes"] == args.B
                ),
                key=lambda r: r["n"],
            )
            selected[(folder, elem)] = sel
    values = [r[col] for sel in selected.values() for r in sel]
    if not values:
        raise SystemExit("Keine passenden Messwerte (M/B pruefen).")
    ymin, ymax = (
        min(values),
        max(r["max_seconds"] * scale(r) for sel in selected.values() for r in sel),
    )

    for elem in (4, 64):
        fig, ax = plt.subplots(figsize=(8, 5.5))
        for folder, label, color, marker, style in SYSTEMS:
            sel = selected.get((folder, elem), [])
            if not sel:
                continue
            xs = [r["n"] for r in sel]
            ax.plot(
                xs,
                [r[col] for r in sel],
                label=label,
                color=color,
                marker=marker,
                linestyle=style,
                markersize=5,
                linewidth=1.8,
            )
            ax.fill_between(
                xs,
                [r["min_seconds"] * scale(r) for r in sel],
                [r["max_seconds"] * scale(r) for r in sel],
                color=color,
                alpha=0.12,
                linewidth=0,
            )
        ax.set_xscale("log", base=2)
        ax.set_xticks([2**e for e in range(12, 26, 2)])
        ax.xaxis.set_major_formatter(FuncFormatter(n_label))
        ax.minorticks_off()
        if log_y:
            ax.set_yscale("log")
            ax.set_ylim(ymin / 1.5, ymax * 1.5)
        else:
            ax.set_ylim(0, ymax * 1.05)
        ax.set_xlabel("Anzahl Elemente n (logarithmisch, Basis 2)")
        ax.set_ylabel(ylabel + (" (logarithmisch)" if log_y else ""))
        ax.set_title(f"{elem}-Byte-Elemente, M = {args.M // 1024} KiB, B = {args.B} B")
        ax.grid(True, alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(fontsize=9)
        fig.text(
            0.5,
            0.005,
            "Linie: Median aus 5 Läufen; Schattierung: Minimum bis Maximum",
            ha="center",
            fontsize=8,
        )
        fig.tight_layout(rect=(0, 0.02, 1, 1))
        target = RESULTS / "vergleich"
        target.mkdir(parents=True, exist_ok=True)
        name = f"laufzeit_{elem}byte_{args.metric}"
        fig.savefig(target / f"{name}.png", dpi=200)
        fig.savefig(target / f"{name}.pdf")
        plt.close(fig)
        print(f"Gespeichert: {target / name}.png")


if __name__ == "__main__":
    main()
