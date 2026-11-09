#!/usr/bin/env python3
"""Gesamtlaufzeit aller Systeme: je ein Plot fuer 4-Byte- und 64-Byte-Elemente.

Pro System werden zwei Graphen gezeichnet:
  * minimaler Graph (durchgezogen)  = schnellste Konfiguration je n
  * maximaler Graph (gestrichelt)   = langsamste Konfiguration je n
Dazwischen liegt die Spannweite aller (M, B)-Konfigurationen als Band.

Aufruf (neben plot_results.py, mit results/<system>/summary.csv):
    python3 plot_gesamtlaufzeit.py
    python3 plot_gesamtlaufzeit.py --mode wiederholungen --M 262144 --B 4096

--mode konfiguration   (Standard) min/max ueber alle (M, B)-Paare, jeweils Median der 5 Laeufe
--mode wiederholungen  min/max der 5 Laeufe (Spalten min_seconds/max_seconds) bei festem M und B
"""

import argparse
import csv
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"

# Ordnername, Beschriftung, Farbe, Marker. Zuordnung bei Bedarf hier anpassen.
SYSTEMS = [
    ("messung_dlieber", "Apple M5 Pro (macOS)", "tab:green", "s"),
    ("luhaupt", "Ryzen 7 5800X (Linux)", "tab:red", "o"),
    ("messung_niliev", "Ryzen 3 3300X (Windows)", "tab:blue", "^"),
]


def load(folder):
    with (RESULTS / folder / "summary.csv").open(newline="") as f:
        return [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]


def n_label(value, _=None):
    return rf"$2^{{{int(round(math.log2(value)))}}}$"


def envelope(rows, elem, mode, M, B):
    """Liefert (ns, minimum, maximum) je n fuer ein System und eine Elementgroesse."""
    rows = [r for r in rows if r["element_bytes"] == elem]
    if mode == "wiederholungen":
        rows = [r for r in rows if r["M_bytes"] == M and r["B_bytes"] == B]
        low, high = "min_seconds", "max_seconds"
    else:
        low = high = "median_seconds"
    ns = sorted({r["n"] for r in rows})
    lows, highs = [], []
    for n in ns:
        group = [r for r in rows if r["n"] == n]
        lows.append(min(r[low] for r in group))
        highs.append(max(r[high] for r in group))
    return ns, lows, highs


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--mode", choices=["konfiguration", "wiederholungen"], default="konfiguration"
    )
    parser.add_argument(
        "--M", type=int, default=256 * 1024, help="nur fuer --mode wiederholungen"
    )
    parser.add_argument(
        "--B", type=int, default=4096, help="nur fuer --mode wiederholungen"
    )
    args = parser.parse_args()

    data = {}
    for folder, *_ in SYSTEMS:
        try:
            data[folder] = load(folder)
        except FileNotFoundError:
            print(
                f"Hinweis: results/{folder}/summary.csv fehlt, System wird ausgelassen."
            )
    if not data:
        raise SystemExit("Keine Messdaten gefunden.")

    curves = {
        (folder, elem): envelope(rows, elem, args.mode, args.M, args.B)
        for folder, rows in data.items()
        for elem in (4, 64)
    }
    values = [v for (_, lows, highs) in curves.values() for v in lows + highs]
    ymin, ymax = min(values), max(values)

    if args.mode == "konfiguration":
        low_name, high_name = "64 MiB", "16 KiB"
        subtitle = "Min/Max über alle (M, B)-Paare; Wert je Konfiguration = Median aus 5 Läufen"
        tag = ""
    else:
        low_name, high_name = "Minimum der 5 Läufe", "Maximum der 5 Läufe"
        subtitle = f"M = {args.M // 1024} KiB, B = {args.B} B"
        tag = "_wiederholungen"

    target = RESULTS / "vergleich"
    target.mkdir(parents=True, exist_ok=True)

    for elem in (4, 64):
        fig, ax = plt.subplots(figsize=(9, 6))
        for folder, label, color, marker in SYSTEMS:
            if (folder, elem) not in curves:
                continue
            ns, lows, highs = curves[(folder, elem)]
            ax.plot(
                ns,
                lows,
                color=color,
                marker=marker,
                markersize=4,
                linewidth=1.8,
                linestyle="-",
            )
            ax.plot(
                ns,
                highs,
                color=color,
                marker=marker,
                markersize=4,
                linewidth=1.4,
                linestyle="--",
                markerfacecolor="none",
            )
            ax.fill_between(ns, lows, highs, color=color, alpha=0.08, linewidth=0)

        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_ylim(ymin / 1.5, ymax * 1.5)
        ax.set_xticks([2**e for e in range(12, 26, 1)][::2])
        ax.xaxis.set_major_formatter(FuncFormatter(n_label))
        ax.minorticks_off()
        ax.set_xlabel("Anzahl Elemente n (logarithmisch, Basis 2)")
        ax.set_ylabel("Gesamtlaufzeit [s] (logarithmisch)")
        ax.set_title(f"Gesamtlaufzeit, {elem}-Byte-Elemente\n{subtitle}", fontsize=11)
        ax.grid(True, which="major", alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)

        system_handles = [
            Line2D([0], [0], color=c, marker=m, linewidth=1.8, label=l)
            for f, l, c, m in SYSTEMS
            if f in data
        ]
        style_handles = [
            Line2D([0], [0], color="0.3", linestyle="-", label=low_name),
            Line2D([0], [0], color="0.3", linestyle="--", label=high_name),
        ]
        legend = ax.legend(
            handles=system_handles, loc="upper left", fontsize=9, title="System"
        )
        ax.add_artist(legend)
        ax.legend(
            handles=style_handles, loc="lower right", fontsize=9, title="Größe von M"
        )

        fig.tight_layout()
        name = f"gesamtlaufzeit_{elem}byte{tag}"
        fig.savefig(target / f"{name}.png", dpi=200)
        fig.savefig(target / f"{name}.pdf")
        plt.close(fig)
        print(f"Gespeichert: {target / name}.png")


if __name__ == "__main__":
    main()
