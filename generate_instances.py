#!/usr/bin/env python3
"""COMMANDO-Testinstanzen: Graph, Reichweiten r(v) und Budget k.

  python generate_instances.py gadget -k 2 --plot
  python generate_instances.py geometric -n 80 -k 4 --plot
  python generate_instances.py grid --rows 8 --cols 12 -k 3 --plot
  python generate_instances.py clusters -n 70 --groups 3 -k 3 --plot
"""

import argparse
import random
import sys
from pathlib import Path

try:
    import networkx as nx
except ImportError:
    sys.exit("NetworkX fehlt. Bitte installieren: pip install networkx")

ROOT = Path(__file__).resolve().parent


def assign_ranges(n, rng, mode, rmax, fixed=None):
    """Reichweite pro Knoten, gleichverteilt von 1 bis rmax. fixed erzwingt einzelne Werte."""
    fixed = fixed or {}
    hi = rmax if mode == "mixed" else min(2, rmax)
    return [fixed.get(v, rng.randint(1, hi)) for v in range(n)]


def make_geometric(n, radius, seed):
    if radius is None:
        # Ziel: etwa 8 Nachbarn im Einheitsquadrat.
        radius = (8 / (n * 3.141592653589793)) ** 0.5
    graph = nx.random_geometric_graph(n, radius, seed=seed)
    pos = {v: (float(xy[0]), float(xy[1])) for v, xy in nx.get_node_attributes(graph, "pos").items()}
    added = link_closest(graph, pos)
    return graph, pos, added


def make_grid(rows, cols, river):
    raw = nx.grid_2d_graph(rows, cols)
    mid, bridge_row = cols // 2, rows // 2
    if river and cols >= 3:
        raw.remove_edges_from(
            ((r, mid - 1), (r, mid))
            for r in range(rows)
            if r != bridge_row and raw.has_edge((r, mid - 1), (r, mid))
        )
    mapping = {node: i for i, node in enumerate(sorted(raw.nodes))}
    graph = nx.relabel_nodes(raw, mapping)
    pos = {
        i: (c + (1.3 if river and cols >= 3 and c >= mid else 0), r)
        for (r, c), i in mapping.items()
    }
    return graph, pos


