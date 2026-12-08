#include "commando.hpp"

#include <iostream>
#include <queue>

namespace {
void add_coverage(const Instance &instance, int start, std::vector<bool> &covered,
                  std::vector<int> &distance, std::vector<int> &queue) {
    queue.clear();

    // Der Startknoten selbst ist auch abgedeckt.
    distance[start] = 0;
    covered[start] = true;
    queue.push_back(start);

    // Die Knoten werden nach ihrer Entfernung besucht.
    for (std::size_t i = 0; i < queue.size(); ++i) {
        const int v = queue[i];

        // Ab hier ist die Reichweite ausgeschöpft.
        if (distance[v] == instance.r[start])
            continue;

        // Bisher unbesuchte Nachbarn kommen in die Warteschlange.
        for (int neighbor : instance.adjacency[v]) {
            if (distance[neighbor] != -1)
                continue;

            distance[neighbor] = distance[v] + 1;
            covered[neighbor] = true;
            queue.push_back(neighbor);
        }
    }

    // Nur besuchte Einträge zurücksetzen, statt jedes Mal n Einträge neu anzulegen.
    for (int v : queue)
        distance[v] = -1;
}
} // namespace

int evaluate(const Instance &instance) {
    std::vector<bool> covered(instance.n, false);
    std::vector<int> distance(instance.n, -1);
    std::vector<int> bfs_queue;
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

            add_coverage(instance, v, covered, distance, bfs_queue);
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

int solve(Instance &instance, const SolveOptions &options) {
    if (options.algorithm == Algorithm::Genetic)
        return solve_genetic(instance, options);
    if (options.algorithm == Algorithm::Grasp)
        return solve_grasp(instance, options);
    if (options.algorithm == Algorithm::Ils)
        return solve_ils(instance, options.iterations, options.seed, options.time_limit);
    return solve_grow(instance, options);
}
