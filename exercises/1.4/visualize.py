#!/usr/bin/env python3
"""Vorhandene Messungen als PNG und PDF darstellen; startet keine Benchmarks."""

import argparse
import csv
import json
import math
from pathlib import Path
import re
import sys

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.ticker import FuncFormatter, MaxNLocator
except ImportError:
    sys.exit("Matplotlib fehlt. Installation: python3 -m pip install matplotlib")

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
MARKERS = ["o", "s", "^", "D", "v", "P", "X"]
LINES = ["-", "--", "-.", ":"]


def byte_label(value):
    for size, unit in [(1024**3, "GiB"), (1024**2, "MiB"), (1024, "KiB")]:
        if value >= size:
            return f"{value / size:g} {unit}"
    return f"{value:g} B"


def n_label(value):
    exponent = math.log2(value)
    return rf"$2^{{{int(exponent)}}}$" if exponent.is_integer() else f"{value:g}"


def cache_sizes(metadata):
    """Nur Daten-/Unified-Caches; gleiche Kapazitaeten zusammenfassen."""
    host = metadata.get("hardware", {})
    sizes = set()
    # macOS: generische Angaben und Angaben je CPU-Gruppe.
    for line in host.get("cpu_and_caches", "").splitlines():
        match = re.match(r"hw\.(?:perflevel\d+\.)?l([123])(d|i)?cachesize:\s*(\d+)", line)
        if match and match[2] != "i" and int(match[3]) > 0:
            level = "L1D" if match[1] == "1" else f"L{match[1]}"
            sizes.add((level, int(match[3])))
    # Aeltere Messdateien speichern sysctl-Angaben als Dictionary.
    for key, value in host.get("sysctl", {}).items():
        match = re.search(r"l([123])(d|i)?cachesize$", key)
        if match and match[2] != "i" and int(value) > 0:
            sizes.add(("L1D" if match[1] == "1" else f"L{match[1]}", int(value)))
    # Linux: sysfs meldet die Groesse je Cache-Sharing-Gruppe.
    for entry in host.get("caches", []):
        if entry["type"] not in ("Data", "Unified"):
            continue
        match = re.fullmatch(r"(\d+)\s*([KMG]?)(?:i?B)?", entry["size"], re.IGNORECASE)
        if match:
            size = int(match[1]) * 1024 ** ("KMG".find(match[2].upper()) + 1 if match[2] else 0)
            sizes.add(("L1D" if entry["level"] == "1" else f"L{entry['level']}", size))
    return sorted(sizes, key=lambda item: item[1])


def load_run(folder):
    fields = ["n", "element_bytes", "data_bytes", "M_bytes", "B_bytes",
              "median_seconds", "min_seconds", "max_seconds", "median_ns_per_key"]
    with (folder / "summary.csv").open(newline="") as stream:
        rows = [{key: float(row[key]) for key in fields} for row in csv.DictReader(stream)]
    if not rows:
        raise ValueError(f"Keine Messwerte: {folder}")
    for row in rows:
        if any(not math.isfinite(value) or value <= 0 for value in row.values()):
            raise ValueError(f"Ungueltige Messwerte: {folder}")
    metadata_path = folder / "metadata.json"
    metadata = json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
    if metadata.get("status", "complete") != "complete":
        print(f"Hinweis: {folder.name} ist nicht abgeschlossen; zeige vorhandene Messwerte.")
    return folder, rows, metadata


def draw_series(ax, rows, xs, xkey, metric, label, index):
    lookup = {row[xkey]: row for row in rows}
    values = [lookup[x][metric] if x in lookup else math.nan for x in xs]
    color = plt.get_cmap("tab10")(index % 10)
    ax.plot(xs, values, label=label, color=color, marker=MARKERS[index % len(MARKERS)],
            linestyle=LINES[index % len(LINES)], markersize=4, linewidth=1.5)
    scale = lambda row: 1e9 / row["n"] if metric == "median_ns_per_key" else 1
    lower = [lookup[x]["min_seconds"] * scale(lookup[x]) if x in lookup else math.nan for x in xs]
    upper = [lookup[x]["max_seconds"] * scale(lookup[x]) if x in lookup else math.nan for x in xs]
    ax.fill_between(xs, lower, upper, color=color, alpha=0.08, linewidth=0)


