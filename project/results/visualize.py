#!/usr/bin/env python3
"""COMMANDO-Instanzen und Lösungen als JPG darstellen.

Ohne Dateipfad werden die Ergebnisse aus summary.csv gezeichnet.
Eigene Dateien: python3 visualize.py instanz.txt [--output zielordner]
Benötigt networkx, matplotlib und scipy.
Einmalig: python3 -m venv .venv
Danach: .venv/bin/python -m pip install -r requirements.txt
Aufruf im Projekt: .venv/bin/python project/results/visualize.py loesung.txt
Nur Knoten und Kanten: zusätzlich --graph-only angeben.
"""

import argparse
import csv
import importlib.util
import random
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
from matplotlib.lines import Line2D
import networkx as nx


ROOT = Path(__file__).resolve().parent
RED = "#dc3545"
GREEN = "#16856b"
GRAY = "#c8cdd3"


def read_instance(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    n, m, k = map(int, lines[1].split())
    ranges = list(map(int, lines[2].split()))
    if len(ranges) != n or any(r < 1 for r in ranges):
        raise ValueError(f"Ungültige Reichweiten: {path}")
    graph = nx.Graph()
    graph.add_nodes_from(range(1, n + 1))
    graph.add_edges_from(tuple(map(int, line.split())) for line in lines[3:3 + m])

    # Ohne zusätzliche Zeile ist noch keine Lösung gespeichert.
    if len(lines) == 3 + m:
        return graph, ranges, None, set()
    if len(lines) != 4 + m:
        raise ValueError(f"Ungültige Lösungszeile: {path}")
    flags = list(map(int, lines[3 + m].split()))
    if len(flags) != n or any(flag not in (0, 1) for flag in flags):
        raise ValueError(f"Die Lösung muss aus {n} Nullen und Einsen bestehen: {path}")

    # Die Abdeckung aus den gewählten Knoten berechnen.
    selected = {v + 1 for v, flag in enumerate(flags) if flag == 1}
    covered = set()
    for v in selected:
        covered.update(nx.single_source_shortest_path_length(graph, v, cutoff=ranges[v - 1]))
    if not selected or len(selected) > k or not nx.is_connected(graph.subgraph(covered)):
        raise ValueError(f"Ungültige Lösung: {path}")
    return graph, ranges, selected, covered


def original_positions(graph, description):
    # Die Anordnung aus dem ursprünglichen Instanzgenerator rekonstruieren.
    if not description.startswith(('Gadget', 'Geometrischer Graph', 'Gitter', 'Cluster', 'Industrieanlage')):
        return None
    source = ROOT.parent.parent / ('generate_industry.py' if description.startswith('Industrieanlage')
                                 else 'generate_instances.py')
    spec = importlib.util.spec_from_file_location('instance_generator', source)
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    match = re.search(r'seed=(\d+)', description)
    seed = int(match.group(1)) if match else 1

    if description.startswith('Industrieanlage'):
        config = next((c for c in generator.CONFIGS if c[0] == len(graph) and c[-1] == seed), None)
        if config is None:
            return None
        original, positions, _, _ = generator.make_factory(config)
        # Nur die passende Originalinstanz erhält diese Anordnung.
        edges = {tuple(sorted((u + 1, v + 1))) for u, v in original.edges}
        if edges != {tuple(sorted(edge)) for edge in graph.edges}:
            return None
    elif description.startswith('Gadget'):
        _, positions, _ = generator.make_gadget()
    elif description.startswith('Geometrischer Graph'):
        _, positions, _ = generator.make_geometric(len(graph), None, seed)
    elif description.startswith('Gitter'):
        match = re.search(r'Gitter (\d+)x(\d+)', description)
        if not match:
            return None
        _, positions = generator.make_grid(int(match.group(1)), int(match.group(2)),
                                            river='mit Fluss' in description)
    else:
        match = re.search(r'gruppen=(\d+), brücke=(\d+)', description)
        if not match:
            return None
        _, positions, _ = generator.make_clusters(len(graph), int(match.group(1)),
                                                  int(match.group(2)), random.Random(seed))
    positions = {v + 1: xy for v, xy in positions.items()}
    return positions if set(positions) == set(graph) else None


def range_palette(values):
    # Die ursprünglichen Farben für Bilder ohne Lösung.
    if len(values) == 1:
        return {values[0]: '#4c78a8'}
    cmap = plt.get_cmap('viridis')
    return {r: cmap(i / (len(values) - 1)) for i, r in enumerate(values)}


def draw_network(ax, graph, positions, ranges, selected, covered):
    n = len(graph)
    if selected is None:
        values = sorted(set(ranges))
        palette = range_palette(values)
        colors = [palette[ranges[v - 1]] for v in graph]
        legend = [(palette[r], f'r = {r}') for r in values]
        legend_title = 'Reichweite'
    else:
        colors = [RED if v in selected else GREEN if v in covered else GRAY for v in graph]
        legend = [(RED, 'Gewählt'), (GREEN, 'Abgedeckt'), (GRAY, 'Nicht abgedeckt')]
        legend_title = 'Lösung'

    # Größe und Linien wie im Instanzgenerator.
    node_style = dict(node_size=620 if n <= 20 else 160 if n <= 80 else 36,
                      linewidths=0.6, edgecolors='#555555')
    nx.draw_networkx_edges(graph, positions, ax=ax, edge_color='#b5b5b5', width=1.1)
    if selected is None:
        nx.draw_networkx_nodes(graph, positions, ax=ax, node_color=colors,
                               **node_style)
    else:
        # Gewählte Knoten zuletzt zeichnen, damit sie auch in dichten Graphen sichtbar sind.
        for nodes, color in ((set(graph) - covered, GRAY), (covered - selected, GREEN), (selected, RED)):
            nx.draw_networkx_nodes(graph, positions, ax=ax, nodelist=sorted(nodes),
                                   node_color=color, **node_style)
    if n <= 25:
        # Oben steht die ID, darunter die Reichweite, wie bei den Instanzbildern.
        labels = {v: f'{v}\n{ranges[v - 1]}' for v in graph}
        # Auf dunklen Reichweitenfarben bleibt weiße Schrift besser lesbar.
        label_colors = {}
        for v, node_color in zip(graph, colors):
            brightness = sum(a * b for a, b in zip(to_rgb(node_color), (0.2126, 0.7152, 0.0722)))
            label_colors[v] = 'white' if selected is None and brightness < 0.3 else 'black'
        for font_color in ('black', 'white'):
            group = {v: label for v, label in labels.items() if label_colors[v] == font_color}
            if group:
                nx.draw_networkx_labels(graph, positions, group, ax=ax, font_size=7,
                                        font_color=font_color)
    ax.legend(handles=[
        Line2D([], [], marker='o', linestyle='none', markerfacecolor=color,
               markeredgecolor='#555555', color='none', markersize=9, label=label)
        for color, label in legend
    ], loc='center left', bbox_to_anchor=(1.02, 0.5), frameon=False,
       title=legend_title)
    # Gleicher Maßstab auf beiden Achsen, damit die Anordnung unverzerrt bleibt.
    ax.set_aspect('equal')
    ax.set_axis_off()


def visualize(path, output, layouts, row=None, graph_only=False, spring_layout=False):
    # Eingabebilder schützen: Nur innerhalb von project/results schreiben.
    output = output.resolve()
    if not output.is_relative_to(ROOT):
        raise ValueError('Der Ausgabeordner muss innerhalb von project/results liegen.')
    graph, ranges, selected, covered = read_instance(path)
    if row is not None and (selected is None or len(covered) != int(row['covered'])):
        raise ValueError(f'Abdeckung passt nicht zu summary.csv: {path}')
    with path.open(encoding='utf-8') as stream:
        description = stream.readline().strip()

    key = (len(graph), tuple(sorted(graph.edges())))
    positions = None if spring_layout else original_positions(graph, description)
    if positions is None:
        # Das Graphlayout mit Seed 42 bleibt wiederholbar.
        if key not in layouts:
            print(f'Layout: {path.parent.name}, {len(graph)} Knoten', flush=True)
            layouts[key] = nx.spring_layout(graph, seed=42, iterations=50, method='force')
        positions = layouts[key]

    fig, ax = plt.subplots(figsize=(11, 6))
    draw_network(ax, graph, positions, ranges, selected, covered)
    # Das Budget wie gewünscht nicht im Bild anzeigen.
    ax.set_title(re.sub(r',?\s*\bk\s*=\s*\d+', '', description))
    fig.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, facecolor='white', dpi=140, bbox_inches='tight')
    plt.close(fig)
    print(f'Bild: {output}', flush=True)
    return key


