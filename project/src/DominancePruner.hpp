#include "neighborhoods.hpp"
#include <cstdint>

class DominancePruner {
  public:
    // Returns a boolean vector indicating which centers
    // remain candidates.
    //
    // b is dominated by a if D(b) is a subset of D(a).
    //
    // This is safe because every radius neighborhood D(a)
    // is connected in an undirected, unweighted graph.
    static std::vector<bool> compute(const Neighborhoods &neighborhoods,
                                     std::uint64_t maxComparisons = 1000000) {
        int n = neighborhoods.numberOfVertices();

        std::vector<bool> keep(n, true);

        // Mark array for fast subset tests.
        std::vector<int> mark(n, 0);
        int timestamp = 0;

        std::uint64_t comparisons = 0;

        bool limitReached = false;

        for (int b = 0; b < n && !limitReached; ++b) {
            for (int a = 0; a < n; ++a) {
                if (a == b) {
                    continue;
                }

                int sizeA = neighborhoods.size(a);
                int sizeB = neighborhoods.size(b);

                // A must cover at least as many vertices as B.
                if (sizeA < sizeB) {
                    continue;
                }

                // For equal-sized neighborhoods, only keep
                // the lower-indexed representative.
                if (sizeA == sizeB && a > b) {
                    continue;
                }

                ++comparisons;

                if (maxComparisons != 0 && comparisons > maxComparisons) {
                    limitReached = true;
                    break;
                }

                ++timestamp;

                for (int u : neighborhoods[a]) {
                    mark[u] = timestamp;
                }

                bool subset = true;

                for (int u : neighborhoods[b]) {
                    if (mark[u] != timestamp) {
                        subset = false;
                        break;
                    }
                }

                if (subset) {
                    keep[b] = false;
                    break;
                }
            }
        }

        return keep;
    }
};
