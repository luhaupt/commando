#!/usr/bin/env python3
"""Den genetischen Algorithmus auf allen Advanced-Instanzen benchmarken.

Start (5 Sekunden Berechnungsbudget je Algorithmus und Instanz):
    .venv/bin/python benchmark_advanced.py

Kurzer Probelauf:
    .venv/bin/python benchmark_advanced.py --time-limit 1 --limit 2

Eine bestimmte Instanz:
    .venv/bin/python benchmark_advanced.py --pattern 'maze_n20000_s11_k660.txt'

Optional die bisherigen drei Verfahren vergleichen:
    .venv/bin/python benchmark_advanced.py --algorithms grow ils grasp --output project/results/advanced_comparison

Optional alle vier Verfahren vergleichen:
    .venv/bin/python benchmark_advanced.py --algorithms grow ils grasp genetic --output project/results/advanced_comparison_all

Ergebnisse: project/results/advanced_genetic/
    ergebnisse.csv   Abdeckung, Stationszahl, Laufzeiten und Prüfstatus
    vergleich.csv    ausgewählte Verfahren nebeneinander, Differenzen und Gewinner
    solutions/      vollständige, mit -eval geprüfte Lösungen
    visualizations/ Lösungsbilder (standardmäßig PDF, alle Knoten und Kanten)
    records/        einzelne Messdatensätze zum Fortsetzen
    logs/           genaue Befehle und Programmausgaben

Gültige, unveränderte Ergebnisse werden automatisch wiederverwendet. Mit --rerun
neu berechnen. Fehlende Bilder werden nachgeholt. Die Löser und die Bilderstellung
laufen sequentiell, ohne konkurrierende Benchmark-Prozesse.

Das Budget zählt Vorberechnung und Suche, ohne Datei-I/O und Visualisierung.
Alle Löser stoppen an sicheren Stellen; eine laufende Operation kann das Budget
überschreiten. Überschreitungen werden gespeichert. Ein zusätzlicher Wächter
beendet einen Prozess nach Budget + --grace-seconds (einschließlich Datei-I/O).
Ein solcher Abbruch zählt als Fehler, niemals als Lösung mit Abdeckung null.
Die Vollabdeckung in Prozent ist keine Gütegarantie relativ zum Optimum.
"""

import argparse
import csv
import hashlib
import itertools
import json
import math
import os
import shlex
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_INSTANCES = ROOT / "project/instances/advanced"
DEFAULT_OUTPUT = ROOT / "project/results/advanced_genetic"
DEFAULT_ALGORITHMS = ("genetic",)
ALGORITHMS = ("grow", "ils", "grasp")
SUPPORTED_ALGORITHMS = (*ALGORITHMS, "genetic")
FIELDS = [
    "instance", "family", "algorithm", "n", "m", "k", "seed", "time_limit_seconds",
    "status", "valid", "covered", "coverage_percent", "uncovered", "selected_stations",
    "solver_seconds", "process_seconds", "evaluation_seconds", "overrun_seconds",
    "visualization_status", "visualization_seconds", "visualization_error", "solution_file", "visualization_file",
    "log_file", "error",
]
def comparison_fields(algorithms):
    return [
        "instance", "n", "m", "k",
        *[algorithm + "_" + suffix for algorithm in algorithms
          for suffix in ("status", "covered", "coverage_percent", "seconds")],
        *[second + "_minus_" + first + "_" + suffix
          for first, second in itertools.combinations(algorithms, 2)
          for suffix in ("nodes", "percentage_points")],
        "winner",
    ]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def write_csv(path, fields, rows):
    temporary = path.with_suffix(".csv.tmp")
    with temporary.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def write_tables(output, records, algorithms=ALGORITHMS):
    rows = sorted(records.values(), key=lambda row: (row["n"], row["instance"], row["algorithm"]))
    write_csv(output / "ergebnisse.csv", FIELDS, rows)
    pairs = {}
    for row in rows:
        pairs.setdefault(row["instance"], {})[row["algorithm"]] = row
    comparisons = []
    for name, pair in pairs.items():
        sample = next(iter(pair.values()))
        comparison = {key: sample[key] for key in ("n", "m", "k")}
        comparison["instance"] = name
        for algorithm in algorithms:
            row = pair.get(algorithm, {})
            comparison[algorithm + "_status"] = row.get("status", "pending")
            for source, suffix in [("covered", "covered"), ("coverage_percent", "coverage_percent"),
                                   ("solver_seconds", "seconds")]:
                comparison[algorithm + "_" + suffix] = row.get(source, "")
        def signature(row):
            return row["time_limit_seconds"], row["binary_sha256"], row["input_sha256"]

        for first, second in itertools.combinations(algorithms, 2):
            left, right = pair.get(first, {}), pair.get(second, {})
            if left.get("valid") and right.get("valid") and signature(left) == signature(right):
                delta = right["covered"] - left["covered"]
                comparison[second + "_minus_" + first + "_nodes"] = delta
                comparison[second + "_minus_" + first + "_percentage_points"] = 100 * delta / sample["n"]
        if all(pair.get(algorithm, {}).get("valid") for algorithm in algorithms):
            if len({signature(pair[algorithm]) for algorithm in algorithms}) == 1:
                best = max(pair[algorithm]["covered"] for algorithm in algorithms)
                winners = [algorithm for algorithm in algorithms if pair[algorithm]["covered"] == best]
                comparison["winner"] = "tie" if len(winners) > 1 and len(winners) == len(algorithms) else "+".join(winners)
            else:
                comparison["winner"] = "incompatible_runs"
        comparisons.append(comparison)
    write_csv(output / "vergleich.csv", comparison_fields(algorithms), comparisons)