def overview(images):
    columns = 3 if len(images) > 8 else 2
    rows = (len(images) + columns) // columns
    pictures = [plt.imread(path) for path in images]
    ratios = [picture.shape[0] / picture.shape[1] for picture in pictures] + [0.5]
    # Auch die Zeilen der Übersicht an die tatsächlichen Bildhöhen anpassen.
    heights = [max(ratios[i:i + columns]) for i in range(0, len(ratios), columns)]
    fig, axes = plt.subplots(rows, columns, figsize=(8 * columns, 8 * sum(heights)),
                             gridspec_kw={'height_ratios': heights}, squeeze=False)
    for ax in axes.flat:
        ax.set_axis_off()
    for ax, picture in zip(axes.flat, pictures):
        ax.imshow(picture)
    axes.flat[len(images)].text(0.05, 0.95,
        "COMMANDO-Visualisierungen\n\n"
        "Je ein Bild pro Instanz oder Lösung.\n"
        "Rot: gewählter Knoten\n"
        "Grün: weitere abgedeckte Knoten\n"
        "Grau: nicht abgedeckte Knoten\n\n"
        "Bei kleinen Graphen: oben ID, unten Reichweite.\n\n"
        "Im Netzlayout ohne Lösung zeigen die Farben\n"
        "die Reichweiten.\n\n"
        "Details stehen in den einzelnen JPG-Dateien.",
        transform=axes.flat[len(images)].transAxes, fontsize=12, va="top", linespacing=1.4)
    fig.tight_layout()
    fig.savefig(ROOT / "overview.jpg", dpi=160, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, help="Instanz- oder Lösungsdateien")
    parser.add_argument("--output", type=Path, help="Zielordner für eigene Dateien")
    parser.add_argument("--overview", action="store_true", help="zusätzlich overview.jpg erzeugen")
    parser.add_argument("--graph-only", action="store_true", help="zusätzliche Graphbilder im Unterordner graphen speichern")
    parser.add_argument('--spring-layout', action='store_true', help='Graphknoten mit Seed 42 anordnen, statt die Raumpositionen zu verwenden')
    args = parser.parse_args()
    if args.spring_layout and not args.graph_only:
        parser.error('--spring-layout bitte zusammen mit --graph-only verwenden')
    layouts = {}
    examples = {}

    if args.files:
        for path in args.files:
            # Eigene Instanzen landen standardmäßig unter results/selbst_generiert.
            if args.output is not None:
                output = args.output / path.with_suffix(".jpg").name
            elif path.resolve().is_relative_to(ROOT):
                output = (path.parent / 'graphen' / path.with_suffix('.jpg').name
                          if args.graph_only else path.with_suffix('.jpg'))
            elif path.resolve().is_relative_to(ROOT.parent / 'instances'):
                relative = path.resolve().relative_to(ROOT.parent / 'instances')
                folder = ROOT / relative.parent / 'instanzen'
                output = (folder / 'graphen' if args.graph_only else folder) / path.with_suffix('.jpg').name
            else:
                folder = ROOT / 'selbst_generiert'
                output = (folder / 'graphen' if args.graph_only else folder) / path.with_suffix('.jpg').name
            key = visualize(path, output, layouts, graph_only=args.graph_only,
                            spring_layout=args.spring_layout)
            if key is not None:
                examples.setdefault(str(path.resolve()), output)
        if args.overview and examples:
            overview(list(examples.values()))
        return

    if args.output is not None:
        parser.error("--output bitte zusammen mit Dateipfaden verwenden")
    with (ROOT / "summary.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    rows.sort(key=lambda row: (Path(row["solution"]).name.split("_")[0], int(row["n"]), int(row["k"])))
    for row in rows:
        path = ROOT / row["solution"]
        if not path.exists():
            print(f'Übersprungen (Lösungsdatei fehlt): {path}', flush=True)
            continue
        output = (path.parent / 'graphen' / path.with_suffix('.jpg').name
                  if args.graph_only else path.with_suffix('.jpg'))
        key = visualize(path, output, layouts, row, graph_only=args.graph_only,
                        spring_layout=args.spring_layout)
        if key is not None:
            examples.setdefault(str(path.resolve()), output)
    if args.overview and examples:
        overview(list(examples.values()))


if __name__ == "__main__":
    main()
