#!/usr/bin/env python3
"""Industrieanlagen mit Roboterstationen und skalierbare Hallenmodelle erzeugen."""

import argparse
import csv
import math
import random
from itertools import combinations
from pathlib import Path

import networkx as nx


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / 'project/instances/industriehallen'
# Knoten, Hallenzeilen, Hallenspalten, Raumzeilen, Raumspalten, Zusatzwege, Budgets, Seed.
CONFIGS = [(60, 2, 3, 3, 3, 1, (3, 5), 55),
           (150, 2, 4, 4, 4, 2, (5, 8), 44),
           (400, 3, 4, 5, 6, 3, (8, 12), 42)]


def make_factory(config):
    n, hall_rows, hall_cols, rows, cols, extra, budgets, seed = config
    rng = random.Random(seed)
    graph = nx.Graph()
    positions, areas, ports = {}, {}, {}

    # Jede Halle enthält Räume und befahrbare Gangabschnitte.
    for a in range(hall_rows):
        for b in range(hall_cols):
            hall = nx.grid_2d_graph(rows, cols)
            edges = list(hall.edges)
            rng.shuffle(edges)
            for u, v in edges:
                if rng.random() < 0.24:
                    hall.remove_edge(u, v)
                    # Wände dürfen keinen Bereich vollständig abtrennen.
                    if not nx.is_connected(hall):
                        hall.add_edge(u, v)
            mapping = {xy: len(graph) + i for i, xy in enumerate(hall.nodes)}
            graph = nx.compose(graph, nx.relabel_nodes(hall, mapping))
            for (y, x), v in mapping.items():
                positions[v] = (b * (cols + 4) + x, -a * (rows + 4) - y)
                areas[v] = f'Halle {a * hall_cols + b + 1}'
            ports[a, b] = {'L': mapping[rows // 2, 0], 'R': mapping[rows // 2, cols - 1],
                           'U': mapping[0, cols // 2], 'D': mapping[rows - 1, cols // 2]}

    # Verbindungsgänge zwischen benachbarten Hallen, mit wenigen Ausweichwegen.
    layout = nx.grid_2d_graph(hall_rows, hall_cols)
    for u, v in layout.edges:
        layout[u][v]['weight'] = rng.random()
    links = list(nx.minimum_spanning_tree(layout).edges)
    unused = [e for e in layout.edges if e not in links and e[::-1] not in links]
    rng.shuffle(unused)
    links += unused[:extra]
    remaining = n - len(graph)
    for i, (u, v) in enumerate(links):
        count = remaining // len(links) + (i < remaining % len(links))
        if u[0] == v[0]:
            left, right = ports[u]['R'], ports[v]['L']
        else:
            left, right = ports[u]['D'], ports[v]['U']
        x1, y1 = positions[left]
        x2, y2 = positions[right]
        previous = left
        for t in range(1, count + 1):
            node = len(graph)
            graph.add_edge(previous, node)
            positions[node] = (x1 + (x2 - x1) * t / (count + 1),
                               y1 + (y2 - y1) * t / (count + 1))
            areas[node] = 'Verbindungsgang'
            previous = node
        graph.add_edge(previous, right)

    # Unterschiedliche Stationsausstattung wird durch Reichweiten 1 bis 3 modelliert.
    ranges = {v: rng.choices([1, 2, 3], weights=[35, 45, 20])[0] for v in graph}
    return graph, positions, ranges, areas


def make_factory_extended(n, seed, *, corridor_allowance=4, room_shape=None,
                          opening_probability=None, extra_link_fraction=None, wide_ranges=False):
    """Skalierbare Hallenanlage mit exakt n Kontrollpunkten und mehreren Gangrouten.

    Anders als im kleinen ursprünglichen Generator wird der Graph direkt aufgebaut,
    statt beim Hinzufügen jeder Halle den bisherigen Gesamtgraphen zu kopieren.
    """
    if n < 24:
        raise ValueError("Die erweiterte Hallenanlage benötigt mindestens 24 Knoten")
    rng = random.Random(seed)
    rows, cols = room_shape or ((3, 3) if n < 200 else (4, 5) if n <= 1000 else (5, 6))
    size = rows * cols
    hall_count = max(2, n // (size + corridor_allowance))
    if hall_count * size > n:
        raise ValueError("Die Hallen sind für die angegebene Knotenzahl zu groß")
    hall_cols = math.ceil(math.sqrt(hall_count))
    hall_rows = math.ceil(hall_count / hall_cols)
    graph = nx.Graph()
    positions, areas, ports = {}, {}, {}
    # Unterschiedliche Seeds variieren sowohl Wände als auch Ausweichverbindungen.
    sampled_opening = rng.uniform(0.35, 0.75)
    sampled_extra = rng.uniform(0.15, 0.55)
    minimum_extra = 1 if extra_link_fraction is None else 0
    opening_probability = sampled_opening if opening_probability is None else opening_probability
    extra_link_fraction = sampled_extra if extra_link_fraction is None else extra_link_fraction
    for hall_id in range(hall_count):
        a, b = divmod(hall_id, hall_cols)
        raw = nx.grid_2d_graph(rows, cols)
        for u, v in raw.edges:
            raw[u][v]['weight'] = rng.random()
        hall = nx.minimum_spanning_tree(raw)
        for u, v in raw.edges:
            if not hall.has_edge(u, v) and rng.random() < opening_probability:
                hall.add_edge(u, v)
        offset = hall_id * size
        mapping = {(y, x): offset + y * cols + x for y, x in raw}
        graph.add_nodes_from(range(offset, offset + size))
        graph.add_edges_from((mapping[u], mapping[v]) for u, v in hall.edges)
        for (y, x), v in mapping.items():
            positions[v] = (b * (cols + 6) + x, -a * (rows + 6) - y)
            areas[v] = f'Halle {hall_id + 1}'
        ports[hall_id] = {'L': mapping[rows // 2, 0], 'R': mapping[rows // 2, cols - 1],
                          'U': mapping[0, cols // 2], 'D': mapping[rows - 1, cols // 2]}

    layout = nx.Graph()
    layout.add_nodes_from(range(hall_count))
    for hall_id in range(hall_count):
        if hall_id % hall_cols:
            layout.add_edge(hall_id - 1, hall_id, weight=rng.random())
        if hall_id >= hall_cols:
            layout.add_edge(hall_id - hall_cols, hall_id, weight=rng.random())
    tree = nx.minimum_spanning_tree(layout)
    links = sorted(tuple(sorted(edge)) for edge in tree.edges)
    unused = sorted(tuple(sorted(edge)) for edge in layout.edges if not tree.has_edge(*edge))
    rng.shuffle(unused)
    extra = min(len(unused), max(minimum_extra, round(len(unused) * extra_link_fraction)))
    links += unused[:extra]
    remaining = n - len(graph)
    corridor_nodes = []
    for i, (left_hall, right_hall) in enumerate(links):
        count = remaining // len(links) + (i < remaining % len(links))
        horizontal = left_hall // hall_cols == right_hall // hall_cols
        left = ports[left_hall]['R' if horizontal else 'D']
        right = ports[right_hall]['L' if horizontal else 'U']
        x1, y1 = positions[left]
        x2, y2 = positions[right]
        previous = left
        for step in range(1, count + 1):
            node = len(graph)
            graph.add_edge(previous, node)
            fraction = step / (count + 1)
            positions[node] = (x1 + fraction * (x2 - x1), y1 + fraction * (y2 - y1))
            areas[node] = 'Verbindungsgang'
            corridor_nodes.append(node)
            previous = node
        graph.add_edge(previous, right)
    radii, weights = ([1, 2, 3, 4, 5, 6], [25, 25, 20, 15, 10, 5]) if wide_ranges else ([1, 2, 3], [35, 45, 20])
    ranges = [rng.choices(radii, weights=weights)[0] for _ in graph]
    for v in corridor_nodes:
        ranges[v] = 1
    details = {'hall_count': hall_count, 'hall_rows': hall_rows, 'hall_cols': hall_cols,
               'room_rows': rows, 'room_cols': cols, 'hall_nodes': hall_count * size,
               'corridor_nodes': len(corridor_nodes), 'corridor_links': len(links),
               'extra_corridor_links': extra, 'opening_probability': opening_probability,
               'extra_link_fraction': extra_link_fraction, 'corridor_allowance': corridor_allowance,
               'wide_ranges': wide_ranges}
    assert len(graph) == n and len(positions) == n and nx.is_connected(graph)
    return graph, positions, ranges, areas, details


def coverage_masks(graph, ranges):
    # Ein gesetztes Bit steht für einen erreichbaren Knoten.
    balls = [sum(1 << u for u in nx.single_source_shortest_path_length(graph, v, cutoff=ranges[v]))
             for v in graph]
    # Ein zusätzlicher Schritt erkennt, ob zwei Gebiete verbunden sind.
    touch = [sum(1 << u for u in nx.single_source_shortest_path_length(graph, v, cutoff=ranges[v] + 1))
             for v in graph]
    return balls, touch


def greedy(balls, touch, budget, start=None):
    if start is None:
        start = max(range(len(balls)), key=lambda v: balls[v].bit_count())
    selected, covered = [start], balls[start]
    for _ in range(budget - 1):
        candidates = [v for v in range(len(balls)) if v not in selected and touch[v] & covered]
        if not candidates:
            break
        # Immer den größten zusätzlichen Gewinn wählen; bei Gleichstand die kleinere ID.
        v = max(candidates, key=lambda v: (balls[v] & ~covered).bit_count())
        if not balls[v] & ~covered:
            break
        selected.append(v)
        covered |= balls[v]
    return covered.bit_count(), selected


def exact_small(graph, balls, budget, reference):
    # Nur für die kleine Anlage alle zulässigen Auswahlen ausprobieren.
    best, selected = reference
    for count in range(1, budget + 1):
        for choice in combinations(range(len(balls)), count):
            covered = 0
            for v in choice:
                covered |= balls[v]
            score = covered.bit_count()
            if score > best and nx.is_connected(graph.subgraph(v for v in graph if covered >> v & 1)):
                best, selected = score, list(choice)
    return best, selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plot', action='store_true', help='auch die Bilder der neuen Instanzen erzeugen')
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    checks = []
    for config in CONFIGS:
        n, hall_rows, hall_cols, rows, cols, extra, budgets, seed = config
        graph, positions, ranges, areas = make_factory(config)
        assert len(graph) == n and nx.is_connected(graph)
        assert nx.number_of_selfloops(graph) == 0
        balls, touch = coverage_masks(graph, ranges)
        for budget in budgets:
            simple_score, simple_nodes = greedy(balls, touch, budget)
            reference = max((greedy(balls, touch, budget, v) for v in graph), key=lambda item: item[0])
            method = 'Greedy mit allen Startknoten; gültige untere Schranke'
            optimum = None
            if n == 60:
                reference = exact_small(graph, balls, budget, reference)
                method = 'Vollständige Enumeration; bewiesenes Optimum'
                optimum = reference[0]
            score, selected = reference
            covered = set().union(*(set(nx.single_source_shortest_path_length(graph, v, cutoff=ranges[v]))
                                    for v in selected))
            assert len(selected) <= budget and len(covered) == score
            assert nx.is_connected(graph.subgraph(covered))
            assert max(b.bit_count() for b in balls) < n
            assert score > simple_score and score < n
            name = f'industrie_n{n}_k{budget}_s{seed}'
            description = f'Industrieanlage, {hall_rows * hall_cols} Hallen, n={n}, k={budget}, seed={seed}'
            edges = sorted((min(u, v) + 1, max(u, v) + 1) for u, v in graph.edges)
            lines = [description, f'{n} {len(edges)} {budget}',
                     ' '.join(str(ranges[v]) for v in graph)]
            lines += [f'{u} {v}' for u, v in edges]
            (OUTPUT / f'{name}.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
            checks.append({
                'file': f'{name}.txt',
                'n': n, 'm': len(edges), 'k': budget, 'seed': seed,
                'max_single_coverage': max(b.bit_count() for b in balls),
                'coverage_upper_bound': min(n, sum(sorted((b.bit_count() for b in balls), reverse=True)[:budget])),
                'greedy_score': simple_score, 'greedy_selected': ' '.join(str(v + 1) for v in simple_nodes),
                'reference_score': score, 'reference_selected': ' '.join(str(v + 1) for v in selected),
                'reference_method': method, 'exact_optimum': optimum,
            })
            if args.plot:
                # Derselbe Zeichenstil wie bei den anderen Instanzen.
                from project.results.visualize import draw_network
                import matplotlib.pyplot as plt
                g = nx.relabel_nodes(graph, {v: v + 1 for v in graph})
                pos = {v + 1: xy for v, xy in positions.items()}
                fig, ax = plt.subplots(figsize=(11, 6))
                draw_network(ax, g, pos, list(ranges.values()), None, set())
                ax.set_title(description.replace(f', k={budget}', ''))
                fig.tight_layout()
                fig.savefig(OUTPUT / f'{name}.jpg', dpi=140, bbox_inches='tight', facecolor='white')
                plt.close(fig)
            print(f'{name}: Greedy {simple_score}, Referenz {score} von {n}', flush=True)
    with (OUTPUT / 'pruefung.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(checks[0]))
        writer.writeheader()
        writer.writerows(checks)


if __name__ == '__main__':
    main()
