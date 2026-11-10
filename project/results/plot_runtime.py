#!/usr/bin/env python3
"""Die vorhandenen Laufzeiten als Balkendiagramm zeichnen."""

import csv
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch


ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[1]
TYPES = {
    'Geometrischer Graph': ('Typ1', '#4c78a8'),
    'Cluster': ('Typ2', '#8064a2'),
    'Gitter': ('Typ3', '#d3a52f'),
    'Industrieanlage': ('Typ4', '#16856b'),
}


def main():
    rows, colors = [], []
    with (ROOT / 'messdaten/laufzeiten.csv').open(newline='', encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            description = (PROJECT / row['instance']).read_text().splitlines()[0]
            # Das separate Gadget bleibt außerhalb der Typen 1 bis 4.
            for prefix, (_, color) in TYPES.items():
                if description.startswith(prefix):
                    rows.append(row)
                    colors.append(color)
                    break

    values = [float(row['median_microseconds']) for row in rows]
    fig, ax = plt.subplots(figsize=(12, max(9, len(rows) * 0.34 + 0.9)))
    ax.barh(range(len(rows)), values, color=colors)
    ax.set_yticks(range(len(rows)), [Path(row['instance']).stem for row in rows], fontsize=10)
    ax.invert_yaxis()
    ax.set_xlim(0, max(values) * 1.17)
    runs = rows[0]['runs']
    ax.set_xlabel(f'Laufzeit in Mikrosekunden (µs) – Median aus {runs} Durchläufen', fontsize=11)
    ax.set_title('COMMANDO Phase 1 Laufzeiten', fontsize=16, pad=40)
    ax.xaxis.grid(True, alpha=0.2)
    ax.set_axisbelow(True)
    for spine in ('top', 'right', 'left'):
        ax.spines[spine].set_visible(False)
    for i, value in enumerate(values):
        ax.text(value + 0.08, i, f'{value:.3f}'.replace('.', ','), va='center', fontsize=9)
    ax.legend(handles=[Patch(facecolor=color, label=label) for label, color in TYPES.values()],
              loc='lower left', bbox_to_anchor=(0, 1.005), ncol=len(TYPES), frameon=False)
    fig.tight_layout()
    output = ROOT / 'laufzeiten.jpg'
    fig.savefig(output, dpi=160, facecolor='white')
    plt.close(fig)
    print(f'Diagramm mit {len(rows)} Instanzen gespeichert: {output}')


if __name__ == '__main__':
    main()
