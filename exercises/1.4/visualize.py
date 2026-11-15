#!/usr/bin/env python3
"""Vorhandene Messungen als PNG und PDF darstellen; startet keine Benchmarks."""

import argparse
import csv
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "ae-matplotlib"))

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.ticker import FuncFormatter
except ImportError:
    sys.exit("Matplotlib fehlt. Installation: python3 -m pip install matplotlib")

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
COLORS = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00"]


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


@dataclass
class Run:
    folder: Path
    external: list
    internal: list
    metadata: dict

    @property
    def elements(self):
        return sorted({r["element_bytes"] for r in self.external})

    def ns(self, elem):
        measured = {r["n"] for r in self.external + self.internal if r["element_bytes"] == elem}
        return sorted(measured | {2**e for e in self.metadata.get("exponents", [])})


def read_summary(path, internal=False):
    rows = []
    integer_fields = ("n", "element_bytes", "data_bytes", "M_bytes", "B_bytes", "repeats",
                      "merge_levels")
    time_fields = ("median_seconds", "min_seconds", "max_seconds", "median_ns_per_key")
    with path.open(newline="") as stream:
        for source in csv.DictReader(stream):
            row = {k: int(source[k]) for k in integer_fields}
            row.update({k: float(source[k]) for k in time_fields})
            row.update({k: int(source[k]) if source[k] else None for k in ("reads", "writes")})
            if (any(row[k] <= 0 for k in ("n", "element_bytes", "repeats"))
                    or row["data_bytes"] != row["n"] * row["element_bytes"]
                    or any(not math.isfinite(row[k]) or row[k] <= 0 for k in time_fields)
                    or not row["min_seconds"] <= row["median_seconds"] <= row["max_seconds"]
                    or row["merge_levels"] < 0):
                raise ValueError(f"Ungültige Messwerte in {path}: n={row['n']}")
            if not math.isclose(row["median_ns_per_key"], row["median_seconds"] * 1e9 / row["n"],
                                rel_tol=1e-6):
                raise ValueError(f"Zeit pro Schlüssel passt nicht zur Gesamtzeit: {path}")
            if internal:
                if row["M_bytes"] != 0 or row["B_bytes"] != 0:
                    raise ValueError(f"Interner Vergleich muss unabhängig von M/B sein: {path}")
            elif (row["B_bytes"] < row["element_bytes"]
                  or row["M_bytes"] // row["B_bytes"] < 4
                  or any(row[k] is None or row[k] < 0 for k in ("reads", "writes"))):
                raise ValueError(f"Ungültige externe Parameter/Zähler: {path}")
            rows.append(row)
    keys = [(r["n"], r["element_bytes"], r["M_bytes"], r["B_bytes"]) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError(f"Doppelte Konfigurationen in {path}")
    return rows


def load_run(folder):
    rows = read_summary(folder / "summary.csv")
    if not rows:
        raise ValueError(f"Keine Messwerte: {folder}")
    path = folder / "internal_summary.csv"
    internal = read_summary(path, internal=True) if path.exists() else []
    path = folder / "metadata.json"
    meta = json.loads(path.read_text()) if path.exists() else {}
    if meta.get("status", "complete") != "complete":
        print(f"Hinweis: {folder.name} ist nicht abgeschlossen; vorhandene Werte werden gezeigt.")
    if not internal:
        print(f"Hinweis: {folder.name}: kein separater klassischer Mergesort vorhanden.")
    return Run(folder, rows, internal, meta)


def select(rows, **criteria):
    return [r for r in rows if all(r[k] == v for k, v in criteria.items())]


def representatives(values):
    values = sorted(set(values))
    return values if len(values) <= 3 else [values[0], values[len(values) // 2], values[-1]]


def panels(run, rows=1):
    return plt.subplots(rows, len(run.elements), figsize=(7 * len(run.elements), 6.8 if rows == 1 else 9),
                        squeeze=False)


def log_x(ax, xs, kind="n"):
    xs = sorted(set(xs))
    ax.set_xscale("log", base=2)
    if xs:
        ticks = xs if len(xs) <= 8 else sorted(set(xs[::2] + [xs[-1]]))
        if kind != "n" and len(ticks) > 2 and math.log2(ticks[-1] / ticks[-2]) < 2:
            ticks.pop(-2)
        ax.set_xticks(ticks)
        ax.set_xlim(xs[0] / 1.18, xs[-1] * 1.18)
    ax.xaxis.set_major_formatter(FuncFormatter(
        lambda v, _: n_label(v) if kind == "n" else byte_label(v)))
    ax.minorticks_off()


def line(ax, rows, xs, xkey, metric, label, color, style="-", mark_zero=False):
    lookup = {r[xkey]: r for r in rows}
    ys = [lookup[x][metric] if x in lookup else math.nan for x in xs]
    ax.plot(xs, ys, label=label, color=color, linestyle=style, marker="o", markersize=3.5,
            linewidth=2 if color == "#222222" else 1.5)
    if metric in ("median_seconds", "median_ns_per_key"):
        def value(x, column):
            if x not in lookup:
                return math.nan
            r = lookup[x]
            return r[column] * (1e9 / r["n"] if metric == "median_ns_per_key" else 1)
        ax.fill_between(xs, [value(x, "min_seconds") for x in xs],
                        [value(x, "max_seconds") for x in xs], color=color, alpha=0.10, linewidth=0)
    if mark_zero:
        zero = [x for x in xs if x in lookup and lookup[x]["merge_levels"] == 0]
        ax.plot(zero, [lookup[x][metric] for x in zero], linestyle="none", marker="o",
                markersize=5, markerfacecolor="white", markeredgecolor=color, zorder=4)


def finish(fig, axes, title, extra_handles=()):
    handles = {}
    for ax in axes.flat:
        ax.grid(True, which="major", alpha=0.22)
        ax.spines[["top", "right"]].set_visible(False)
        h, labels = ax.get_legend_handles_labels()
        handles.update(zip(labels, h))
    for handle in extra_handles:
        handles[handle.get_label()] = handle
    fig.suptitle(title, fontsize=14, y=0.98)
    bottom = 0.03
    if handles:
        columns = min(3, len(handles))
        legend_rows = math.ceil(len(handles) / columns)
        fig.legend(handles.values(), handles.keys(), loc="lower center", bbox_to_anchor=(0.5, 0.01),
                   ncol=columns, fontsize=9, frameon=False)
        bottom = (0.25 * legend_rows + 0.25) / fig.get_figheight()
    fig.tight_layout(rect=(0, bottom, 1, 0.93), h_pad=2)
    return fig


def no_merge_handle():
    from matplotlib.lines import Line2D
    return Line2D([], [], color="0.4", marker="o", markerfacecolor="white", linestyle="none",
                  label="Offener Punkt: kein Merge-Schritt")


def runtime_memories(run, block):
    values = sorted({r["M_bytes"] for r in run.external if r["B_bytes"] == block})
    preferred = [16 * 1024, 256 * 1024, 4 * 1024**2, 64 * 1024**2]
    return sorted(set([v for v in preferred if v in values] + values[-1:]))


def plot_runtime(run, block, metric):
    fig, axes = panels(run)
    memories = runtime_memories(run, block)
    for ax, elem in zip(axes[0], run.elements):
        xs = run.ns(elem)
        for i, memory in enumerate(memories):
            rows = select(run.external, element_bytes=elem, B_bytes=block, M_bytes=memory)
            line(ax, rows, xs, "n", metric, f"M = {byte_label(memory)}", COLORS[i], mark_zero=True)
        baseline = select(run.internal, element_bytes=elem)
        if baseline:
            line(ax, baseline, xs, "n", metric, "Klassischer Mergesort", "#222222", "--")
        log_x(ax, xs)
        ax.set_title(f"{elem}-Byte-Elemente")
        ax.set_xlabel("Anzahl Elemente n")
        if metric == "median_seconds":
            ax.set_yscale("log")
            ax.set_ylabel("Gesamtlaufzeit [s], logarithmisch")
        else:
            ax.set_ylim(bottom=0)
            ax.set_ylabel("Zeit pro Schlüssel [ns]")
    title = "Gesamtlaufzeit" if metric == "median_seconds" else "Zeit pro Schlüssel"
    return finish(fig, axes, f"{run.folder.name}: {title} · B = {byte_label(block)}",
                  [no_merge_handle()])


def best_merge_rows(run, elem, block):
    candidates = select(run.external, element_bytes=elem, B_bytes=block)
    return [min(group, key=lambda r: r["median_seconds"])
            for n in run.ns(elem)
            if (group := [r for r in candidates if r["n"] == n and r["merge_levels"] > 0])]


def plot_parameter(run, parameter, memory, block):
    fig, axes = panels(run)
    xkey = f"{parameter}_bytes"
    fixed = {"B_bytes": block} if parameter == "M" else {"M_bytes": memory}
    fixed_label = f"B = {byte_label(block)}" if parameter == "M" else f"M = {byte_label(memory)}"
    for col, elem in enumerate(run.elements):
        rows = select(run.external, element_bytes=elem, **fixed)
        xs = sorted({r[xkey] for r in rows})
        ns = representatives(r["n"] for r in rows)
        for i, n in enumerate(ns):
            selected = select(rows, n=n)
            label = f"Extern, n = {n_label(n)}"
            line(axes[0, col], selected, xs, xkey, "median_ns_per_key", label, COLORS[i], mark_zero=True)
            baseline = select(run.internal, element_bytes=elem, n=n)
            if baseline and xs:
                axes[0, col].plot(xs, [baseline[0]["median_ns_per_key"]] * len(xs),
                                  color=COLORS[i], linestyle="--", linewidth=1.8,
                                  label=f"Klassisch, n = {n_label(n)}")
        axes[0, col].set_title(f"{elem}-Byte-Elemente")
        axes[0, col].set_ylabel("Zeit pro Schlüssel [ns]")
        axes[0, col].set_ylim(bottom=0)
        log_x(axes[0, col], xs, parameter)
        axes[0, col].set_xlabel(f"Algorithmusparameter {parameter} [Byte]")
    return finish(fig, axes, f"{run.folder.name}: Einfluss von {parameter} · {fixed_label}")


def cache_lines(ax, metadata, xs):
    if not xs:
        return
    for index, (level, size) in enumerate(cache_sizes(metadata)):
        if min(xs) <= size <= max(xs):
            ax.axvline(size, color="0.5", linestyle=":", linewidth=1)
            ax.text(size, 0.98 - 0.12 * (index % 3), f" {level}: {byte_label(size)}",
                    transform=ax.get_xaxis_transform(), rotation=90, va="top", fontsize=8)


def plot_cache(run, memory, block):
    fig, axes = panels(run)
    for ax, elem in zip(axes[0], run.elements):
        xs = [n * elem for n in run.ns(elem)]
        rows = select(run.external, element_bytes=elem, M_bytes=memory, B_bytes=block)
        line(ax, rows, xs, "data_bytes", "median_ns_per_key", f"Extern: M = {byte_label(memory)}",
             COLORS[0], mark_zero=True)
        if run.internal:
            line(ax, select(run.internal, element_bytes=elem), xs, "data_bytes", "median_ns_per_key",
                 "Klassischer Mergesort", "#222222", "--")
        cache_lines(ax, run.metadata, xs)
        log_x(ax, xs, "bytes")
        ax.set_title(f"{elem}-Byte-Elemente")
        ax.set_xlabel("Größe der Eingabedaten [Byte]")
        ax.set_ylabel("Zeit pro Schlüssel [ns]")
        ax.set_ylim(bottom=0)
    return finish(fig, axes, f"{run.folder.name}: Eingabegröße und Hardware-Caches · B = {byte_label(block)}",
                  [no_merge_handle()])


def comparison_rows(run, memory, block):
    result = []
    for base in run.internal:
        elem, n = base["element_bytes"], base["n"]
        fixed = select(run.external, element_bytes=elem, n=n, M_bytes=memory, B_bytes=block)
        best = select(best_merge_rows(run, elem, block), n=n)
        row = {"n": n, "element_bytes": elem, "internal_seconds": base["median_seconds"],
               "fixed_M_bytes": memory, "fixed_B_bytes": block,
               "fixed_external_seconds": fixed[0]["median_seconds"] if fixed else "",
               "best_merge_M_bytes": best[0]["M_bytes"] if best else "",
               "best_merge_seconds": best[0]["median_seconds"] if best else "",
               "internal_over_best_merge": base["median_seconds"] / best[0]["median_seconds"] if best else ""}
        result.append(row)
    return sorted(result, key=lambda r: (r["element_bytes"], r["n"]))


def write_report(run, target, memory, block):
    comparisons = comparison_rows(run, memory, block)
    if comparisons:
        with (target / "vergleich.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(comparisons[0]))
            writer.writeheader(); writer.writerows(comparisons)
    lines = [f"# Auswertung: {run.folder.name}", "",
             f"{len(run.external)} externe Konfigurationen; {len(run.internal)} Vergleiche mit klassischem Mergesort. "
             f"Status laut Metadaten: {run.metadata.get('status', 'unbekannt')}.", "",
             "Alle Laufzeiten sind Mediane. Bänder zeigen Min/Max der Wiederholungen, keine Konfidenzintervalle. "
             "Fehlende Konfigurationen werden nicht interpoliert. "
             "M und B sind Algorithmusparameter, keine veränderten Hardware-Eigenschaften.", "",
             "## Vergleich auf der jeweils größten gemeinsamen Eingabe", "",
             f"Extern: B = {byte_label(block)}. Das beste M mit mindestens einem Merge-Durchlauf "
             "wird nachträglich je Eingabegröße gewählt; dies ist kein Vergleich mit einer einzigen festen Konfiguration.", "",
             "| Elementgröße | n | Klassisch [s] | Extern fest [s] | Bestes M mit Merge | Extern best [s] | Faktor Klassisch/Extern best |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for elem in run.elements:
        rows = [r for r in comparisons if r["element_bytes"] == elem and r["best_merge_seconds"] != ""]
        if not rows:
            continue
        r = max(rows, key=lambda r: r["n"])
        fixed = f"{r['fixed_external_seconds']:.4f}" if r["fixed_external_seconds"] != "" else "fehlt"
        lines.append(f"| {elem} B | 2^{int(math.log2(r['n']))} | {r['internal_seconds']:.4f} | {fixed} | "
                     f"{byte_label(r['best_merge_M_bytes'])} | {r['best_merge_seconds']:.4f} | {r['internal_over_best_merge']:.3f} |")
    if not comparisons:
        lines.append("\nKein separater Vergleich mit klassischem Mergesort vorhanden; große M-Werte werden nicht als solcher ausgegeben.")
    lines += ["", f"Extern fest bedeutet M = {byte_label(memory)}, B = {byte_label(block)}. "
              "Faktor > 1 bedeutet: externe Variante schneller. Faktor < 1 bedeutet: klassischer Mergesort schneller.", "",
              "## Große M-Werte", "",
              "Die Implementierung sortiert Anfangsruns mit std::sort. Ab M >= 2D passt die gesamte Eingabe "
              "in einen Run: keine Merge-Durchläufe mehr, aber weiterhin Hilfsarray-Allokation. "
              "Das ist ein eigener Vergleichsfall und kein klassischer Mergesort. "
              "Offene Punkte markieren solche Fälle in den Laufzeitdiagrammen.", "",
              "| Elementgröße | Größtes n | M | ns/Schlüssel | Merge-Durchläufe |",
              "| --- | --- | --- | --- | --- |"]
    for elem in run.elements:
        sweep = select(run.external, element_bytes=elem, B_bytes=block)
        if not sweep:
            continue
        n = max(r["n"] for r in sweep)
        for r in sorted(select(sweep, n=n), key=lambda r: r["M_bytes"]):
            lines.append(f"| {elem} B | 2^{int(math.log2(n))} | {byte_label(r['M_bytes'])} | "
                         f"{r['median_ns_per_key']:.2f} | {r['merge_levels']} |")
    lines += ["", "## Diagramme lesen", "",
              "- `laufzeit`: absolute Zeit bei ausgewählten festen M-Werten und klassischem Mergesort.",
              "- `zeit_pro_schluessel`: dieselben Konfigurationen in ns pro Schlüssel.",
              "- `einfluss_M` / `einfluss_B`: Zeit pro Schlüssel; gestrichelte horizontale Referenzen sind Zeiten des klassischen Mergesorts.",
              "- `cache_vergleich`: Eingabegröße mit gemeldeten Cache-Kapazitäten. Eine Grenzüberschreitung beweist keine Ursache.",
              "",
              "Die Vergleiche zeigen die Gesamtkosten der Implementierungen: unter anderem std::sort-Anfangsruns, "
              "Heap-Verwaltung, Kopieren und Allokation. Sie isolieren keine einzelnen Cache-Effekte. "
              "Es liegen keine Hardware-Zähler oder Messungen der tatsächlich ausgeführten CPU-Kerne vor.", "",
              "[Gesamtes Diagramm-PDF](diagramme.pdf). Einzelne Grafiken liegen als PNG und PDF daneben.", ""]
    (target / "auswertung.md").write_text("\n".join(lines))


def compare_runs(runs, memory, block):
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.8), squeeze=False)
    for ax, elem in zip(axes[0], (4, 64)):
        xs = sorted({n for run in runs for n in run.ns(elem)})
        for i, run in enumerate(runs):
            rows = select(run.external, element_bytes=elem, M_bytes=memory, B_bytes=block)
            line(ax, rows, xs, "n", "median_ns_per_key", run.folder.name, COLORS[i % len(COLORS)])
        log_x(ax, xs)
        ax.set_ylim(bottom=0)
        ax.set_title(f"{elem}-Byte-Elemente")
        ax.set_xlabel("Anzahl Elemente n")
        ax.set_ylabel("Zeit pro Schlüssel [ns]")
    finish(fig, axes, f"Messreihenvergleich · M = {byte_label(memory)}, B = {byte_label(block)}")
    target = RESULTS / "vergleich"
    target.mkdir(exist_ok=True)
    for extension in ("png", "pdf"):
        fig.savefig(target / f"messreihenvergleich.{extension}", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="*", type=Path, help="Ergebnisordner; Standard: neueste Messreihe")
    parser.add_argument("--all", action="store_true", help="Alle Ergebnisordner auswerten")
    parser.add_argument("--M", type=int, default=256 * 1024, help="Festes M für B-Einfluss und Referenz [Byte]")
    parser.add_argument("--B", type=int, default=4096, help="Festes B für M-Einfluss und Referenz [Byte]")
    args = parser.parse_args()
    folders = []
    for path in args.folders:
        if not path.is_absolute() and not path.is_dir():
            path = HERE / path if path.parts[:1] == ("results",) else RESULTS / path
        folders.append(path.resolve())
    if not folders:
        folders = sorted(path.parent for path in RESULTS.glob("*/summary.csv"))
        if folders and not args.all:
            folders = [max(folders, key=lambda p: (p / "summary.csv").stat().st_mtime)]
    if not folders:
        raise ValueError(f"Keine Messungen unter {RESULTS} gefunden")
    plt.rcParams.update({"font.size": 10, "pdf.fonttype": 42, "axes.formatter.useoffset": False})
    runs = [load_run(folder) for folder in folders]
    for run in runs:
        if not select(run.external, B_bytes=args.B) or not select(run.external, M_bytes=args.M):
            raise ValueError(f"{run.folder.name}: keine M/B-Reihe für --M {args.M}, --B {args.B}")
        target = run.folder / "diagramme"
        target.mkdir(exist_ok=True)
        plots = [
            ("laufzeit", lambda: plot_runtime(run, args.B, "median_seconds")),
            ("zeit_pro_schluessel", lambda: plot_runtime(run, args.B, "median_ns_per_key")),
            ("einfluss_M", lambda: plot_parameter(run, "M", args.M, args.B)),
            ("einfluss_B", lambda: plot_parameter(run, "B", args.M, args.B)),
            ("cache_vergleich", lambda: plot_cache(run, args.M, args.B)),
        ]
        with PdfPages(target / "diagramme.pdf") as pdf:
            for name, build in plots:
                fig = build()
                fig.savefig(target / f"{name}.png", dpi=180)
                fig.savefig(target / f"{name}.pdf")
                pdf.savefig(fig)
                plt.close(fig)
        write_report(run, target, args.M, args.B)
        print(f"{run.folder.name}: {len(plots)} Diagramme als PNG/PDF, diagramme.pdf, auswertung.md")
        print(f"  {target}")
    if len(runs) > 1:
        compare_runs(runs, args.M, args.B)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"Fehler: {error}")
