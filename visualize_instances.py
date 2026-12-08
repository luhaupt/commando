#!/usr/bin/env python3
"""COMMANDO-Instanzen im Stil der ursprünglichen Hallenbilder zeichnen.

    .venv/bin/python visualize_instances.py project/instances/industriehallen/industrie_n60_k3_s55.txt
    .venv/bin/python visualize_instances.py project/instances/advanced/industriehallen -o project/results/hallen
    .venv/bin/python visualize_instances.py instanz.txt -o instanz.pdf

Im Bild stehen ausschließlich Instanztitel ohne k und die Reichweitenlegende.
Standard: PDF als Vektorgrafik zum verlustfreien Zoomen; JPG und PNG sind optional.
Es werden alle Knoten und Kanten gezeichnet, ohne Begrenzung der Knotenzahl.
Keine manifest.csv notwendig. Flughafenkoordinaten werden optional aus vorhandenen
Metadaten und airports.dat gelesen; sonst wird der Graph automatisch angeordnet.
Eine optionale Lösungszeile verändert die Darstellung der Reichweiten nicht.
Mit --show-solution stattdessen Stationen und abgedeckte Knoten hervorheben.
"""

import argparse
import csv
import json
import math
import os
import re
import sys
import tempfile
from collections import deque
from itertools import chain
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "commando-matplotlib"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import networkx as nx
import numpy as np

ROOT = Path(__file__).resolve().parent
INSTANCES = ROOT / "project/instances"
OUTPUT = ROOT / "project/results/instanzen"


def read_instance(path, with_solution=False):
    with path.open(encoding="utf-8") as stream:
        description = stream.readline().strip()
        n, m, k = map(int, stream.readline().split())
        radii = list(map(int, stream.readline().split()))
        if n < 1 or m < 0 or not 1 <= k <= n or len(radii) != n or min(radii) < 1:
            raise ValueError("Ungültige Knotenzahl, Kantenanzahl, Budget oder Reichweiten")
        graph = nx.Graph()
        graph.add_nodes_from(range(1, n + 1))
        for _ in range(m):
            u, v = map(int, stream.readline().split())
            if not (1 <= u <= n and 1 <= v <= n) or u == v or graph.has_edge(u, v):
                raise ValueError("Ungültige oder doppelte Kante")
            graph.add_edge(u, v)
        extra = stream.read().split()
        if extra and (len(extra) != n or any(value not in {"0", "1"} for value in extra)):
            raise ValueError("Ungültige optionale Lösungszeile")
    if with_solution:
        if not extra:
            raise ValueError("Für --show-solution fehlt die Lösungszeile")
        selected = [v for v, value in enumerate(extra, 1) if value == "1"]
        if not 1 <= len(selected) <= k:
            raise ValueError("Die Lösung muss zwischen einer und k Stationen enthalten")
        return description, graph, radii, selected, k
    return description, graph, radii


def family_for(path, description):
    names = {
        "industriehallen": "industry", "lager_labyrinth": "maze",
        "campus_ringnetz": "campus", "verteilnetz_hubs": "hubs",
        "reales_flugnetz": "flightnet",
    }
    for part in reversed(path.parts):
        if part in names:
            return names[part]
    for prefix, family in [("industrie", "industry"), ("industry", "industry"),
                           ("maze", "maze"), ("campus", "campus"),
                           ("hubs", "hubs"), ("openflights", "flightnet")]:
        if path.name.lower().startswith(prefix):
            return family
    if description.startswith("Industrieanlage"):
        return "industry"
    return None


