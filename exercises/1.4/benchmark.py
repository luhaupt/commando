#!/usr/bin/env python3
"""Externen und klassischen Zweiwege-MergeSort messen (Python 3.9+, 64-Bit-C++).

summary.csv/raw.csv: externe Variante mit unterschiedlichen M/B-Werten.
internal_summary.csv/internal_raw.csv: Zweiwege-Mergesort ohne M/B-Parameter.
"""

import argparse
from contextlib import ExitStack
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
M_VALUES = [k * 1024 for k in [16, 64, 256, 1024, 4096, 16384, 65536]] + [
    m * MIB for m in [128, 256, 512, 1024, 2048, 4096, 8192]
]
B_VALUES = [64, 256, 1024, 4096, 16384, 65536]
# Ab M >= 2 * Datenmenge entfaellt bei der externen Variante das Mergen.
# Das bleibt ein std::sort-Fall; der echte interne Mergesort wird separat gemessen.
REPEATS = 5
WARMUPS = 1
SEED = 1729


def estimated_memory_bytes(n, elem, algorithm, memory, block):
    """Konservative Reserve fuer Arrays, tatsaechliche Puffer und Verwaltungsdaten.

    M ist eine Obergrenze und wird nicht pauschal allokiert. Drei Datenarrays
    decken Eingabe, Hilfsarray und Reserve (u.a. kleine Referenzeingaben) ab.
    """
    arrays = 3 * n * elem
    if algorithm == "internal":
        return arrays
    per_chunk = (memory // 2) // elem
    runs = (n + per_chunk - 1) // per_chunk
    if runs <= 1:
        return arrays + 64
    count = min(memory // (2 * block), runs)
    # Eingabepuffer, Ausgabepuffer, Heap/Buffer-Objekte und Run-Verzeichnisse.
    return arrays + count * (block + 256) + block + runs * 64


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
    elif sys.platform == "win32":
        info.update(windows_details())
    return info


def windows_details():
    """RAM ueber die Windows-API. Caches zaehlen fuer einen Thread: L1 und L2 pro Kern, L3 gemeinsam."""
    import ctypes

    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = MemoryStatus()
    status.dwLength = ctypes.sizeof(status)
    ram_bytes = 0
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        ram_bytes = int(status.ullTotalPhys)
    text = capture([
        "powershell", "-NoProfile", "-Command",
        "$cpu = Get-CimInstance Win32_Processor; "
        "'cpu: ' + ($cpu.Name -join ' | '); "
        "'cores: ' + (($cpu | Measure-Object NumberOfCores -Sum).Sum); "
        "Get-CimInstance Win32_CacheMemory | ForEach-Object { 'cache: ' + $_.Purpose + ' ' + $_.InstalledSize + ' KiB' }",
    ])
    cores = 1
    totals = {}
    for line in text.splitlines():
        if line.startswith("cores:"):
            cores = max(1, int(line.split(":", 1)[1].strip() or "1"))
        elif line.startswith("cache:"):
            level = line.split()[1]
            totals[level] = totals.get(level, 0) + int(line.split()[-2])
    caches = []
    per_core = {"L1": cores * 2, "L2": cores, "L3": 1}
    kinds = {"L1": ("1", "Data"), "L2": ("2", "Unified"), "L3": ("3", "Unified")}
    for level, (number, kind) in kinds.items():
        total_kib = totals.get(level)
        if not total_kib:
            continue
        size = total_kib * 1024 // per_core[level]
        if size % (1024 ** 2) == 0:
            label = f"{size // (1024 ** 2)} MiB"
        elif size % 1024 == 0:
            label = f"{size // 1024} KiB"
        else:
            label = f"{size} B"
        caches.append({"level": number, "type": kind, "size": label})
    return {"ram_bytes": ram_bytes, "cpu_and_caches": text, "caches": caches}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True,
                        help="Neuer Messordner unter exercises/1.4/results")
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
    # Pro Eingabegroesse und Elementtyp genau ein interner Vergleich, unabhaengig
    # von M/B. 0 markiert dort nicht anwendbare Parameter, nicht eine Cachegroesse.
    cases = [(algorithm, e, elem, m, b)
             for e in EXPONENTS for elem in ELEMENTS
             for algorithm, m, b in [("internal", 0, 0)] +
             [("external", m, b) for m, b in pairs]]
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
        "M_B_pairs": pairs,
        "algorithms": {
            "external": {"description": "k-way merge with std::sort initial runs",
                         "raw": "raw.csv", "summary": "summary.csv"},
            "internal": {"description": "bottom-up two-way mergesort, no M/B parameters",
                         "raw": "internal_raw.csv", "summary": "internal_summary.csv"},
        },
        "timing": "sort including auxiliary allocation; generation and validation excluded",
        "internal_io_counts": "not measured; reads/writes are empty, M/B/ways are 0",
        "repeats": REPEATS, "warmups": WARMUPS, "seed": SEED,
        "memory_budget_bytes": budget, "completed_cases": 0, "skipped_cases": 0,
        "status": "running",
    }
    metadata_path = output / "metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n")
    print(f"Ergebnisse: {output}\n{len(cases)} Kombinationen, je {REPEATS} Messungen "
          f"und {WARMUPS} Warmup. Speicherbudget: {budget / MIB:.0f} MiB.", flush=True)

    try:
        subprocess.run(build, check=True)
        with ExitStack() as stack:
            raw_files = {}
            summary_files = {}
            raw_writers = {}
            summary_writers = {}
            fields = [
                "n", "element_bytes", "data_bytes", "M_bytes", "B_bytes", "repeats",
                "median_seconds", "min_seconds", "max_seconds", "median_ns_per_key",
                "reads", "writes", "merge_levels",
            ]
            for algorithm, prefix in [("external", ""), ("internal", "internal_")]:
                raw_files[algorithm] = stack.enter_context(
                    (output / f"{prefix}raw.csv").open("w", newline=""))
                summary_files[algorithm] = stack.enter_context(
                    (output / f"{prefix}summary.csv").open("w", newline=""))
                summary_writers[algorithm] = csv.DictWriter(summary_files[algorithm], fieldnames=fields)
                summary_writers[algorithm].writeheader()
            skipped = stack.enter_context((output / "skipped.csv").open("w", newline=""))
            skipped_writer = csv.writer(skipped)
            skipped_writer.writerow(["algorithm", "n", "element_bytes", "M_bytes", "B_bytes", "reason"])
            for index, (algorithm, exponent, elem, memory, block) in enumerate(cases, 1):
                n = 1 << exponent
                print(f"[{index}/{len(cases)}] {algorithm}, n=2^{exponent}, Element={elem} B, "
                      f"M={memory}, B={block}", flush=True)
                if estimated_memory_bytes(n, elem, algorithm, memory, block) > budget:
                    skipped_writer.writerow([algorithm, n, elem, memory, block,
                                             "Speicherbudget ueberschritten"])
                    skipped.flush()
                    metadata["skipped_cases"] += 1
                    print("  uebersprungen (Speicherbudget)", flush=True)
                    continue
                command = [str(binary), "--n", str(exponent), "--elem", str(elem),
                           "--algorithm", algorithm, "--repeat", str(REPEATS),
                           "--warmup", str(WARMUPS), "--seed", str(SEED), "--csv"]
                if algorithm == "external":
                    command += ["--M", str(memory), "--B", str(block)]
                result = subprocess.run(command, capture_output=True, text=True)
                if result.returncode:
                    raise RuntimeError(f"Messung fehlgeschlagen: {result.stderr.strip()}\n{result.stdout}")
                rows = list(csv.DictReader(io.StringIO(result.stdout)))
                if len(rows) != REPEATS or any(
                        row["ok"] != "1" or row["algorithm"] != algorithm for row in rows):
                    raise RuntimeError("Unvollstaendige Messung oder fehlgeschlagene Sortierpruefung")
                if algorithm not in raw_writers:
                    raw_writers[algorithm] = csv.DictWriter(raw_files[algorithm], fieldnames=list(rows[0]))
                    raw_writers[algorithm].writeheader()
                raw_writers[algorithm].writerows(rows)
                times = [float(row["seconds"]) for row in rows]
                median = statistics.median(times)
                summary_writers[algorithm].writerow({
                    "n": n, "element_bytes": elem, "data_bytes": n * elem,
                    "M_bytes": memory, "B_bytes": block, "repeats": REPEATS,
                    "median_seconds": median, "min_seconds": min(times), "max_seconds": max(times),
                    "median_ns_per_key": median * 1e9 / n,
                    **{key: rows[0][key] for key in ("reads", "writes", "merge_levels")},
                })
                raw_files[algorithm].flush()
                summary_files[algorithm].flush()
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
    print(f"Fertig: {output / 'summary.csv'}\n"
          f"Interner Mergesort: {output / 'internal_summary.csv'}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nAbgebrochen; abgeschlossene Messungen bleiben gespeichert.", file=sys.stderr)
        sys.exit(130)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"Fehler: {error}", file=sys.stderr)
        sys.exit(1)
