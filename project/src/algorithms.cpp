#include "commando.hpp"

#include <cstdlib>
#include <iostream>
#include <queue>

namespace {
void add_coverage(const Instance &instance, int start, std::vector<bool> &covered) {
    // -1 bedeutet: Der Knoten wurde noch nicht besucht.
    std::vector<int> distance(instance.n, -1);
    std::queue<int> queue;

    // Der Startknoten selbst ist auch abgedeckt.
    distance[start] = 0;
    covered[start] = true;
    queue.push(start);

    // Die Knoten werden nach ihrer Entfernung besucht.
    while (!queue.empty()) {
        const int v = queue.front();
        queue.pop();

        // Ab hier ist die Reichweite ausgeschöpft.
        if (distance[v] == instance.r[start])
            continue;

        // Bisher unbesuchte Nachbarn kommen in die Warteschlange.
        for (int neighbor : instance.adjacency[v]) {
            if (distance[neighbor] != -1)
                continue;

            distance[neighbor] = distance[v] + 1;
            covered[neighbor] = true;
            queue.push(neighbor);
        }
    }
}
} // namespace

int solve(Instance &instance) {
    // Mit Seed 42 erhalten wir bei jedem Aufruf dieselbe Auswahl.
    std::srand(42);
    // Der Rest bei der Division ergibt einen Index von 0 bis n - 1.
    const int node = std::rand() % instance.n;

    // 0 heißt nicht gewählt, 1 heißt gewählt.
    instance.solution.assign(instance.n, 0);
    instance.solution[node] = 1;

    // Ein einzelnes Reichweitengebiet ist immer zusammenhängend.
    return evaluate(instance);
}

int evaluate(const Instance &instance) {
    std::vector<bool> covered(instance.n, false);
    int selected = 0;
    int start = -1;

    // Gewählte Knoten zählen und ihre Gebiete markieren.
    for (int v = 0; v < instance.n; ++v) {
        if (instance.solution[v] == 1) {
            ++selected;
            if (selected > instance.k) {
                std::cerr << "ERROR: More than k vertices selected.\n";
                return -1;
            }

            add_coverage(instance, v, covered);
            start = v;
        }
    }

    if (selected == 0) {
        std::cerr << "ERROR: No vertex selected.\n";
        return -1;
    }

    // Jeden abgedeckten Knoten nur einmal zählen.
    int score = 0;
    for (bool is_covered : covered) {
        if (is_covered)
            ++score;
    }

    // Vom Start aus nur durch abgedeckte Knoten laufen.
    std::vector<bool> visited(instance.n, false);
    std::queue<int> queue;
    visited[start] = true;
    queue.push(start);
    int reached = 0;

    while (!queue.empty()) {
        const int v = queue.front();
        queue.pop();
        ++reached;

        for (int neighbor : instance.adjacency[v]) {
            if (covered[neighbor] && !visited[neighbor]) {
                visited[neighbor] = true;
                queue.push(neighbor);
            }
        }
    }

    // Alle abgedeckten Knoten müssen erreichbar sein.
    if (reached != score) {
        std::cerr << "ERROR: Covered vertices are not connected.\n";
        return -1;
    }

    return score;
}