def instance_size(path):
    with path.open(encoding="utf-8") as stream:
        stream.readline()
        n, m, k = map(int, stream.readline().split())
    return n, m, k


def selected_count(path, n, m):
    with path.open(encoding="utf-8") as stream:
        for _ in range(m + 3):
            stream.readline()
        flags = stream.read().split()
    if len(flags) != n or any(flag not in {"0", "1"} for flag in flags):
        raise ValueError("Ungültige Lösungszeile")
    return flags.count("1")


def solve(path, relative, algorithm, args, binary_hash):
    n, m, k = instance_size(path)
    solution = args.output / "solutions" / algorithm / relative
    temporary = solution.with_suffix(".part")
    log = args.output / "logs" / algorithm / relative.with_suffix(".log")
    solution.parent.mkdir(parents=True, exist_ok=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    command = [str(ROOT / "commando"), "-in", str(path), "-out", str(temporary),
               "-algo", algorithm, "-time", str(args.time_limit)]
    if algorithm != "grow":
        command += ["-seed", str(args.seed)]
    row = dict(instance=relative.as_posix(), family=relative.parts[0] if len(relative.parts) > 1 else "",
               algorithm=algorithm, n=n, m=m, k=k, seed=args.seed if algorithm != "grow" else "",
               time_limit_seconds=args.time_limit, binary_sha256=binary_hash,
               input_sha256=sha256(path), status="error", valid=False,
               visualization_status="pending", solution_file=str(solution), log_file=str(log),
               created_at=datetime.now().astimezone().isoformat(), command=command, error="")
    messages = ["$ " + shlex.join(command)]
    started = time.perf_counter()
    try:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                timeout=args.time_limit + args.grace_seconds)
        row["process_seconds"] = time.perf_counter() - started
        messages.extend([result.stdout, result.stderr])
        result.check_returncode()
        score_text, seconds_text = result.stdout.split()
        score, seconds = int(score_text), float(seconds_text)
        if not 0 <= score <= n or not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Ungültige Abdeckung oder Laufzeit in der Löserausgabe")
        evaluation_start = time.perf_counter()
        evaluation = subprocess.run([str(ROOT / "commando"), "-eval", str(temporary)],
                                    cwd=ROOT, capture_output=True, text=True,
                                    timeout=args.grace_seconds)
        row["evaluation_seconds"] = time.perf_counter() - evaluation_start
        messages.extend(["-eval:", evaluation.stdout, evaluation.stderr])
        evaluation.check_returncode()
        if int(evaluation.stdout.strip()) != score:
            raise ValueError("Abdeckung und -eval stimmen nicht überein")
        stations = selected_count(temporary, n, m)
        if not 1 <= stations <= k:
            raise ValueError("Stationsbudget überschritten oder keine Station gewählt")
        temporary.replace(solution)
        row.update(status="ok", valid=True, covered=score, coverage_percent=100 * score / n,
                   uncovered=n - score, selected_stations=stations, solver_seconds=seconds,
                   overrun_seconds=max(0.0, seconds - args.time_limit),
                   solution_sha256=sha256(solution))
    except subprocess.TimeoutExpired as error:
        row["status"] = "timeout"
        row["error"] = f"Zeitüberschreitung beim Prozess: {shlex.join(map(str, error.cmd))}"
        row.setdefault("process_seconds", time.perf_counter() - started)
        for value in (error.stdout, error.stderr):
            if value:
                messages.append(value.decode(errors="replace") if isinstance(value, bytes) else value)
    except (subprocess.CalledProcessError, ValueError, OSError) as error:
        row["error"] = str(error)
        row.setdefault("process_seconds", time.perf_counter() - started)
    finally:
        temporary.unlink(missing_ok=True)
        log.write_text("\n".join(messages) + "\n" + row["error"] + "\n", encoding="utf-8")
    return row


