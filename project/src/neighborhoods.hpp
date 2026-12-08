#pragma once

#include "instance.hpp"
#include <queue>
#include <vector>

class Neighborhoods {
  private:
    int n;
    std::vector<std::vector<int>> data;

  public:
    explicit Neighborhoods(const Instance &instance) : n(instance.n), data(instance.n) {
        compute(instance);
    }

    void compute(const Instance &instance) {
        std::vector<int> visited(n, 0);
        int timestamp = 0;

        std::queue<std::pair<int, int>> q;

        for (int source = 0; source < n; ++source) {
            ++timestamp;

            auto &result = data[source];
            result.clear();

            while (!q.empty()) {
                q.pop();
            }

            q.push({source, 0});
            visited[source] = timestamp;

            while (!q.empty()) {
                auto [u, depth] = q.front();
                q.pop();

                result.push_back(u);

                if (depth >= instance.r[source]) {
                    continue;
                }

                for (int v : instance.adjacency[u]) {
                    if (visited[v] != timestamp) {
                        visited[v] = timestamp;
                        q.push({v, depth + 1});
                    }
                }
            }
        }
    }

    const std::vector<int> &operator[](int v) const { return data[v]; }

    int size(int v) const { return static_cast<int>(data[v].size()); }

    int numberOfVertices() const { return n; }
};
