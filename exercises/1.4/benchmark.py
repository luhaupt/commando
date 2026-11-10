#!/usr/bin/env python3
"""Externen MergeSort kompilieren und auf macOS, Linux und Windows messen (Python 3.9+)."""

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
# Ein Anfangslauf fasst hoechstens M/2 Bytes. Die groesste Instanz ist
# n = 2^25 mit 64-Byte-Elementen, also 2 GiB. M = 4 GiB legt jede Instanz
# in genau einen Lauf, ohne Mischstufe: der interne Vergleich.
INTERNAL_M = 2 * (1 << (EXPONENTS.stop - 1)) * max(ELEMENTS)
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
    # Zusaetzlich der interne Mergesort: M = 4 GiB, B = 4096.
    pairs = sorted({(m, 4096) for m in M_VALUES} | {(256 * 1024, b) for b in B_VALUES}
                   | {(INTERNAL_M, 4096)})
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
        "M_B_pairs": pairs, "internal_M_bytes": INTERNAL_M,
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
                # Passt die Folge in einen Lauf, werden keine M-Puffer angelegt.
                # M zaehlt dann nicht, sonst entfaellt der interne Vergleich
                # bei den grossen Instanzen, obwohl nur die zwei Arrays liegen.
                reserve = 0 if memory // 2 >= n * elem else memory
                if 3 * n * elem + reserve > budget:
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