def make_visualization(row, args):
    if not row["valid"]:
        row["visualization_status"] = "skipped_invalid"
        return
    relative = Path(row["instance"])
    destination = args.output / "visualizations" / row["algorithm"] / relative.with_suffix("." + args.format)
    visualizer_hash = sha256(ROOT / "visualize_instances.py")
    if (row.get("visualization_status") == "ok" and row.get("visualization_file") == str(destination)
            and row.get("visualizer_sha256") == visualizer_hash and destination.is_file()):
        return
    row["visualization_file"] = str(destination)
    command = [sys.executable, str(ROOT / "visualize_instances.py"), row["solution_file"],
               "--show-solution", "-o", str(destination)]
    started = time.perf_counter()
    try:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                timeout=args.visualization_timeout)
        with Path(row["log_file"]).open("a", encoding="utf-8") as stream:
            stream.write("\n$ " + shlex.join(command) + "\n" + result.stdout + result.stderr)
        result.check_returncode()
        if not destination.is_file():
            raise ValueError("Visualisierung wurde nicht erzeugt")
        row["visualization_status"] = "ok"
        row["visualizer_sha256"] = visualizer_hash
        row.pop("visualization_error", None)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError, OSError) as error:
        row["visualization_status"] = "error"
        row["visualization_error"] = str(error)
        print(f"  Bild fehlgeschlagen: {error}", flush=True)
    finally:
        row["visualization_seconds"] = time.perf_counter() - started


def reusable(row, path, args, binary_hash):
    if not row or args.rerun or not row.get("valid") or row.get("status") != "ok":
        return False
    solution = Path(row["solution_file"])
    return (row.get("time_limit_seconds") == args.time_limit
            and row.get("binary_sha256") == binary_hash
            and row.get("input_sha256") == sha256(path)
            and (row["algorithm"] == "grow" or row.get("seed") == args.seed)
            and solution.is_file() and row.get("solution_sha256") == sha256(solution))


