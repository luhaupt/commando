#pragma once

#include "instance.hpp"
#include "neighborhood.hpp"
#include <queue>
#include <vector>

class BruteForce {

  private:
    const Instance &instance;
    const Neighborhood &neighborhood;

    std::vector<int> current;
    std::vector<int> best;

    int bestValue = 0;

    bool isConnected(const std::vector<int> &count) const {
        int start = -1;
        int total = 0;

        for (int u = 0; u < instance.n; ++u) {
            if (count[u] > 0) {
                if (start == -1)
                    start = u;

                ++total;
            }
        }

        if (total == 0)
            return true;

        std::vector<char> visited(instance.n, false);
        std::queue<int> q;
        q.push(start);
        visited[start] = true;
        int reached = 0;

        while (!q.empty()) {
            int u = q.front();
            q.pop();
            ++reached;

            for (int v : instance.adjacency[u]) {
                if (count[v] > 0 && !visited[v]) {

                    visited[v] = true;
                    q.push(v);
                }
            }
        }

        return reached == total;
    }

    void evaluate() {
        std::vector<int> count(instance.n, 0);

        for (int v : current) {
            for (int u : neighborhood[v])
                ++count[u];
        }

        if (!isConnected(count))
            return;

        int value = 0;

        for (int x : count)
            value += (x > 0);

        if (value > bestValue) {
            bestValue = value;
            best = current;
        }
    }

    void enumerate(int next) {
        evaluate();

        if (static_cast<int>(current.size()) == instance.k)
            return;

        for (int v = next; v < instance.n; ++v) {
            current.push_back(v);
            enumerate(v + 1);
            current.pop_back();
        }
    }

  public:
    BruteForce(const Instance &instance, const Neighborhood &neighborhood)
        : instance(instance), neighborhood(neighborhood) {}

    void solve() {
        current.clear();
        best.clear();
        bestValue = 0;
        enumerate(0);
    }

    int getBestValue() const { return bestValue; }

    const std::vector<int> &getSolution() const { return best; }
};
