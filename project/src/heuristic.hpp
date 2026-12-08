#pragma once

#include "coverage.hpp"
#include "instance.hpp"
#include "neighborhood.hpp"
#include <algorithm>
#include <iostream>
#include <numeric>
#include <vector>

struct SolverConfig {

    int maxIterations = 100;

    // Maximum number of candidates considered
    // during local search.
    int maxSwapCandidates = 200;

    bool verbose = true;
};

class Solver {

  private:
    Instance &instance;

    Neighborhood neighborhood;
    Coverage coverage;

    SolverConfig config;

    std::vector<int> selected;
    std::vector<char> inSolution;

    int bestValue = 0;

    // ------------------------------------------------
    // Greedy construction
    // ------------------------------------------------

    void greedy() {
        selected.clear();
        std::fill(inSolution.begin(), inSolution.end(), false);
        coverage.clear();

        while (static_cast<int>(selected.size()) < instance.k) {
            int bestCandidate = -1;
            int bestGain = -1;

            for (int v = 0; v < instance.n; ++v) {
                if (inSolution[v])
                    continue;

                if (!coverage.canAdd(v))
                    continue;

                int gain = coverage.marginalGain(v);

                if (gain > bestGain) {
                    bestGain = gain;
                    bestCandidate = v;
                }
            }

            // No feasible candidate remains.
            if (bestCandidate == -1 || bestGain <= 0)
                break;

            selected.push_back(bestCandidate);
            inSolution[bestCandidate] = true;
            coverage.add(bestCandidate);
        }
    }

    // ------------------------------------------------
    // Remove redundant centers
    // ------------------------------------------------

    bool removeRedundant() {
        bool improved = false;

        for (int i = 0; i < static_cast<int>(selected.size());) {
            int v = selected[i];
            coverage.remove(v);

            if (coverage.isConnected()) {
                selected.erase(selected.begin() + i);
                inSolution[v] = false;
                improved = true;
            } else {
                coverage.add(v);
                ++i;
            }
        }

        return improved;
    }

    // ------------------------------------------------
    // 1-for-1 exchange
    // ------------------------------------------------

    bool exchange() {
        int currentValue = coverage.coveredSize();

        // Generate promising candidates based on
        // their current marginal coverage.
        std::vector<std::pair<int, int>> candidates;

        candidates.reserve(instance.n);

        for (int v = 0; v < instance.n; ++v) {
            if (inSolution[v])
                continue;

            int gain = coverage.marginalGain(v);

            if (gain > 0)
                candidates.push_back({gain, v});
        }

        std::sort(candidates.begin(), candidates.end(), std::greater<std::pair<int, int>>());

        if (static_cast<int>(candidates.size()) > config.maxSwapCandidates) {
            candidates.resize(config.maxSwapCandidates);
        }

        // Try replacing selected vertices.
        for (int i = 0; i < static_cast<int>(selected.size()); ++i) {
            int removed = selected[i];
            coverage.remove(removed);

            for (const auto &candidate : candidates) {
                int inserted = candidate.second;

                if (inSolution[inserted])
                    continue;

                coverage.add(inserted);

                int newValue = coverage.coveredSize();
                bool feasible = newValue > currentValue && coverage.isConnected();

                if (feasible) {
                    selected[i] = inserted;
                    inSolution[removed] = false;
                    inSolution[inserted] = true;

                    return true;
                }

                coverage.remove(inserted);
            }

            // Restore original solution.
            coverage.add(removed);
        }

        return false;
    }

    // ------------------------------------------------
    // Save best solution
    // ------------------------------------------------

    void updateBest() {
        int value = coverage.coveredSize();

        if (value > bestValue) {
            bestValue = value;
            instance.solution.assign(instance.n, 0);

            for (int v : selected)
                instance.solution[v] = 1;
        }
    }

    // ------------------------------------------------
    // Iterated Local Search
    // ------------------------------------------------

    void localSearch() {
        updateBest();

        for (int iteration = 0; iteration < config.maxIterations; ++iteration) {
            bool improved = false;

            // First remove redundant centers.
            if (removeRedundant())
                improved = true;

            // Then try 1-for-1 exchanges.
            if (exchange())
                improved = true;

            updateBest();

            if (config.verbose) {
                std::cout << "ILS iteration " << iteration
                          << " | Coverage: " << coverage.coveredSize() << " | Best: " << bestValue
                          << '\n';
            }

            // No improving move found.
            if (!improved)
                break;
        }
    }

  public:
    Solver(Instance &instance, SolverConfig config = SolverConfig())
        : instance(instance), neighborhood(instance), coverage(instance, neighborhood),
          config(config), inSolution(instance.n, false) {}

    // ------------------------------------------------
    // Main entry point
    // ------------------------------------------------

    void solve() {
        if (instance.n == 0 || instance.k <= 0) {
            instance.solution.assign(instance.n, 0);
            return;
        }

        if (config.verbose)
            std::cout << "Starting greedy construction...\n";

        greedy();
        updateBest();

        if (config.verbose) {
            std::cout << "Initial coverage: " << bestValue << '\n';

            std::cout << "Starting local search...\n";
        }

        localSearch();

        if (config.verbose) {
            std::cout << "Final coverage: " << bestValue << '\n';

            std::cout << "Selected centers: "
                      << std::accumulate(instance.solution.begin(), instance.solution.end(), 0)
                      << '\n';
        }
    }

    int getBestValue() const { return bestValue; }
};