def make_clusters(n, groups, bridge, rng):
    internals = (groups - 1) * bridge
    remaining = n - internals
    if remaining < groups * 4:
        sys.exit(
            f"n={n} ist zu klein für {groups} Gruppen und Brücken der Länge {bridge}. "
            f"Mindestens n={groups * 4 + internals}."
        )

    base, extra = divmod(remaining, groups)
    sizes = [base + (1 if i < extra else 0) for i in range(groups)]
    graph, pos, node = nx.Graph(), {}, 0
    groups_nodes = []
    for g, size in enumerate(sizes):
        members = []
        for _ in range(size):
            graph.add_node(node)
            pos[node] = (g * 4.0 + rng.uniform(-0.7, 0.7), rng.uniform(-0.7, 0.7))
            members.append(node)
            node += 1
        for i, u in enumerate(members):
            for v in members[i + 1 :]:
                dx, dy = pos[u][0] - pos[v][0], pos[u][1] - pos[v][1]
                if dx * dx + dy * dy <= 0.55 ** 2:
                    graph.add_edge(u, v)
        link_closest(graph, pos, members)
        groups_nodes.append(members)

    bridge_nodes = []
    for g in range(groups - 1):
        left = max(groups_nodes[g], key=lambda v: pos[v][0])
        right = min(groups_nodes[g + 1], key=lambda v: pos[v][0])
        x1, y1, x2, y2 = *pos[left], *pos[right]
        prev = left
        for b in range(bridge):
            t = (b + 1) / (bridge + 1)
            graph.add_node(node)
            pos[node] = (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
            graph.add_edge(prev, node)
            bridge_nodes.append(node)
            prev = node
            node += 1
        graph.add_edge(prev, right)
    return graph, pos, bridge_nodes


def make_gadget():
    """Zwei Cliquen, verbunden durch einen Pfad, den Reichweite 2 nicht überspringt."""
    graph = nx.Graph()
    graph.add_nodes_from(range(13))
    for nodes in (list(range(4)), list(range(9, 13))):
        graph.add_edges_from((a, b) for i, a in enumerate(nodes) for b in nodes[i + 1 :])
    graph.add_edges_from(zip(range(3, 9), range(4, 10)))
    ranges = [2, 2, 2, 2, 1, 1, 1, 1, 1, 2, 2, 2, 2]
    pos = {
        0: (0.0, 0.7), 1: (0.0, -0.7), 2: (-0.9, 0.0), 3: (0.8, 0.0),
        4: (1.8, 0.0), 5: (2.8, 0.0), 6: (3.8, 0.0), 7: (4.8, 0.0),
        8: (5.8, 0.0), 9: (6.8, 0.0), 10: (7.7, 0.7), 11: (7.7, -0.7),
        12: (8.6, 0.0),
    }
    return graph, pos, ranges


def link_closest(graph, pos, only=None):
    """Kürzeste Kante zwischen getrennten Teilen, bis diese Knoten zusammenhängen.

    only=None verbindet den ganzen Graphen (geometrisch).
    only=Liste verbindet nur diese Knoten (eine Cluster-Gruppe).
    """
    nodes = list(graph.nodes if only is None else only)
    allowed = set(nodes)
    parent = {v: v for v in nodes}

    def find(v):
        while parent[v] != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v

    parts = len(nodes)
    for u, v in graph.edges:
        if u in allowed and v in allowed:
            fu, fv = find(u), find(v)
            if fu != fv:
                parent[fu] = fv
                parts -= 1
    if parts <= 1:
        return 0

    pairs = []
    for i, u in enumerate(nodes):
        x1, y1 = pos[u]
        for v in nodes[i + 1 :]:
            x2, y2 = pos[v]
            pairs.append(((x1 - x2) ** 2 + (y1 - y2) ** 2, u, v))
    pairs.sort()

    added = 0
    for _, u, v in pairs:
        fu, fv = find(u), find(v)
        if fu != fv:
            parent[fu] = fv
            graph.add_edge(u, v)
            added += 1
            parts -= 1
            if parts == 1:
                break
    return added


def write_instance(path, title, k, graph, ranges):
    edges = sorted((min(u, v) + 1, max(u, v) + 1) for u, v in graph.edges)
    lines = [title, f"{graph.number_of_nodes()} {len(edges)} {k}", " ".join(map(str, ranges))]
    lines.extend(f"{u} {v}" for u, v in edges)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(edges)


def draw(path, graph, pos, ranges, title, show):
    try:
        import matplotlib.pyplot as plt
        from matplotlib import colormaps
        from matplotlib.colors import to_hex
        from matplotlib.lines import Line2D
    except ImportError:
        sys.exit("Für --plot bitte matplotlib installieren: pip install matplotlib")

    present = sorted(set(ranges))
    if len(present) == 1:
        palette = {present[0]: "#4c78a8"}
    else:
        cmap = colormaps["viridis"]
        palette = {r: to_hex(cmap(i / (len(present) - 1))) for i, r in enumerate(present)}

    n = graph.number_of_nodes()
    plt.figure(figsize=(11, 6))
    nx.draw_networkx_edges(graph, pos, edge_color="#b5b5b5", width=1.1)
    nx.draw_networkx_nodes(
        graph, pos,
        node_color=[palette[ranges[v]] for v in range(n)],
        node_size=620 if n <= 20 else 160 if n <= 80 else 36,
        linewidths=0.6, edgecolors="#555555",
    )
    if n <= 25:
        nx.draw_networkx_labels(graph, pos, {v: f"{v + 1}\n{ranges[v]}" for v in range(n)}, font_size=7)
    plt.legend(
        handles=[
            Line2D([0], [0], marker="o", color="none", markerfacecolor=palette[r],
                   markeredgecolor="#555555", markersize=9, label=f"r = {r}")
            for r in present
        ],
        loc="center left", bbox_to_anchor=(1.02, 0.5), frameon=False, title="Reichweite",
    )
    plt.title(title)
    plt.axis("off")
    plt.gca().set_aspect("equal")
    plt.tight_layout()
    if path is not None:
        plt.savefig(path, dpi=140, bbox_inches="tight")
    if show:
        plt.show()
    plt.close()


def build(args, rng):
    if args.kind == "geometric":
        graph, pos, added = make_geometric(args.n, args.radius, args.seed)
        ranges = assign_ranges(args.n, rng, args.ranges, args.rmax)
        title = f"Geometrischer Graph, n={args.n}, k={args.k}, seed={args.seed}"
        return graph, pos, ranges, title, added

    if args.kind == "grid":
        graph, pos = make_grid(args.rows, args.cols, river=not args.no_river)
        n = graph.number_of_nodes()
        ranges = assign_ranges(n, rng, args.ranges, args.rmax)
        river = "mit Fluss" if not args.no_river else "ohne Fluss"
        title = f"Gitter {args.rows}x{args.cols} {river}, k={args.k}, seed={args.seed}"
        return graph, pos, ranges, title, 0

    if args.kind == "clusters":
        graph, pos, bridge_nodes = make_clusters(args.n, args.groups, args.bridge, rng)
        # r bleibt klein genug, dass eine Gruppe die Brücke nicht allein überspringt.
        rmax = max(1, (args.bridge - 1) // 2)
        ranges = assign_ranges(graph.number_of_nodes(), rng, args.ranges, rmax, {v: 1 for v in bridge_nodes})
        title = (
            f"Cluster mit Brücken, n={graph.number_of_nodes()}, "
            f"gruppen={args.groups}, brücke={args.bridge}, k={args.k}, seed={args.seed}"
        )
        return graph, pos, ranges, title, 0

    graph, pos, ranges = make_gadget()
    return graph, pos, ranges, f"Gadget, zwei Cliquen und eine Brücke, k={args.k}", 0


def parse_args():
    parser = argparse.ArgumentParser(description="Erzeugt COMMANDO-Testinstanzen und optional eine Zeichnung.")
    sub = parser.add_subparsers(dest="kind", required=True)

    def common(command):
        command.add_argument("-k", type=int, default=None, help="Budget |W| <= k")
        command.add_argument("-o", "--output", type=Path, help="Zieldatei, sonst passend unter project/instances")
        command.add_argument("--seed", type=int, default=1)
        command.add_argument("--ranges", choices=("mixed", "small"), default="mixed")
        command.add_argument("--rmax", type=int, default=10)
        command.add_argument("--plot", action="store_true", help="JPEG neben die Textdatei schreiben")
        command.add_argument("--show", action="store_true", help="Zeichnung in einem Fenster öffnen")

    geometric = sub.add_parser("geometric", help="Punkte in der Ebene, Kante bei kleinem Abstand")
    common(geometric)
    geometric.add_argument("-n", type=int, default=80)
    geometric.add_argument("--radius", type=float, default=None)

    grid = sub.add_parser("grid", help="Gitter, standardmäßig mit einem Fluss und einer Brücke")
    common(grid)
    grid.add_argument("--rows", type=int, default=8)
    grid.add_argument("--cols", type=int, default=12)
    grid.add_argument("--no-river", action="store_true")

    clusters = sub.add_parser("clusters", help="Gruppen, die nur über lange Brücken verbunden sind")
    common(clusters)
    clusters.add_argument("-n", type=int, default=60)
    clusters.add_argument("--groups", type=int, default=3)
    clusters.add_argument("--bridge", type=int, default=5)

    common(sub.add_parser("gadget", help="kleines festes Beispiel mit zwei Cliquen"))
    args = parser.parse_args()

    if args.kind == "clusters" and (args.groups < 2 or args.bridge < 1):
        parser.error("--groups mindestens 2 und --bridge mindestens 1")
    if args.kind == "grid" and (args.rows < 2 or args.cols < 2):
        parser.error("--rows und --cols müssen mindestens 2 sein")
    if args.kind == "geometric" and args.n < 2:
        parser.error("-n muss mindestens 2 sein")
    if args.rmax < 1:
        parser.error("--rmax muss mindestens 1 sein")
    if args.k is None:
        args.k = 2 if args.kind == "gadget" else args.groups if args.kind == "clusters" else 3
    if args.k < 1:
        parser.error("-k muss mindestens 1 sein")
    return args


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = parse_args()
    graph, pos, ranges, title, added = build(args, random.Random(args.seed))
    n = graph.number_of_nodes()
    if args.k > n:
        sys.exit(f"k={args.k} ist größer als die Knotenzahl {n}.")
    if not nx.is_connected(graph):
        sys.exit("Der erzeugte Graph ist nicht zusammenhängend. Bitte Parameter ändern.")

    folders = {'geometric': 'sensornetz_geometrisch', 'clusters': 'gebaeudetrakte', 'grid': 'werksgelaende_fluss'}
    folder = folders.get(args.kind, '')
    path = args.output or (ROOT / 'project/instances' / folder / f"n{n}_k{args.k}_s{args.seed}.txt")
    m = write_instance(path, title, args.k, graph, ranges)
    print(f"Datei:  {path}")
    print(f"Graph:  {n} Knoten, {m} Kanten, k={args.k}")
    if added:
        print(f"Hinweis: {added} {'Kante' if added == 1 else 'Kanten'} ergänzt, damit der Graph zusammenhängend ist.")
    if args.plot or args.show:
        picture = path.with_suffix(".jpg") if args.plot else None
        draw(picture, graph, pos, ranges, title, args.show)
        if picture is not None:
            print(f"Bild:   {picture}")


if __name__ == "__main__":
    main()
