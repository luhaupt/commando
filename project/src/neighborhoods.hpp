#pragma once

#include "instance.hpp"
#include <chrono>
#include <queue>
#include <vector>

class Neighborhoods {
  private:
    int n;
    std::vector<std::vector<int>> data;

    // reverse[u] = all centers w with u in D(w).
    std::vector<std::vector<int>> reverseData;

  public:
    explicit Neighborhoods(const Instance &instance,
                          std::chrono::steady_clock::time_point deadline =
                              std::chrono::steady_clock::time_point::max())
        : n(instance.n), data(instance.n), reverseData(instance.n) {
        compute(instance, deadline);
    }

    void compute(const Instance &instance,
                 std::chrono::steady_clock::time_point deadline =
                     std::chrono::steady_clock::time_point::max()) {
        for (auto &area : data)
            area.clear();
        std::vector<int> visited(n, 0);
        int timestamp = 0;

        std::queue<std::pair<int, int>> q;

        for (int source = 0; source < n; ++source) {
            // Finish at least one full neighborhood to retain a feasible fallback.
            if (source > 0 && deadline != std::chrono::steady_clock::time_point::max() &&
                std::chrono::steady_clock::now() >= deadline)
                break;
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

        std::vector<int> reverseSize(n, 0);

        for (int source = 0; source < n; ++source) {
            for (int u : data[source]) {
                ++reverseSize[u];
            }
        }

        for (int u = 0; u < n; ++u) {
            reverseData[u].clear();
            reverseData[u].reserve(reverseSize[u]);
        }

        for (int source = 0; source < n; ++source) {
            for (int u : data[source]) {
                reverseData[u].push_back(source);
            }
        }
    }

    const std::vector<int> &operator[](int v) const { return data[v]; }

    int size(int v) const { return static_cast<int>(data[v].size()); }

    // All centers whose neighborhood contains u.
    const std::vector<int> &reverse(int u) const { return reverseData[u]; }

    int numberOfVertices() const { return n; }
};
