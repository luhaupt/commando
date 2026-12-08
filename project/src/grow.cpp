#include "commando.hpp"

#include <algorithm>
#include <chrono>
#include <queue>
#include <utility>
#include <vector>

namespace {

// Abstand größer als jede echte Distanz im Graphen.
constexpr int INF = 1000000000;

// Eine Reichweitenkugel. gain zählt nur Knoten, die noch nicht abgedeckt sind.
struct Probe {
    int size = 0;
    int gain = 0;
    bool touches = false;
};

// Höherer Gewinn gewinnt. Bei Gleichstand die kleinere Knotennummer.
struct Item {
    int gain = 0;
    int index = 0;
    int version = 0;

    bool operator<(const Item &other) const {
        if (gain != other.gain)
            return gain < other.gain;
        return index > other.index;
    }
};

// Baut zulässige Auswahlen. Der Zusammenhang gilt für die abgedeckten Knoten,
// nicht für die ausgewählten Stationen.
class Solver {
  public:
    Solver(const Instance &instance, const SolveOptions &options,
           std::chrono::steady_clock::time_point start)
        : inst(instance), n(instance.n), options(options),
          deadline(start + std::chrono::seconds(options.time_limit)),
          hits(n, 0), covered(n, 0), selected(n, 0),
          seen(n, 0), bfs_dist(n, 0), bfs_q(n), dist_to_cover(n, INF), queued(n, 0), ball_size(n, 0),
          best_pick(n, 0) {
        r_max = 0;
        for (int v = 0; v < n; ++v)
            r_max = std::max(r_max, radius_of(v));
    }

    int run(Instance &instance) {
        compute_ball_sizes();
        grow_multistart();

        instance.solution.assign(n, 0);
        if (best_score < 0) {
            // Ein einzelner Knoten ist immer zulässig.
            int vertex = 0;
            for (int v = 1; v < n; ++v) {
                if (ball_size[v] > ball_size[vertex])
                    vertex = v;
            }
            instance.solution[vertex] = 1;
        } else {
            for (int v = 0; v < n; ++v)
                instance.solution[v] = best_pick[v] ? 1 : 0;
        }

        return evaluate(instance);
    }

  private:
    const Instance &inst;
    int n;
    SolveOptions options;
    std::chrono::steady_clock::time_point deadline;
    int prepared = 0;
    int r_max = 0;
    int stamp = 0;
    int covered_count = 0;
    int selected_count = 0;
    int best_score = -1;

    std::vector<int> hits;
    std::vector<char> covered;
    std::vector<char> selected;
    std::vector<int> seen;
    std::vector<int> bfs_dist;
    std::vector<int> bfs_q;
    std::vector<int> dist_to_cover;
    std::vector<char> queued;
    std::vector<int> ball_size;
    std::vector<char> best_pick;
    std::vector<int> front;
    std::priority_queue<Item> heap;

    bool out_of_time() const {
        return options.time_limit > 0 && std::chrono::steady_clock::now() >= deadline;
    }

    int radius_of(int v) const {
        // Länger als n - 1 kann ein kürzester Weg nicht sein.
        const int limit = n > 1 ? n - 1 : 0;
        return std::min(inst.r[v], limit);
    }

    template <class Fn>
    void walk_ball(int source, Fn on_node) {
        if (++stamp == 2147483647) {
            std::fill(seen.begin(), seen.end(), 0);
            stamp = 1;
        }

        int head = 0;
        int tail = 0;
        seen[source] = stamp;
        bfs_dist[source] = 0;
        bfs_q[tail++] = source;
        const int radius = radius_of(source);

        while (head < tail) {
            const int v = bfs_q[head++];
            on_node(v);
            const int d = bfs_dist[v];
            if (d == radius)
                continue;

            for (int nb : inst.adjacency[v]) {
                if (seen[nb] == stamp)
                    continue;
                seen[nb] = stamp;
                bfs_dist[nb] = d + 1;
                bfs_q[tail++] = nb;
            }
        }
    }

    Probe probe(int source) {
        Probe result;
        walk_ball(source, [&](int v) {
            ++result.size;
            if (covered[v]) {
                result.touches = true;
            } else {
                ++result.gain;
            }
            // Ein Nachbar knapp außerhalb der Kugel verbindet die Gebiete ebenfalls.
            if (!result.touches) {
                for (int nb : inst.adjacency[v]) {
                    if (covered[nb]) {
                        result.touches = true;
                        break;
                    }
                }
            }
        });
        return result;
    }

    void reset() {
        std::fill(hits.begin(), hits.end(), 0);
        std::fill(covered.begin(), covered.end(), 0);
        std::fill(selected.begin(), selected.end(), 0);
        std::fill(queued.begin(), queued.end(), 0);
        std::fill(dist_to_cover.begin(), dist_to_cover.end(), INF);
        covered_count = 0;
        selected_count = 0;
        front.clear();
        heap = std::priority_queue<Item>();
    }

