#!/usr/bin/env python3
"""Alle Instanzen messen und das Diagramm laufzeiten.jpg aktualisieren."""

import argparse
import csv
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[2]
RESULTS = PROJECT / 'project/results'


def solve(path, output):
    result = subprocess.run(
        [str(PROJECT / 'commando'), '-in', str(path), '-out', str(output)],
        cwd=PROJECT, check=True, capture_output=True, text=True,
    )
    # Das C++-Programm misst nur die Berechnung, ohne Laden und Schreiben.
    score, seconds = result.stdout.strip().split('\t')
    if int(score) < 0:
        raise ValueError(f'Keine gültige Lösung: {path}')
    return int(score), float(seconds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeats', type=int, default=100, help='Messungen pro Instanz')
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('--repeats muss mindestens 1 sein')

    subprocess.run(['make'], cwd=PROJECT, check=True)
    paths = list((PROJECT / 'project/instances').rglob('*.txt'))
    paths.sort(key=lambda p: (int(p.read_text().splitlines()[1].split()[0]), p.name))
    rows, samples = [], []

    with tempfile.TemporaryDirectory(prefix='commando-laufzeit-') as folder:
        output = Path(folder) / 'solution.txt'
        for path in paths:
            n, m, k = map(int, path.read_text().splitlines()[1].split())
            # Fünf Probeläufe vor den eigentlichen Messungen.
            for _ in range(5):
                expected_score, _ = solve(path, output)

            times = []
            for run in range(1, args.repeats + 1):
                score, seconds = solve(path, output)
                if score != expected_score:
                    raise ValueError(f'Abdeckung hat sich geändert: {path}')
                times.append(seconds)
                samples.append([path.relative_to(PROJECT), run, score, f'{seconds:.9f}'])

            # Die zuletzt erzeugte Lösung zusätzlich mit -eval prüfen.
            checked = subprocess.run(
                [str(PROJECT / 'commando'), '-eval', str(output)],
                cwd=PROJECT, check=True, capture_output=True, text=True,
            )
            if int(checked.stdout.strip()) != expected_score:
                raise ValueError(f'Lösungsprüfung fehlgeschlagen: {path}')

            median = statistics.median(times)
            rows.append([path.relative_to(PROJECT), n, m, k, 42, args.repeats, expected_score,
                         f'{median:.9f}', f'{statistics.mean(times):.9f}',
                         f'{min(times):.9f}', f'{max(times):.9f}', f'{median * 1_000_000:.4f}'])
            print(f'{path.name}: Median {median * 1_000_000:.3f} µs', flush=True)

    # Alte Lösungen und Bilder bleiben erhalten.
    data = RESULTS / 'messdaten'
    data.mkdir(exist_ok=True)
    with (data / 'laufzeiten.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['instance', 'n', 'm', 'k', 'seed', 'runs', 'covered',
                         'median_seconds', 'mean_seconds', 'min_seconds', 'max_seconds',
                         'median_microseconds'])
        writer.writerows(rows)
    with (data / 'einzelmessungen.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['instance', 'run', 'covered', 'runtime_seconds'])
        writer.writerows(samples)
    print(f'{len(rows)} Instanzen gemessen; Messdaten unter {data}')
    subprocess.run([sys.executable, str(RESULTS / 'plot_runtime.py')], check=True)


if __name__ == '__main__':
    main()
