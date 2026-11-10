#!/usr/bin/env python3
"""Vergleich der Gesamtlaufzeit und der Zeit pro Schlüssel dreier Systeme.

Erzeugt insgesamt sechs Graphen:

Gesamtlaufzeit:
  gesamtlaufzeit_4byte.png/.pdf
  gesamtlaufzeit_64byte.png/.pdf

Einfluss der Konfiguration:
  einfluss_M_4byte.png/.pdf
  einfluss_M_64byte.png/.pdf
  einfluss_B_4byte.png/.pdf
  einfluss_B_64byte.png/.pdf

Farben:
  Grün  = Apple M5 Pro (macOS)
  Rot   = Ryzen 7 5800X (Linux)
  Blau  = Ryzen 3 3300X (Windows)

Marker:
  Kreis     = n = 2^12
  Quadrat   = n = 2^19
  Dreieck   = n = 2^25

Aufruf:
    python3 plot_vergleich.py

Optional:
    python3 plot_vergleich.py --M 262144 --B 4096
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

# Ordnername, Beschriftung, Farbe, Marker
SYSTEMS = [
    ("messung_dlieber", "Apple M5 Pro (macOS)", "tab:green", "s"),
    ("luhaupt", "Ryzen 7 5800X (Linux)", "tab:red", "o"),
    ("messung_niliev", "Ryzen 3 3300X (Windows)", "tab:blue", "^"),
]

# Elementanzahlen für die Einflussgraphen
N_VALUES = (2**12, 2**19, 2**25)

# Marker zur Unterscheidung der Elementanzahlen
N_MARKERS = {
    2**12: "o",
    2**19: "s",
    2**25: "^",
}


def load(folder):
    """Lädt die Messdaten eines Systems."""
    path = RESULTS / folder / "summary.csv"

    with path.open(newline="") as f:
        return [
            {key: float(value) for key, value in row.items()}
            for row in csv.DictReader(f)
        ]


def n_label(value, _=None):
    """Beschriftet n als Zweierpotenz."""
    return rf"$2^{{{int(round(math.log2(value)))}}}$"


def byte_label(value, _=None):
    """Beschriftet Byte-Werte als KiB bzw. MiB."""
    if value >= 1024 * 1024:
        return f"{value / (1024 * 1024):g} MiB"
    if value >= 1024:
        return f"{value / 1024:g} KiB"
    return f"{value:g} B"


def runtime_envelope(rows, elem):
    """Minimale und maximale median_seconds je n über alle Konfigurationen."""

    rows = [r for r in rows if r["element_bytes"] == elem]

    ns = sorted({r["n"] for r in rows})
    lows = []
    highs = []

    for n in ns:
        group = [r for r in rows if r["n"] == n]

        lows.append(min(r["median_seconds"] for r in group))
        highs.append(max(r["median_seconds"] for r in group))

    return ns, lows, highs


def configuration_data(
    rows,
    elem,
    n,
    x_parameter,
    fixed_parameter,
    fixed_value,
):
    """Ermittelt median_ns_per_key für die verschiedenen Konfigurationen.

    Falls mehrere Einträge für dieselbe Konfiguration existieren,
    wird der Median ihrer median_ns_per_key-Werte verwendet.
    """

    selected = [
        r
        for r in rows
        if r["element_bytes"] == elem
        and r["n"] == n
        and r[fixed_parameter] == fixed_value
    ]

    grouped = {}

    for row in selected:
        x = row[x_parameter]
        grouped.setdefault(x, []).append(row["median_ns_per_key"])

    xs = sorted(grouped)
    ys = [
        sorted(grouped[x])[len(grouped[x]) // 2]
        if len(grouped[x]) % 2
        else (
            sorted(grouped[x])[len(grouped[x]) // 2 - 1]
            + sorted(grouped[x])[len(grouped[x]) // 2]
        )
        / 2
        for x in xs
    ]

    return xs, ys


def plot_runtime(data, elem):
    """Erstellt den Gesamtlaufzeitvergleich."""

    fig, ax = plt.subplots(figsize=(9, 6))

    for folder, label, color, marker in SYSTEMS:
        if folder not in data:
            continue

        ns, lows, highs = runtime_envelope(data[folder], elem)

        if not ns:
            continue

        # Minimale Laufzeit
        ax.plot(
            ns,
            lows,
            color=color,
            marker=marker,
            markersize=4,
            linewidth=1.8,
            linestyle="-",
        )

        # Maximale Laufzeit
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

        # Spannweite
        ax.fill_between(
            ns,
            lows,
            highs,
            color=color,
            alpha=0.08,
            linewidth=0,
        )

    ax.set_xscale("log", base=2)
    ax.set_yscale("log")

    ax.xaxis.set_major_formatter(FuncFormatter(n_label))
    ax.set_xticks([2**e for e in range(12, 26, 2)])

    ax.set_xlabel("Anzahl Elemente n")
    ax.set_ylabel("Gesamtlaufzeit [s]")

    ax.set_title(
        f"Gesamtlaufzeit, {elem}-Byte-Elemente\n"
        "Minimum und Maximum über alle (M, B)-Konfigurationen"
    )

    ax.grid(True, which="major", alpha=0.25)
    ax.spines[["top", "right"]].set_visible(False)

    # Legende für Systeme
    system_handles = [
        Line2D(
            [0],
            [0],
            color=color,
            marker=marker,
            linewidth=1.8,
            label=label,
        )
        for folder, label, color, marker in SYSTEMS
        if folder in data
    ]

    # Legende für Linienstile
    style_handles = [
        Line2D(
            [0],
            [0],
            color="0.3",
            linestyle="-",
            label="Minimale Laufzeit",
        ),
        Line2D(
            [0],
            [0],
            color="0.3",
            linestyle="--",
            label="Maximale Laufzeit",
        ),
    ]

    legend = ax.legend(
        handles=system_handles,
        loc="upper left",
        fontsize=9,
        title="System",
    )
    ax.add_artist(legend)

    ax.legend(
        handles=style_handles,
        loc="lower right",
        fontsize=9,
    )

    fig.tight_layout()

    save(fig, f"gesamtlaufzeit_{elem}byte")


def plot_influence(
    data,
    elem,
    parameter,
    fixed_parameter,
    fixed_value,
):
    """Erstellt einen Einflussgraphen für M oder B.

    Alle drei Systeme und alle drei Elementanzahlen werden
    gemeinsam in einem Graphen dargestellt.
    """

    fig, ax = plt.subplots(figsize=(10, 7))

    for folder, label, color, _ in SYSTEMS:
        if folder not in data:
            continue

        for n in N_VALUES:
            xs, ys = configuration_data(
                data[folder],
                elem,
                n,
                parameter,
                fixed_parameter,
                fixed_value,
            )

            if not xs:
                continue

            ax.plot(
                xs,
                ys,
                color=color,
                marker=N_MARKERS[n],
                markersize=5,
                linewidth=1.5,
                linestyle="-",
            )

    ax.set_xscale("log", base=2)

    ax.xaxis.set_major_formatter(FuncFormatter(byte_label))

    ax.set_xlabel(f"{parameter[0]} [Byte]")
    ax.set_ylabel("Median der Zeit pro Schlüssel [ns]")

    ax.set_title(
        f"Einfluss von {parameter[0]} auf die Zeit pro Schlüssel\n"
        f"{elem}-Byte-Elemente, "
        f"{fixed_parameter[0]} = {byte_label(fixed_value)}"
    )

    ax.grid(True, which="major", alpha=0.25)
    ax.spines[["top", "right"]].set_visible(False)

    # Legende für die Systeme
    system_handles = [
        Line2D(
            [0],
            [0],
            color=color,
            linewidth=1.8,
            label=label,
        )
        for folder, label, color, _ in SYSTEMS
        if folder in data
    ]

    # Legende für die Elementanzahlen
    n_handles = [
        Line2D(
            [0],
            [0],
            color="0.3",
            marker=N_MARKERS[n],
            linestyle="-",
            label=rf"$n=2^{{{int(math.log2(n))}}}$",
        )
        for n in N_VALUES
    ]

    legend1 = ax.legend(
        handles=system_handles,
        loc="upper left",
        fontsize=8,
        title="System",
    )
    ax.add_artist(legend1)

    ax.legend(
        handles=n_handles,
        loc="upper right",
        fontsize=9,
        title="Elementanzahl",
    )

    fig.tight_layout()

    save(fig, f"einfluss_{parameter[0]}_{elem}byte")


def save(fig, name):
    """Speichert einen Graphen als PNG und PDF."""

    target = RESULTS / "vergleich"
    target.mkdir(parents=True, exist_ok=True)

    fig.savefig(target / f"{name}.png", dpi=200)
    fig.savefig(target / f"{name}.pdf")

    plt.close(fig)

    print(f"Gespeichert: {target / name}.png")
    print(f"Gespeichert: {target / name}.pdf")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--M",
        type=int,
        default=256 * 1024,
        help="Festes M für den B-Vergleich (Standard: 256 KiB)",
    )

    parser.add_argument(
        "--B",
        type=int,
        default=4096,
        help="Festes B für den M-Vergleich (Standard: 4096 Byte)",
    )

    args = parser.parse_args()

    # Messdaten laden
    data = {}

    for folder, label, *_ in SYSTEMS:
        try:
            data[folder] = load(folder)
            print(f"Geladen: {folder}")
        except FileNotFoundError:
            print(
                f"Hinweis: results/{folder}/summary.csv fehlt, System wird ausgelassen."
            )

    if not data:
        raise SystemExit("Keine Messdaten gefunden.")

    # Zwei Gesamtlaufzeitgraphen
    for elem in (4, 64):
        plot_runtime(data, elem)

    # Vier Einflussgraphen
    for elem in (4, 64):
        # Einfluss von M bei konstantem B
        plot_influence(
            data,
            elem,
            parameter="M_bytes",
            fixed_parameter="B_bytes",
            fixed_value=args.B,
        )

        # Einfluss von B bei konstantem M
        plot_influence(
            data,
            elem,
            parameter="B_bytes",
            fixed_parameter="M_bytes",
            fixed_value=args.M,
        )


if __name__ == "__main__":
    main()