def finish_figure(fig, axes, title, note):
    handles = {}
    for ax in axes:
        ax.grid(True, which="major", alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)
        lines, labels = ax.get_legend_handles_labels()
        handles.update(zip(labels, lines))
    fig.suptitle(title, fontsize=14)
    if handles:
        fig.legend(handles.values(), handles.keys(), loc="lower center",
                   bbox_to_anchor=(0.5, 0.055), ncol=min(4, len(handles)), fontsize=9)
    fig.text(0.5, 0.015, note, ha="center", fontsize=8)
    fig.tight_layout(rect=(0, 0.19, 1, 0.93))


def plot_run(run, name, title, xkey, groupkey, metric, fixed, show_caches=False):
    folder, all_rows, metadata = run
    elements = sorted({int(row["element_bytes"]) for row in all_rows})
    fig, axes = plt.subplots(1, len(elements), figsize=(6 * len(elements), 6), squeeze=False)
    axes = axes.ravel()
    for ax, elem in zip(axes, elements):
        rows = [row for row in all_rows if row["element_bytes"] == elem
                and all(row[key] == value for key, value in fixed.items())]
        groups = sorted({row[groupkey] for row in rows})
        if groupkey == "n" and len(groups) > 3:
            groups = [groups[0], groups[len(groups) // 2], groups[-1]]
        if xkey in ("n", "data_bytes"):
            ns = [2**e for e in metadata.get("exponents", range(12, 26))]
            xs = [n * elem if xkey == "data_bytes" else n for n in ns]
        else:
            xs = sorted({pair[0 if xkey == "M_bytes" else 1]
                         for pair in metadata.get("M_B_pairs", [])
                         if pair[1 if xkey == "M_bytes" else 0] == next(iter(fixed.values()))})
            xs = xs or sorted({row[xkey] for row in rows})
        internal_m = metadata.get("internal_M_bytes")
        for index, group in enumerate(groups):
            if groupkey == "n":
                label = f"n = {n_label(group)}"
            elif internal_m is not None and group == internal_m:
                label = f"intern (M = {byte_label(group)})"
            else:
                label = f"M = {byte_label(group)}"
            style = sorted({row["M_bytes"] for row in all_rows}).index(group) if groupkey == "M_bytes" else index
            draw_series(ax, [row for row in rows if row[groupkey] == group],
                        xs, xkey, metric, label, style)
        ax.set_title(f"{elem}-Byte-Elemente")
        ax.set_xscale("log", base=2)
        if xs:
            ax.set_xlim(min(xs) / 1.08, max(xs) * 1.08)
            ticks = xs[::2] if len(xs) > 8 else xs
            if xkey == "n" and ticks[-1] != xs[-1]:
                ticks.append(xs[-1])
            ax.set_xticks(ticks)
        ax.minorticks_off()
        if xkey == "n":
            ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: n_label(value)))
            ax.set_xlabel("Anzahl Elemente n (logarithmisch, Basis 2)")
        else:
            ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: byte_label(value)))
            ax.set_xlabel({"data_bytes": "Eingabemenge", "M_bytes": "Algorithmusparameter M",
                           "B_bytes": "Algorithmusparameter B"}[xkey] + " (logarithmisch)")
        if metric == "median_seconds":
            ax.set_yscale("log")
            ax.set_ylabel("Median der Laufzeit [s] (logarithmisch)")
        else:
            ax.set_ylim(bottom=0)
            ax.set_ylabel("Median der Zeit pro Schlüssel [ns]")
            ax.yaxis.set_major_locator(MaxNLocator(nbins=6))
        if not rows:
            ax.text(0.5, 0.5, "Keine passenden Messwerte", transform=ax.transAxes, ha="center")
        if show_caches and xs:
            for level, size in cache_sizes(metadata):
                if min(xs) <= size <= max(xs):
                    ax.axvline(size, color="0.5", linestyle=":", linewidth=1)
                    ax.text(size, 0.98, f" {level}: {byte_label(size)}", rotation=90,
                            va="top", fontsize=8, transform=ax.get_xaxis_transform())
    fixed_label = ", ".join(f"{key[0]} = {byte_label(value)}" for key, value in fixed.items())
    note = "Linien: Median; Schattierung: Minimum bis Maximum; fehlende Werte bleiben als Lücken sichtbar."
    if show_caches:
        note += "\nCache-Linien zeigen Kapazitäten; die Eingabemenge ist nicht der gesamte Arbeitsbereich."
    finish_figure(fig, axes, f"{folder.name}: {title}\n{fixed_label}", note)
    return fig