    void seed(const std::vector<int> &fresh) {
        front.clear();
        std::size_t head = 0;
        for (int v : fresh) {
            if (dist_to_cover[v] == 0)
                continue;
            dist_to_cover[v] = 0;
            front.push_back(v);
        }

        // Nur Knoten nahe der aktuellen Abdeckung können sie zusammenhängend erweitern.
        while (head < front.size() && !out_of_time()) {
            const int v = front[head++];
            consider(v);
            if (dist_to_cover[v] >= r_max + 1)
                continue;

            for (int nb : inst.adjacency[v]) {
                const int nd = dist_to_cover[v] + 1;
                if (nd <= r_max + 1 && nd < dist_to_cover[nb]) {
                    dist_to_cover[nb] = nd;
                    front.push_back(nb);
                }
            }
        }
    }

    void consider(int v) {
        if (selected[v] || queued[v])
            return;
        // dist(v, Abdeckung) <= r(v) + 1 heißt: die Kugel berührt die Abdeckung.
        if (dist_to_cover[v] > radius_of(v) + 1)
            return;

        queued[v] = 1;
        const Probe result = probe(v);
        if (result.gain > 0 && result.touches)
            heap.push(Item{result.gain, v, covered_count});
    }

    void apply(int source) {
        if (selected[source])
            return;

        std::vector<int> fresh;
        walk_ball(source, [&](int v) {
            if (hits[v]++ == 0) {
                covered[v] = 1;
                ++covered_count;
                fresh.push_back(v);
            }
        });

        selected[source] = 1;
        ++selected_count;
        seed(fresh);
    }

    void compute_ball_sizes() {
        for (int v = 0; v < n; ++v) {
            // Mindestens ein vollständiges Gebiet als zulässige Rückfalllösung.
            if (v > 0 && out_of_time())
                break;
            ball_size[v] = probe(v).size;
            ++prepared;
        }
    }

    int start_count() const {
        if (options.starts > 0)
            return std::min(options.starts, n);
        if (inst.k == 1)
            return 1;
        if (options.time_limit > 0)
            return n;
        // Kleine Graphen sind billig, deshalb alle Startknoten prüfen.
        if (n <= 150)
            return n;
        if (n <= 2000)
            return 8;
        if (n <= 20000)
            return 3;
        return 2;
    }

    void select_loop() {
        while (selected_count < inst.k && !heap.empty() && !out_of_time()) {
            const Item item = heap.top();
            heap.pop();
            if (selected[item.index])
                continue;

            // Der gespeicherte Gewinn stammt von einer kleineren Abdeckung.
            // Wegen Submodularität kann er nur sinken, deshalb reicht CELF.
            if (item.version != covered_count) {
                const Probe result = probe(item.index);
                if (result.gain <= 0 || !result.touches)
                    continue;
                heap.push(Item{result.gain, item.index, covered_count});
                continue;
            }

            if (item.gain <= 0)
                return;
            apply(item.index);
        }
    }

    void remember() {
        if (covered_count <= best_score || covered_count == 0)
            return;
        if (count_components(nullptr, nullptr) != 1)
            return;

        best_score = covered_count;
        best_pick = selected;
    }

    int count_components(std::vector<int> *comp_out, std::vector<int> *sizes_out) {
        std::vector<int> local;
        std::vector<int> &comp = comp_out != nullptr ? *comp_out : local;
        comp.assign(n, -1);
        if (sizes_out != nullptr)
            sizes_out->clear();

        int components = 0;
        for (int start = 0; start < n; ++start) {
            if (!covered[start] || comp[start] != -1)
                continue;

            int head = 0;
            int tail = 0;
            bfs_q[tail++] = start;
            comp[start] = components;
            int size = 0;

            while (head < tail) {
                const int v = bfs_q[head++];
                ++size;
                for (int nb : inst.adjacency[v]) {
                    if (covered[nb] && comp[nb] == -1) {
                        comp[nb] = components;
                        bfs_q[tail++] = nb;
                    }
                }
            }

            if (sizes_out != nullptr)
                sizes_out->push_back(size);
            ++components;
        }
        return components;
    }

    void grow_from(int start) {
        reset();
        apply(start);
        select_loop();
        remember();
    }

    void grow_multistart() {
        std::vector<int> order(prepared);
        for (int v = 0; v < prepared; ++v)
            order[v] = v;

        std::sort(order.begin(), order.end(), [&](int a, int b) {
            if (ball_size[a] != ball_size[b])
                return ball_size[a] > ball_size[b];
            return a < b;
        });

        const int limit = std::min(start_count(), prepared);
        for (int i = 0; i < limit; ++i) {
            if (out_of_time())
                return;
            grow_from(order[i]);
            if (best_score == n)
                return;
        }
    }

};

} // namespace

int solve_grow(Instance &instance, const SolveOptions &options) {
    if (instance.n < 1 || instance.k < 1)
        return -1;

    const auto start = std::chrono::steady_clock::now();
    Solver solver(instance, options, start);
    return solver.run(instance);
}
