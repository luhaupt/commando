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

    // Reusable BFS memory.
    std::vector<int> visited;
    int timestamp = 0;

  public:
    Coverage(const Instance &instance, const Neighborhoods &neighborhoods)
        : instance(instance), neighborhoods(neighborhoods), count(instance.n, 0),
          visited(instance.n, 0) {}

    void clear() {
        std::fill(count.begin(), count.end(), 0);
        coveredCount = 0;
    }

    void add(int v) {
        for (int u : neighborhoods[v]) {
            if (count[u] == 0) {
                ++coveredCount;
            }

            ++count[u];
        }
    }

    void remove(int v) {
        for (int u : neighborhoods[v]) {
            --count[u];

            if (count[u] == 0) {
                --coveredCount;
            }
        }
    }

    int coveredSize() const { return coveredCount; }

    int marginalGain(int v) const {
        int gain = 0;

        for (int u : neighborhoods[v]) {
            if (count[u] == 0) {
                ++gain;
            }
        }

        return gain;
    }

    // Checks whether adding D(v) preserves connectivity.
    //
    // Assumes the currently covered set is connected.
    bool canAdd(int v) const {
        if (coveredCount == 0) {
            return true;
        }

        for (int u : neighborhoods[v]) {
            if (count[u] > 0) {
                return true;
            }

            for (int w : instance.adjacency[u]) {
                if (count[w] > 0) {
                    return true;
                }
            }
        }

        return false;
    }

    // Checks connectivity of the induced graph on covered vertices.
    bool isConnected() {
        if (coveredCount == 0) {
            return true;
        }

        ++timestamp;

        std::queue<int> q;

        int start = -1;

        for (int v = 0; v < instance.n; ++v) {
            if (count[v] > 0) {
                start = v;
                break;
            }
        }

        if (start == -1) {
            return true;
        }

        q.push(start);
        visited[start] = timestamp;

        int reached = 0;

        while (!q.empty()) {
            int u = q.front();
            q.pop();

            ++reached;

            for (int v : instance.adjacency[u]) {
                if (count[v] > 0 && visited[v] != timestamp) {
                    visited[v] = timestamp;
                    q.push(v);
                }
            }
        }

        return reached == coveredCount;
    }
};
