#pragma once

#include "instance.hpp"
#include "neighborhoods.hpp"
#include <vector>

class Coverage {
  private:
    const Instance &instance;
    const Neighborhoods &neighborhoods;

    // Number of selected centers covering each vertex.
    std::vector<int> count;

    // Number of vertices with count[v] > 0.
    int coveredCount = 0;

    // gain[v] = number of uncovered vertices in D(v).
    // Maintained incrementally via reverse neighborhoods.
    std::vector<int> gain;

    // closed[x] = number of covered vertices in N[x].
    // x is in the closed neighborhood of the covered set iff closed[x] > 0.
    std::vector<int> closed;

    // If set, every vertex x whose closed[x] changes from 0 to 1
    // is appended here.
    std::vector<int> *newlyClosed = nullptr;

    // Reusable BFS memory.
    std::vector<int> visited;
    std::vector<int> label;
    std::vector<int> queue;
    std::vector<int> parent;
    std::vector<int> active;
    int timestamp = 0;

    void markCovered(int u) {
        ++coveredCount;

        for (int w : neighborhoods.reverse(u)) {
            --gain[w];
        }

        if (closed[u]++ == 0 && newlyClosed) {
            newlyClosed->push_back(u);
        }

        for (int x : instance.adjacency[u]) {
            if (closed[x]++ == 0 && newlyClosed) {
                newlyClosed->push_back(x);
            }
        }
    }

    void markUncovered(int u) {
        --coveredCount;

        for (int w : neighborhoods.reverse(u)) {
            ++gain[w];
        }

        --closed[u];

        for (int x : instance.adjacency[u]) {
            --closed[x];
        }
    }

    int findRoot(int x) {
        while (parent[x] != x) {
            parent[x] = parent[parent[x]];
            x = parent[x];
        }

        return x;
    }

  public:
    Coverage(const Instance &instance, const Neighborhoods &neighborhoods)
        : instance(instance), neighborhoods(neighborhoods), count(instance.n, 0),
          gain(instance.n, 0), closed(instance.n, 0), visited(instance.n, 0),
          label(instance.n, 0) {
        clear();
    }

    void clear() {
        std::fill(count.begin(), count.end(), 0);
        std::fill(closed.begin(), closed.end(), 0);

        for (int v = 0; v < instance.n; ++v) {
            gain[v] = neighborhoods.size(v);
        }

        coveredCount = 0;
    }

    // Records vertices entering the closed neighborhood of the
    // covered set. Pass nullptr to stop recording.
    void recordNewlyClosed(std::vector<int> *out) { newlyClosed = out; }

    void add(int v) {
        for (int u : neighborhoods[v]) {
            if (count[u]++ == 0) {
                markCovered(u);
            }
        }
    }

    // Optionally collects the vertices that became uncovered.
    void remove(int v, std::vector<int> *uncovered = nullptr) {
        for (int u : neighborhoods[v]) {
            if (--count[u] == 0) {
                markUncovered(u);

                if (uncovered) {
                    uncovered->push_back(u);
                }
            }
        }
    }

    int coveredSize() const { return coveredCount; }

    bool isCovered(int u) const { return count[u] > 0; }

    int coverCount(int u) const { return count[u]; }

    int marginalGain(int v) const { return gain[v]; }

    // Number of vertices only covered by center v.
    int loss(int v) const {
        int result = 0;

        for (int u : neighborhoods[v]) {
            if (count[u] == 1) {
                ++result;
            }
        }

        return result;
    }

    // Checks whether adding D(v) preserves connectivity.
    //
    // Assumes the currently covered set is connected.
    bool canAdd(int v) const {
        if (coveredCount == 0) {
            return true;
        }

        for (int u : neighborhoods[v]) {
            if (closed[u] > 0) {
                return true;
            }
        }

        return false;
    }

    // Checks whether all covered vertices in targets lie in the same
    // component of the covered subgraph.
    //
    // Runs one BFS per target in parallel and merges them when they
    // meet. Stops as soon as all searches have merged (connected) or
    // one search is exhausted without merging (disconnected). Thus a
    // local change usually only explores a small area.
    bool targetsConnected(const std::vector<int> &targets) {
        ++timestamp;

        queue.clear();
        parent.clear();
        active.clear();

        int roots = 0;

        for (int t : targets) {
            if (count[t] == 0 || visited[t] == timestamp) {
                continue;
            }

            visited[t] = timestamp;
            label[t] = roots;
            parent.push_back(roots);
            active.push_back(1);
            queue.push_back(t);
            ++roots;
        }

        if (roots <= 1) {
            return true;
        }

        for (std::size_t head = 0; head < queue.size(); ++head) {
            int u = queue[head];
            int ru = findRoot(label[u]);

            for (int w : instance.adjacency[u]) {
                if (count[w] == 0) {
                    continue;
                }

                if (visited[w] != timestamp) {
                    visited[w] = timestamp;
                    label[w] = ru;
                    ++active[ru];
                    queue.push_back(w);
                    continue;
                }

                int rw = findRoot(label[w]);

                if (rw != ru) {
                    parent[rw] = ru;
                    active[ru] += active[rw];

                    if (--roots == 1) {
                        return true;
                    }
                }
            }

            // This search is exhausted without meeting all others.
            if (--active[ru] == 0) {
                return false;
            }
        }

        return roots == 1;
    }

    // Checks connectivity after some vertices lost their coverage,
    // assuming the covered set was connected before. Every component
    // of the remaining set touches a lost vertex, so it is enough to
    // check the covered neighbors of the lost vertices.
    //
    // extraTargets must contain at least one vertex of every newly
    // added neighborhood.
    bool connectedAfterLoss(const std::vector<int> &lost,
                            const std::vector<int> &extraTargets = {}) {
        std::vector<int> targets = extraTargets;

        for (int u : lost) {
            if (count[u] > 0) {
                continue;
            }

            for (int w : instance.adjacency[u]) {
                if (count[w] > 0) {
                    targets.push_back(w);
                }
            }
        }

        return targetsConnected(targets);
    }

    // Checks connectivity of the induced graph on covered vertices.
    bool isConnected() {
        if (coveredCount == 0) {
            return true;
        }

        ++timestamp;

        int start = -1;

        for (int v = 0; v < instance.n; ++v) {
            if (count[v] > 0) {
                start = v;
                break;
            }
        }

        queue.clear();
        queue.push_back(start);
        visited[start] = timestamp;

        for (std::size_t head = 0; head < queue.size(); ++head) {
            for (int v : instance.adjacency[queue[head]]) {
                if (count[v] > 0 && visited[v] != timestamp) {
                    visited[v] = timestamp;
                    queue.push_back(v);
                }
            }
        }

        return static_cast<int>(queue.size()) == coveredCount;
    }
};