def compare_runs(runs):
    fig, axes = plt.subplots(1, 2, figsize=(12, 6))
    for ax, elem in zip(axes, (4, 64)):
        xs = sorted({2**e for _, _, meta in runs for e in meta.get("exponents", range(12, 26))})
        for index, (folder, rows, _) in enumerate(runs):
            selected = [row for row in rows if row["element_bytes"] == elem
                        and row["M_bytes"] == 256 * 1024 and row["B_bytes"] == 4096]
            draw_series(ax, selected, xs, "n", "median_ns_per_key", folder.name, index)
        ax.set_xscale("log", base=2)
        ax.set_xticks(sorted(set(xs[::2] + [xs[-1]])))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: n_label(value)))
        ax.minorticks_off()
        ax.set_ylim(bottom=0)
        ax.set_title(f"{elem}-Byte-Elemente")
        ax.set_xlabel("Anzahl Elemente n (logarithmisch, Basis 2)")
        ax.set_ylabel("Median der Zeit pro Schlüssel [ns]")
    finish_figure(fig, axes, "Rechnervergleich: M = 256 KiB, B = 4 KiB",
                  "Linien: Median; Schattierung: Minimum bis Maximum. Gleichen Quellcode und Messparameter verwenden.")
    target = RESULTS / "vergleich"
    target.mkdir(parents=True, exist_ok=True)
    fig.savefig(target / "rechnervergleich.png", dpi=200)
    fig.savefig(target / "rechnervergleich.pdf")
    plt.close(fig)
    print(f"Rechnervergleich: {target}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="*", type=Path, help="Optional einzelne Ergebnisordner")
    args = parser.parse_args()
    folders = []
    for path in args.folders:
        if not path.is_absolute():
            path = HERE / path if path.parts[:1] == ("results",) else RESULTS / path
        folders.append(path)
    folders = folders or sorted(path.parent for path in RESULTS.glob("*/summary.csv"))
    if not folders:
        raise ValueError(f"Keine Messungen unter {RESULTS} gefunden")
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42, "axes.formatter.useoffset": False})
    runs = [load_run(folder.resolve()) for folder in folders]
    plots = [
        ("laufzeit", "Gesamtlaufzeit", "n", "M_bytes", "median_seconds", {"B_bytes": 4096}),
        ("zeit_pro_schluessel", "Zeit pro Schlüssel", "n", "M_bytes", "median_ns_per_key", {"B_bytes": 4096}),
        ("einfluss_M", "Einfluss von M", "M_bytes", "n", "median_ns_per_key", {"B_bytes": 4096}),
        ("einfluss_B", "Einfluss von B", "B_bytes", "n", "median_ns_per_key", {"M_bytes": 256 * 1024}),
        ("cache_vergleich", "Eingabemenge und Cache-Größen", "data_bytes", "M_bytes", "median_ns_per_key",
         {"M_bytes": 256 * 1024, "B_bytes": 4096}),
    ]
    for run in runs:
        target = run[0] / "diagramme"
        target.mkdir(exist_ok=True)
        with PdfPages(target / "diagramme.pdf") as pdf:
            for spec in plots:
                fig = plot_run(run, *spec, show_caches=spec[0] == "cache_vergleich")
                fig.savefig(target / f"{spec[0]}.png", dpi=200)
                pdf.savefig(fig)
                plt.close(fig)
        print(f"Diagramme: {target}")
    if len(runs) > 1:
        compare_runs(runs)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"Fehler: {error}")
