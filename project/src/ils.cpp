#include "commando.hpp"

#include <algorithm>
#include <chrono>
#include <numeric>
#include <queue>
#include <random>
#include <tuple>

namespace {
struct Solution {
    std::vector<int> nodes;
    int score = 0;
};

class ILS {
  public:
    ILS(const Instance &instance, unsigned int seed, int time_limit,
        std::chrono::steady_clock::time_point start)
        : instance(instance), random(seed), time_limit(time_limit),
          deadline(start + std::chrono::seconds(time_limit)),
          areas(instance.n), origins(instance.n) {
        build_areas();
    }

    Solution run(int iterations) {
        Solution best = greedy({}, false);
        // Bei k = 1 genügt das größte vorberechnete Gebiet.
        if (instance.k == 1)
            return best;
        local_search(best);

        for (int i = 0; best.score < instance.n; ++i) {
            if (out_of_time() || (time_limit == 0 && i >= iterations)) {
                break;
            }
            // Einige Stationen entfernen und die Lücken wieder auffüllen.
            std::vector<int> keep = best.nodes;
            std::shuffle(keep.begin(), keep.end(), random);
            const int remove = std::min(static_cast<int>(keep.size()), 2 + i % 4);
            keep.resize(keep.size() - remove);
            // Gelegentlich ganz neu starten, auch in einer anderen Zusammenhangskomponente.
            if (i % 5 == 4)
                keep.clear();

            Solution next = greedy(keep, true);
            local_search(next);

            // Eine schlechtere Lösung ersetzt die bisher beste Lösung nicht.
            if (next.score > best.score)
                best = std::move(next);
        }

        return best;
    }

  private:
    const Instance &instance;
    std::mt19937 random;
    int time_limit;
    std::chrono::steady_clock::time_point deadline;
    int prepared = 0;
    std::vector<std::vector<int>> areas;   // areas[v] enthält D(v).
    std::vector<std::vector<int>> origins; // origins[u]: Welche Stationen decken u ab?

    bool out_of_time() const {
        return time_limit > 0 && std::chrono::steady_clock::now() >= deadline;
    }

    void build_areas() {
        std::vector<int> visited(instance.n, -1);
        std::vector<int> queue;

        for (int start = 0; start < instance.n; ++start) {
            // Nur vollständige Gebiete verwenden; mindestens eines fertigstellen.
            if (start > 0 && out_of_time())
                break;
            queue.clear();
            queue.push_back(start);
            visited[start] = start;
            std::size_t begin = 0;

            // Eine BFS-Schicht entspricht einer zusätzlichen Kante Entfernung.
            for (int distance = 0; distance < instance.r[start]; ++distance) {
                const std::size_t end = queue.size();
                if (begin == end)
                    break;
                while (begin < end) {
                    const int v = queue[begin++];
                    for (int u : instance.adjacency[v]) {
                        if (visited[u] != start) {
                            visited[u] = start;
                            queue.push_back(u);
                        }
                    }
                }
            }

            areas[start] = queue;
            for (int u : queue)
                origins[u].push_back(start);
            ++prepared;
        }
    }

    int gain(int v, const std::vector<int> &count) const {
        int added = 0;
        for (int u : areas[v]) {
            if (count[u] == 0)
                ++added;
        }
        return added;
    }

    Solution greedy(const std::vector<int> &keep, bool randomized) {
        Solution result;
        std::vector<int> count(instance.n, 0);
        std::vector<bool> selected(instance.n, false);
        std::vector<bool> preferred(instance.n, false);
        std::vector<bool> touched(instance.n, false);
        std::vector<bool> eligible(instance.n, false);

        for (int v : keep)
            preferred[v] = true;

        // Behaltene Stationen zuerst, danach nach zusätzlicher Abdeckung ordnen.
        using Candidate = std::tuple<bool, int, int>;
        std::priority_queue<Candidate> candidates;

        auto touch = [&](int u) {
            if (touched[u])
                return;
            touched[u] = true;
            for (int v : origins[u]) {
                if (!eligible[v]) {
                    eligible[v] = true;
                    candidates.emplace(preferred[v], areas[v].size(), v);
                }
            }
        };

        auto add = [&](int v) {
            selected[v] = true;
            result.nodes.push_back(v);
            for (int u : areas[v]) {
                if (count[u]++ > 0)
                    continue;
                ++result.score;
                touch(u);
                // Auch zwei Gebiete mit einer Kante dazwischen sind verbunden.
                for (int neighbor : instance.adjacency[u])
                    touch(neighbor);
            }
        };

        // Ohne vorhandenes Gebiet darf jede Station den Anfang bilden.
        int start = 0;
        for (int v = 1; v < instance.n; ++v) {
            if (std::make_pair(preferred[v], areas[v].size()) >
                std::make_pair(preferred[start], areas[start].size()))
                start = v;
        }
        if (randomized && keep.empty())
            start = random() % prepared;
        add(start);

        while (result.nodes.size() < static_cast<std::size_t>(instance.k) &&
               result.score < instance.n && !out_of_time()) {
            std::vector<Candidate> choices;
            const int choice_count = randomized ? 3 : 1;

            while (!candidates.empty() && static_cast<int>(choices.size()) < choice_count) {
                const auto [prefer, bound, v] = candidates.top();
                candidates.pop();
                if (selected[v])
                    continue;

                const int added = gain(v, count);
                if (added == 0)
                    continue;
                // Alte Gewinne sind obere Schranken: erst bei Bedarf neu berechnen.
                if (added < bound) {
                    candidates.emplace(prefer, added, v);
                    continue;
                }
                choices.emplace_back(prefer, added, v);
            }

            if (choices.empty())
                break;

            const std::size_t chosen = randomized ? random() % choices.size() : 0;
            add(std::get<2>(choices[chosen]));
            for (std::size_t j = 0; j < choices.size(); ++j) {
                if (j != chosen)
                    candidates.push(choices[j]);
            }
        }

        return result;
    }