def positive_int(value):
    number = int(value)
    if not 1 <= number <= 2147483647:
        raise argparse.ArgumentTypeError("Erwartet wird eine positive ganze Zahl bis 2147483647")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--instances", type=Path, default=DEFAULT_INSTANCES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--time-limit", type=positive_int, default=5, help="Sekunden je Löser und Instanz (5)")
    parser.add_argument("--seed", type=int, default=42, help="Zufallsseed für die randomisierten Verfahren (42)")
    parser.add_argument("--algorithms", nargs="+", choices=SUPPORTED_ALGORITHMS, default=DEFAULT_ALGORITHMS,
                        help="Verfahren auswählen (Standard: nur genetic)")
    parser.add_argument("--pattern", default="*.txt", help="Dateimuster für die rekursive Instanzauswahl")
    parser.add_argument("--limit", type=positive_int, help="Nur die ersten N Instanzen nach aufsteigender Größe")
    parser.add_argument("--format", choices=("pdf", "png"), default="pdf")
    parser.add_argument("--grace-seconds", type=positive_int, default=30,
                        help="Zusätzliche Prozessfrist für Datei-I/O und letzte Operation (30 Sekunden)")
    parser.add_argument("--visualization-timeout", type=positive_int, default=600)
    parser.add_argument("--rerun", action="store_true", help="Auch passende, fertige Ergebnisse neu berechnen")
    args = parser.parse_args()
    args.algorithms = tuple(dict.fromkeys(args.algorithms))
    if not 0 <= args.seed <= 4294967295:
        parser.error("--seed muss zwischen 0 und 4294967295 liegen")
    args.instances = args.instances.resolve()
    args.output = args.output.resolve()
    if not args.instances.is_dir():
        parser.error(f"Instanzenordner fehlt: {args.instances}")
    if args.output == args.instances or args.output.is_relative_to(args.instances):
        parser.error("Ausgaben müssen außerhalb des Instanzenordners liegen")
    paths = sorted((p for p in args.instances.rglob(args.pattern) if p.is_file() and p.suffix == ".txt"),
                   key=lambda p: (instance_size(p)[0], p.as_posix()))
    if args.limit:
        paths = paths[:args.limit]
    if not paths:
        parser.error("Keine passenden TXT-Instanzen gefunden")
    # Bibliotheken vor dem langen Benchmark prüfen, ohne die Löserzeit zu beeinflussen.
    os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "commando-matplotlib"))
    try:
        import matplotlib, networkx, numpy, scipy  # noqa: F401
    except ImportError as error:
        parser.error(f"Visualisierungsbibliothek fehlt ({error}). Bitte mit .venv/bin/python starten.")
    subprocess.run(["make"], cwd=ROOT, check=True)
    binary_hash = sha256(ROOT / "commando")
    args.output.mkdir(parents=True, exist_ok=True)
    records = {}
    for path in (args.output / "records").rglob("*.json"):
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
            records[(row["instance"], row["algorithm"])] = row
        except (ValueError, KeyError) as error:
            parser.error(f"Messdatensatz unlesbar: {path}: {error}")
    print(f"{len(paths)} Instanzen × {len(args.algorithms)} Algorithmen, je {args.time_limit} s Suchbudget.", flush=True)
    print(f"Budgetsumme: {len(paths) * len(args.algorithms) * args.time_limit / 3600:.2f} Stunden; "
          "Datei-I/O, Prüfungen und Bilder zusätzlich. Fertige Läufe werden fortgesetzt.", flush=True)
    selected_records = []
    for index, path in enumerate(paths):
        relative = path.relative_to(args.instances)
        print(f"[{index + 1}/{len(paths)}] {relative}", flush=True)
        # Reihenfolge rotieren; alle Löser messen, bevor die Bilderstellung beginnt.
        offset = index % len(args.algorithms)
        algorithms = args.algorithms[offset:] + args.algorithms[:offset]
        pair = []
        for algorithm in algorithms:
            key = (relative.as_posix(), algorithm)
            row = records.get(key)
            checkpoint = args.output / "records" / algorithm / relative.with_suffix(".json")
            if reusable(row, path, args, binary_hash):
                print(f"  {algorithm}: vorhandene Messung übernommen", flush=True)
            else:
                row = solve(path, relative, algorithm, args, binary_hash)
                records[key] = row
                atomic_json(checkpoint, row)
                write_tables(args.output, records, args.algorithms)
                if row["valid"]:
                    print(f"  {algorithm}: {row['covered']}/{row['n']} ({row['coverage_percent']:.2f} %), "
                          f"{row['selected_stations']}/{row['k']} Stationen, "
                          f"{row['solver_seconds']:.6f} s", flush=True)
                else:
                    print(f"  {algorithm}: {row['status']}: {row['error']}", flush=True)
            pair.append((row, checkpoint))
            selected_records.append(row)
        for row, checkpoint in pair:
            make_visualization(row, args)
            atomic_json(checkpoint, row)
            write_tables(args.output, records, args.algorithms)
    failed = sum(not row["valid"] or row["visualization_status"] != "ok" for row in selected_records)
    print(f"Fertig: {len(selected_records) - failed}/{len(selected_records)} Läufe mit geprüfter Lösung und Bild.", flush=True)
    print(f"Messdaten: {args.output / 'ergebnisse.csv'}\nVergleich: {args.output / 'vergleich.csv'}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nAbgebrochen. Bereits gespeicherte Ergebnisse bleiben zum Fortsetzen erhalten.", file=sys.stderr)
        raise SystemExit(130)
