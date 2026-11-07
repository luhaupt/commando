#!/usr/bin/env python3
"""Externen MergeSort kompilieren und auf macOS/Linux messen (Python 3.9+)."""

import argparse
import csv
import io
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
MIB = 1024**2

# Messparameter: alle 14 Zweierpotenzen von 2^12 bis einschliesslich 2^25.
EXPONENTS = range(12, 26)
ELEMENTS = [4, 64]
M_VALUES = [k * 1024 for k in [16, 64, 256, 1024, 4096, 16384, 65536]]
B_VALUES = [64, 256, 1024, 4096, 16384, 65536]
REPEATS = 5
WARMUPS = 1
SEED = 1729


def capture(command):
    """Verfuegbare Systeminformationen lesen; fehlende Angaben bleiben leer."""
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def hardware():
    info = {"os": platform.platform(), "architecture": platform.machine(),
            "logical_cpus": os.cpu_count()}
    if sys.platform == "darwin":
        keys = ["machdep.cpu.brand_string", "hw.model", "hw.memsize", "hw.cachelinesize",
                "hw.l1dcachesize", "hw.l1icachesize", "hw.l2cachesize", "hw.l3cachesize"]
        for level in range(2):
            keys += [f"hw.perflevel{level}.{field}" for field in
                     ("name", "physicalcpu", "l1dcachesize", "l1icachesize",
                      "l2cachesize", "cpusperl2")]
        info["cpu_and_caches"] = capture(["sysctl", *keys])
        info["ram_bytes"] = int(capture(["sysctl", "-n", "hw.memsize"]) or 0)
    elif sys.platform.startswith("linux"):
        info["cpu_and_caches"] = capture(["lscpu"])
        try:
            info["ram_bytes"] = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        except (ValueError, OSError):
            pass
        caches = []
        for index in sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cache/index*")):
            try:
                entry = {key: (index / key).read_text().strip() for key in
                         ("level", "type", "size", "coherency_line_size", "shared_cpu_list")}
                if entry not in caches:
                    caches.append(entry)
            except OSError:
                continue
        info["caches"] = caches
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True,
                        help="Neuer Messordner unter Aufgaben/1.4/results")
    output = parser.parse_args().output
    if not output.is_absolute():
        # Sowohl 'messung2' als auch 'results/messung2' landen im selben Ordner.
        if output.parts[:1] == ("results",):
            output = Path(*output.parts[1:])
        output = HERE / "results" / output
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)

    # M variieren bei B = 4096; B variieren bei M = 256 KiB.
    # Das Set entfernt die gemeinsame Kombination der beiden Reihen.
    pairs = sorted({(m, 4096) for m in M_VALUES} | {(256 * 1024, b) for b in B_VALUES})
    cases = [(e, elem, m, b) for e in EXPONENTS for elem in ELEMENTS for m, b in pairs]
    host = hardware()
    ram_bytes = host.get("ram_bytes") or 2 * 1024 * MIB
    budget = ram_bytes // 4
    compiler = os.environ.get("CXX", "c++")
    binary = output / "prog"
    build = [compiler, "-std=c++17", "-O3", "-Wall", "-Wextra", "-Wpedantic",
             str(HERE / "main.cpp"), str(HERE / "extern_mergesort.cpp"), "-o", str(binary)]
    metadata = {
        "hardware": host, "compiler_version": capture([compiler, "--version"]),
        "build_command": build, "exponents": list(EXPONENTS), "element_bytes": ELEMENTS,
        "M_B_pairs": pairs, "repeats": REPEATS, "warmups": WARMUPS, "seed": SEED,
        "memory_budget_bytes": budget, "completed_cases": 0, "skipped_cases": 0,
        "status": "running",
    }
    metadata_path = output / "metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n")
    print(f"Ergebnisse: {output}\n{len(cases)} Kombinationen, je {REPEATS} Messungen "
          f"und {WARMUPS} Warmup. Speicherbudget: {budget / MIB:.0f} MiB.", flush=True)

    try:
        subprocess.run(build, check=True)
        with (output / "raw.csv").open("w", newline="") as raw, \
                (output / "summary.csv").open("w", newline="") as sums, \
                (output / "skipped.csv").open("w", newline="") as skipped:
            raw_writer = None
            summary_writer = csv.DictWriter(sums, fieldnames=[
                "n", "element_bytes", "data_bytes", "M_bytes", "B_bytes", "repeats",
                "median_seconds", "min_seconds", "max_seconds", "median_ns_per_key",
                "reads", "writes", "merge_levels",
            ])
            summary_writer.writeheader()
            skipped_writer = csv.writer(skipped)
            skipped_writer.writerow(["n", "element_bytes", "M_bytes", "B_bytes", "reason"])
            for index, (exponent, elem, memory, block) in enumerate(cases, 1):
                n = 1 << exponent
                print(f"[{index}/{len(cases)}] n=2^{exponent}, Element={elem} B, "
                      f"M={memory}, B={block}", flush=True)
                # Eingabe, Hilfsarray und Reserve fuer Puffer und Verwaltungsdaten.
                if 3 * n * elem + memory > budget:
                    skipped_writer.writerow([n, elem, memory, block, "Speicherbudget ueberschritten"])
                    skipped.flush()
                    metadata["skipped_cases"] += 1
                    print("  uebersprungen (Speicherbudget)", flush=True)
                    continue
                command = [str(binary), "--n", str(exponent), "--elem", str(elem),
                           "--M", str(memory), "--B", str(block), "--repeat", str(REPEATS),
                           "--warmup", str(WARMUPS), "--seed", str(SEED), "--csv"]
                result = subprocess.run(command, capture_output=True, text=True)
                if result.returncode:
                    raise RuntimeError(f"Messung fehlgeschlagen: {result.stderr.strip()}\n{result.stdout}")
                rows = list(csv.DictReader(io.StringIO(result.stdout)))
                if len(rows) != REPEATS or any(row["ok"] != "1" for row in rows):
                    raise RuntimeError("Unvollstaendige Messung oder fehlgeschlagene Sortierpruefung")
                if raw_writer is None:
                    raw_writer = csv.DictWriter(raw, fieldnames=list(rows[0]))
                    raw_writer.writeheader()
                raw_writer.writerows(rows)
                times = [float(row["seconds"]) for row in rows]
                median = statistics.median(times)
                summary_writer.writerow({
                    "n": n, "element_bytes": elem, "data_bytes": n * elem,
                    "M_bytes": memory, "B_bytes": block, "repeats": REPEATS,
                    "median_seconds": median, "min_seconds": min(times), "max_seconds": max(times),
                    "median_ns_per_key": median * 1e9 / n,
                    **{key: rows[0][key] for key in ("reads", "writes", "merge_levels")},
                })
                raw.flush()
                sums.flush()
                metadata["completed_cases"] += 1
                print(f"  Median: {median:.6f} s, {median * 1e9 / n:.2f} ns/Schluessel", flush=True)
        metadata["status"] = "complete"
    except KeyboardInterrupt:
        metadata["status"] = "interrupted"
        raise
    except Exception:
        metadata["status"] = "failed"
        raise
    finally:
        metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n")
    print(f"Fertig: {output / 'summary.csv'}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAbgebrochen; abgeschlossene Messungen bleiben gespeichert.", file=sys.stderr)
        sys.exit(130)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        sys.exit(1)