    bool connected(const std::vector<int> &count, int start, int score) const {
        std::vector<bool> visited(instance.n, false);
        std::vector<int> queue{start};
        visited[start] = true;

        for (std::size_t i = 0; i < queue.size(); ++i) {
            for (int u : instance.adjacency[queue[i]]) {
                if (count[u] > 0 && !visited[u]) {
                    visited[u] = true;
                    queue.push_back(u);
                }
            }
        }

        return static_cast<int>(queue.size()) == score;
    }

    void local_search(Solution &solution) {
        if (out_of_time())
            return;
        std::vector<int> count(instance.n, 0);
        std::vector<bool> selected(instance.n, false);
        for (int v : solution.nodes) {
            selected[v] = true;
            for (int u : areas[v])
                ++count[u];
        }

        std::vector<int> order(solution.nodes.size());
        std::iota(order.begin(), order.end(), 0);

        // Auf großen Graphen nur einen Teil der Tauschnachbarschaft untersuchen.
        const int trials = instance.n > 20000 ? 8 : 32;
        const int check_limit = instance.n > 20000 ? 8 : 64;
        int checks = 0;

        for (int pass = 0; pass < 3; ++pass) {
            bool improved = false;
            std::shuffle(order.begin(), order.end(), random);
            const int attempts = std::min(trials, static_cast<int>(order.size()));

            for (int i = 0; i < attempts; ++i) {
                if (out_of_time())
                    return;
                const int position = order[i];
                const int old = solution.nodes[position];
                int lost = 0;
                for (int u : areas[old]) {
                    if (--count[u] == 0)
                        ++lost;
                }
                selected[old] = false;

                std::vector<int> replacements;
                if (instance.n <= 200) {
                    replacements.resize(instance.n);
                    std::iota(replacements.begin(), replacements.end(), 0);
                } else {
                    for (int j = 0; j < 128; ++j) {
                        // Hälfte nahe der entfernten Station, Hälfte im ganzen Graphen.
                        const int u = areas[old][random() % areas[old].size()];
                        const auto &nearby = origins[u];
                        replacements.push_back(j % 2 == 0 ? nearby[random() % nearby.size()]
                                                          : random() % instance.n);
                    }
                    std::sort(replacements.begin(), replacements.end());
                    replacements.erase(std::unique(replacements.begin(), replacements.end()),
                                       replacements.end());
                }
                std::shuffle(replacements.begin(), replacements.end(), random);

                int replacement = old;
                for (int v : replacements) {
                    if (out_of_time())
                        break;
                    if (selected[v] || v == old)
                        continue;
                    const int added = gain(v, count);
                    if (added <= lost)
                        continue;

                    for (int u : areas[v])
                        ++count[u];
                    const bool valid = connected(count, v, solution.score - lost + added);
                    ++checks;
                    if (valid) {
                        replacement = v;
                        solution.score += added - lost;
                        improved = true;
                        break;
                    }
                    for (int u : areas[v])
                        --count[u];
                    if (checks >= check_limit)
                        break;
                }

                if (replacement == old) {
                    for (int u : areas[old])
                        ++count[u];
                }
                selected[replacement] = true;
                solution.nodes[position] = replacement;
                if (checks >= check_limit || out_of_time())
                    return;
            }

            if (!improved)
                break;
        }
    }
};
} // namespace

int solve_ils(Instance &instance, int iterations, unsigned int seed, int time_limit) {
    const auto start = std::chrono::steady_clock::now();
    ILS ils(instance, seed, time_limit, start);
    const Solution best = ils.run(iterations);
    instance.solution.assign(instance.n, 0);
    for (int v : best.nodes)
        instance.solution[v] = 1;
    return best.score;
}