def industry_positions(graph, description, path):
    """Hallenraster und vorhandene Gangpfade direkt aus Nummerierung/Kanten anordnen."""
    n = len(graph)
    legacy = {60: (6, 3, 3, 3), 150: (8, 4, 4, 4), 400: (12, 5, 6, 4)}
    match = re.search(r"\b(\d+) Hallen\b", description)
    if n in legacy and match and int(match.group(1)) == legacy[n][0]:
        halls, rows, cols, hall_cols = legacy[n]
        gap = 4
    else:
        rows, cols = (3, 3) if n < 200 else (4, 5) if n <= 1000 else (5, 6)
        variant = path.stem + " " + description
        if "wide_ranges" in variant:
            rows, cols = 6, 8
        allowance = 14 if "long_corridors" in variant else 4
        halls = max(2, n // (rows * cols + allowance))
        hall_cols, gap = math.ceil(math.sqrt(halls)), 6
    size, hall_nodes = rows * cols, halls * rows * cols
    if hall_nodes > n:
        return None, None
    pos = {}
    for node in range(1, hall_nodes + 1):
        hall, room = divmod(node - 1, size)
        hall_row, hall_col = divmod(hall, hall_cols)
        y, x = divmod(room, cols)
        pos[node] = (hall_col * (cols + gap) + x, -hall_row * (rows + gap) - y)
    # Eine unbekannte Nummerierung soll nicht als vermeintlich echter Hallenplan erscheinen.
    for u, v in graph.edges:
        if u <= hall_nodes and v <= hall_nodes:
            if (u - 1) // size != (v - 1) // size:
                return None, None
            if abs(pos[u][0] - pos[v][0]) + abs(pos[u][1] - pos[v][1]) != 1:
                return None, None
    for component in nx.connected_components(graph.subgraph(range(hall_nodes + 1, n + 1))):
        boundary = [(v, u) for v in sorted(component) for u in graph[v] if u <= hall_nodes]
        if len(boundary) != 2:
            return None, None
        current, left = boundary[0]
        right = boundary[1][1]
        previous, ordered, seen = left, [], set()
        while current in component and current not in seen:
            seen.add(current)
            ordered.append(current)
            following = [v for v in graph[current] if v != previous]
            if len(following) != 1:
                return None, None
            previous, current = current, following[0]
        if current != right or len(ordered) != len(component):
            return None, None
        x1, y1 = pos[left]
        x2, y2 = pos[right]
        for step, node in enumerate(ordered, 1):
            fraction = step / (len(ordered) + 1)
            pos[node] = (x1 + fraction * (x2 - x1), y1 + fraction * (y2 - y1))
    return pos, halls


def airport_positions(path, n):
    stem = path.stem.rsplit("_k", 1)[0]
    metadata = INSTANCES / "advanced/metadata" / f"{stem}.json"
    airports = ROOT / "project/data/openflights/airports.dat"
    if not metadata.is_file() or not airports.is_file():
        return None
    with metadata.open(encoding="utf-8") as stream:
        ids = json.load(stream).get("details", {}).get("openflights_airport_ids", [])
    if len(ids) != n:
        return None
    with airports.open(encoding="utf-8") as stream:
        points = {int(row[0]): (float(row[7]) * math.cos(math.radians(50)), float(row[6]))
                  for row in csv.reader(stream)}
    if not all(value in points for value in ids):
        return None
    return {v + 1: points[airport] for v, airport in enumerate(ids)}


def fast_positions(graph):
    """Lineares BFS-Schichtenlayout für große Netze ohne bekannte Raumpositionen."""
    depths = np.full(len(graph), -1, dtype=np.int32)
    pos, offset = {}, 0.0
    first = max(graph, key=graph.degree)
    for root in chain([first], graph):
        if depths[root - 1] >= 0:
            continue
        depths[root - 1] = 0
        queue, order = deque([root]), []
        while queue:
            node = queue.popleft()
            order.append(node)
            for neighbor in graph[node]:
                if depths[neighbor - 1] < 0:
                    depths[neighbor - 1] = depths[node - 1] + 1
                    queue.append(neighbor)
        counts = np.bincount(depths[np.asarray(order) - 1])
        used = np.zeros(len(counts), dtype=np.int32)
        for node in order:
            depth = int(depths[node - 1])
            angle = 2 * math.pi * used[depth] / counts[depth]
            pos[node] = (offset + depth * math.cos(angle), depth * math.sin(angle))
            used[depth] += 1
        offset += 2 * len(counts) + 2
    return pos


def layout_and_title(path, description, graph, layout):
    family, pos, halls = family_for(path, description), None, None
    if layout == "auto":
        if family == "industry":
            pos, halls = industry_positions(graph, description, path)
        elif family == "maze":
            cols = math.isqrt(len(graph))
            pos = {v: ((v - 1) % cols, -((v - 1) // cols)) for v in graph}
        elif family == "campus":
            pos = nx.circular_layout(sorted(graph))
        elif family == "flightnet":
            pos = airport_positions(path, len(graph))
    if pos is None:
        pos = (fast_positions(graph) if layout == "fast" or (layout == "auto" and len(graph) > 5000)
               else nx.spring_layout(graph, seed=42, iterations=75))
    if description.startswith("Industrieanlage"):
        title = re.sub(r",?\s*\bk\s*=\s*\d+", "", description)
    elif family:
        labels = {"industry": "Industrieanlage", "maze": "Lagerlabyrinth",
                  "campus": "Campus-Ringnetz", "hubs": "Netz mit Verteilknoten",
                  "flightnet": "OpenFlights-Flugnetz"}
        title = labels[family]
        if halls is not None:
            title += f", {halls} Hallen"
        title += f", n={len(graph)}"
        seed = re.search(r"\bseed\s*=\s*(-?\d+)", description)
        if seed:
            title += f", seed={seed.group(1)}"
    else:
        title = re.sub(r",?\s*\bk\s*=\s*\d+", "", description)
    return pos, title


def get_covered_vertices(graph, radii, selected):
    """Union der Reichweiten der ausgewählten Stationen (aus lukas-testing)."""
    covered = set()
    for center in selected:
        covered.update(nx.single_source_shortest_path_length(graph, center, cutoff=radii[center - 1]))
    return covered


def visualize(path, destination, layout="auto", show_solution=False):
    if show_solution:
        description, graph, radii, selected, budget = read_instance(path, with_solution=True)
        covered = get_covered_vertices(graph, radii, selected)
        if not nx.is_connected(graph.subgraph(covered)):
            raise ValueError("Das abgedeckte Gebiet der Lösung ist nicht zusammenhängend")
    else:
        description, graph, radii = read_instance(path)
    pos, title = layout_and_title(path, description, graph, layout)
    values = sorted(set(radii))
    palette = {value: plt.get_cmap("viridis")(i / (len(values) - 1))
               for i, value in enumerate(values)} if len(values) > 1 else {values[0]: "#4c78a8"}
    destination.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(11, 6))
    edges = nx.draw_networkx_edges(graph, pos, ax=ax, edge_color="#b5b5b5", width=1.1)
    nodes = nx.draw_networkx_nodes(graph, pos, ax=ax,
                           node_color=[palette[radii[v - 1]] for v in graph],
                           node_size=620 if len(graph) <= 20 else 160 if len(graph) <= 80 else 36,
                           linewidths=0.6, edgecolors="#555555")
    handles = [Line2D([], [], marker="o", linestyle="none", markerfacecolor=palette[r],
                       markeredgecolor="#555555", color="none", markersize=9, label=f"r = {r}")
               for r in values]
    legend_title = "Reichweite"
    stations = None
    if show_solution:
        nodes.set_facecolors(["#238b8d" if v in covered else "#dddddd" for v in graph])
        nodes.set_edgecolors("none")
        stations = nx.draw_networkx_nodes(graph, pos, ax=ax, nodelist=selected,
                                         node_color="#e87524", node_size=48,
                                         edgecolors="#5c2d0b", linewidths=0.4)
        stations.set_zorder(3)
        handles = [Line2D([], [], marker="o", linestyle="none", color=color,
                          markersize=7, label=label) for color, label in [
            ("#e87524", f"Stationen ({len(selected)})"),
            ("#238b8d", f"Abgedeckt ({len(covered)})"),
            ("#dddddd", f"Nicht abgedeckt ({len(graph) - len(covered)})")]]
        legend_title = "Lösung"
        title += (f"\n{len(selected)}/{budget} Stationen · "
                  f"{len(covered)}/{len(graph)} Knoten abgedeckt ({len(covered) / len(graph):.2%})")
    ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.02, 0.5),
               frameon=False, title=legend_title)
    ax.set_title(title)
    ax.set_aspect("equal")
    ax.set_axis_off()
    fig.tight_layout()
    if len(graph) > 5000 and (destination.suffix.lower() == ".pdf" or show_solution):
        # Kleinere Marker müssen sich auch beim Zoomen voneinander unterscheiden.
        # Eine größere Vektorseite bietet dafür Platz, ohne ein großes Rasterbild anzulegen.
        from scipy.spatial import cKDTree
        xy = np.asarray([pos[v] for v in graph])
        sample = xy[np.linspace(0, len(graph) - 1, min(len(graph), 4096), dtype=int)]
        distances = cKDTree(xy).query(sample, k=2)[0][:, 1]
        positive = distances[np.isfinite(distances) & (distances > 0)]
        spacing = float(np.quantile(positive, 0.1)) if len(positive) else 1.0
        origin = ax.transData.transform(xy[0])
        step = ax.transData.transform(xy[0] + [spacing, 0])
        factor = min(16, math.sqrt(len(graph) / 5000))
        diameter = min(6, max(1e-6, abs(step[0] - origin[0]) * 72 / fig.dpi * 0.65)) * factor
        nodes.set_sizes([diameter ** 2])
        nodes.set_linewidths([min(0.6 * factor, diameter * 0.12)])
        if stations is not None:
            stations.set_sizes([(diameter * 2.2) ** 2])
            stations.set_linewidths([diameter * 0.1])
        edges.set_linewidth(min(1.1 * factor, diameter * 0.18))
        fig.set_size_inches(11 * factor, 6 * factor, forward=False)
        ax.set_title(title, fontsize=12 * factor, pad=6 * factor)
        for handle in handles:
            handle.set_markersize(9 * factor)
            handle.set_markeredgewidth(0.8 * factor)
        ax.legend(handles=handles, loc="center left", bbox_to_anchor=(1.02, 0.5), frameon=False,
                   title=legend_title, fontsize=10 * factor, title_fontsize=10 * factor)
    # Keine Rasterisierung: Knoten und Kanten bleiben in der PDF echte Vektorobjekte.
    with matplotlib.rc_context({"pdf.fonttype": 42, "pdf.compression": 9}):
        fig.savefig(destination, dpi=140, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return title


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("inputs", nargs="+", type=Path, help="TXT-Dateien oder Ordner mit Instanzen")
    parser.add_argument("-o", "--output", type=Path, default=OUTPUT,
                        help="Zielordner; bei einer Instanz auch eine PDF-, JPG- oder PNG-Datei")
    parser.add_argument("--format", choices=["pdf", "jpg", "png"], default="pdf",
                        help="Ausgabeformat für einen Zielordner (Standard: pdf, Vektorgrafik)")
    parser.add_argument("--layout", choices=["auto", "spring", "fast"], default="auto",
                        help="auto nutzt bekannte Anordnungen, sonst bei großen Netzen ein schnelles BFS-Layout")
    parser.add_argument("--max-nodes", type=int, default=0,
                        help="Optional größere Graphen überspringen; Standard 0: keine Grenze")
    parser.add_argument("--show-solution", action="store_true",
                        help="Lösungszeile einlesen und Stationen sowie abgedeckte Knoten markieren")
    args = parser.parse_args()
    if args.max_nodes < 0:
        parser.error("--max-nodes muss mindestens 0 sein")
    paths = []
    for path in args.inputs:
        if path.is_dir():
            paths.extend(sorted(path.rglob("*.txt")))
        elif path.is_file():
            paths.append(path)
        else:
            parser.error(f"Datei oder Ordner fehlt: {path}")
    paths = list(dict.fromkeys(path.resolve() for path in paths))
    if not paths:
        parser.error("Keine TXT-Instanzen gefunden")
    output_is_file = args.output.suffix.lower() in {".pdf", ".jpg", ".jpeg", ".png"}
    if output_is_file and len(paths) != 1:
        parser.error("Eine einzelne Bilddatei als Ziel ist nur bei einer Instanz möglich")
    if args.output.suffix.lower() == ".txt":
        parser.error("Das Ziel darf keine TXT-Instanz sein")
    failed = False
    for path in paths:
        try:
            with path.open(encoding="utf-8") as stream:
                stream.readline()
                n = int(stream.readline().split()[0])
            if args.max_nodes and n > args.max_nodes:
                print(f"Übersprungen ({n} Knoten): {path}")
                continue
            relative = (path.relative_to(INSTANCES) if path.is_relative_to(INSTANCES)
                        else Path(path.parent.name) / path.name)
            destination = args.output if output_is_file else args.output / relative.with_suffix("." + args.format)
            visualize(path, destination, args.layout, args.show_solution)
            print(f"Bild: {destination}")
        except (ValueError, OSError, KeyError, IndexError) as error:
            failed = True
            print(f"Fehler bei {path}: {error}", file=sys.stderr)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
