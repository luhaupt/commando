#ifndef GRASP_SOLVER_H
#define GRASP_SOLVER_H

#include "../../DominancePruner.hpp"
#include "../../coverage.hpp"
#include "../../instance.hpp"
#include "../../neighborhoods.hpp"

#include <algorithm>
#include <cstdint>
#include <iostream>
#include <random>
#include <vector>

// ============================================================
// Configuration
// ============================================================

struct GRASPConfig {
    int maxIterations = 20;
    int rclSize = 10;

    // Maximum number of candidates examined per selected
    // vertex during local search.
    int maxLocalCandidates = 50;

    // Number of centers we try to remove during perturbation.
    int perturbationSize = 5;

    // Probability of accepting a worse perturbed solution.
    double worseAcceptanceProbability = 0.15;

    // Optional dominance pruning.
    bool useDominance = false;

    bool requireExactlyK = true;

    // Maximum number of dominance comparisons.
    // 0 means unlimited.
    std::uint64_t maxDominanceComparisons = 1000000;

    // 0 means use a random seed.
    std::uint32_t seed = 0;

    bool verbose = false;
};

// ============================================================
// GRASP + Iterated Local Search
// ============================================================

class GRASPSolver {
  private:
    struct Candidate {
        int vertex;
        int gain;
    };

    Instance &instance;

    Neighborhoods neighborhoods;
    Coverage coverage;

    GRASPConfig config;
    std::mt19937 rng;

    // Candidates remaining after optional dominance pruning.
    std::vector<bool> candidateAllowed;

    // Current solution.
    std::vector<int> selected;
    std::vector<bool> inSolution;

    // Best solution found.
    std::vector<int> bestSolution;
    int bestValue = -1;

    // --------------------------------------------------------
    // Rebuild coverage from a solution.
    // --------------------------------------------------------

    void rebuildCoverage(const std::vector<int> &solution) {
        coverage.clear();

        for (int v : solution) {
            coverage.add(v);
        }
    }

    // --------------------------------------------------------
    // Randomized greedy construction.
    //
    // Extends the current solution until the budget is reached
    // or no feasible candidate with positive marginal gain exists.
    // --------------------------------------------------------

    void randomizedGreedy() {
        while (static_cast<int>(selected.size()) < instance.k) {
            std::vector<Candidate> candidates;

            // First: collect feasible candidates with positive gain.
            for (int v = 0; v < instance.n; ++v) {
                if (!candidateAllowed[v] || inSolution[v]) {
                    continue;
                }

                if (!coverage.canAdd(v)) {
                    continue;
                }

                int gain = coverage.marginalGain(v);

                if (gain > 0) {
                    candidates.push_back({v, gain});
                }
            }

            // If positive-gain candidates exist, use randomized greedy.
            if (!candidates.empty()) {
                int limit = std::min(config.rclSize, static_cast<int>(candidates.size()));

                std::partial_sort(
                    candidates.begin(), candidates.begin() + limit, candidates.end(),
                    [](const Candidate &a, const Candidate &b) { return a.gain > b.gain; });

                std::uniform_int_distribution<int> distribution(0, limit - 1);

                int chosen = candidates[distribution(rng)].vertex;

                selected.push_back(chosen);
                inSolution[chosen] = true;
                coverage.add(chosen);

                continue;
            }

            // No positive-gain candidate remains.
            // If exactly k centers are required, try zero-gain candidates.
            if (!config.requireExactlyK) {
                break;
            }

            std::vector<int> zeroGainCandidates;

            for (int v = 0; v < instance.n; ++v) {
                if (inSolution[v]) {
                    continue;
                }

                if (coverage.marginalGain(v) != 0) {
                    continue;
                }

                if (!coverage.canAdd(v)) {
                    continue;
                }

                zeroGainCandidates.push_back(v);
            }

            if (zeroGainCandidates.empty()) {
                break;
            }

            std::uniform_int_distribution<int> distribution(
                0, static_cast<int>(zeroGainCandidates.size()) - 1);

            int chosen = zeroGainCandidates[distribution(rng)];

            selected.push_back(chosen);
            inSolution[chosen] = true;
            coverage.add(chosen);
        }
    }

    void constructFromScratch() {
        selected.clear();

        std::fill(inSolution.begin(), inSolution.end(), false);

        coverage.clear();

        randomizedGreedy();
    }

    // --------------------------------------------------------
    // Remove redundant centers.
    //
    // A center is redundant if removing it:
    // 1. Does not reduce coverage.
    // 2. Preserves connectivity.
    // --------------------------------------------------------

    bool removeRedundant() {
        bool changed = false;

        for (int i = 0; i < static_cast<int>(selected.size());) {
            int v = selected[i];
            int oldValue = coverage.coveredSize();

            coverage.remove(v);
            inSolution[v] = false;

            bool feasible = coverage.isConnected() && coverage.coveredSize() == oldValue;

            if (feasible) {
                selected.erase(selected.begin() + i);
                changed = true;
            } else {
                coverage.add(v);
                inSolution[v] = true;
                ++i;
            }
        }

        return changed;
    }

    // --------------------------------------------------------
    // Get promising candidates for local search.
    //
    // Candidates are ranked by marginal coverage.
    // --------------------------------------------------------

    std::vector<Candidate> getLocalCandidates() {
        std::vector<Candidate> candidates;
        candidates.reserve(instance.n);

        for (int v = 0; v < instance.n; ++v) {
            if (!candidateAllowed[v] || inSolution[v]) {
                continue;
            }

            candidates.push_back({v, coverage.marginalGain(v)});
        }

        int limit = std::min(config.maxLocalCandidates, static_cast<int>(candidates.size()));

        if (limit == 0) {
            return {};
        }

        std::partial_sort(candidates.begin(), candidates.begin() + limit, candidates.end(),
                          [](const Candidate &a, const Candidate &b) { return a.gain > b.gain; });

        candidates.resize(limit);

        return candidates;
    }

    // --------------------------------------------------------
    // 1-for-1 exchange.
    //
    // Replace one selected center with an unselected candidate.
    // Accept only strictly improving feasible solutions.
    // --------------------------------------------------------

    bool oneForOneExchange() {
        bool improved = false;

        while (!selected.empty()) {
            int currentValue = coverage.coveredSize();

            int bestValueForExchange = currentValue;
            int bestIndex = -1;
            int bestCandidate = -1;

            for (int i = 0; i < static_cast<int>(selected.size()); ++i) {
                int oldVertex = selected[i];

                // Temporarily remove the old center.
                coverage.remove(oldVertex);
                inSolution[oldVertex] = false;

                // The remaining coverage may be disconnected.
                // That is okay temporarily: we test the complete
                // replacement solution below.
                auto candidates = getLocalCandidates();

                for (const Candidate &candidate : candidates) {
                    int v = candidate.vertex;

                    coverage.add(v);

                    bool connected = coverage.isConnected();

                    int value = coverage.coveredSize();

                    if (connected && value > bestValueForExchange) {
                        bestValueForExchange = value;
                        bestIndex = i;
                        bestCandidate = v;
                    }

                    coverage.remove(v);
                }

                // Restore original solution.
                coverage.add(oldVertex);
                inSolution[oldVertex] = true;
            }

            if (bestIndex == -1) {
                break;
            }

            // Apply the best exchange.
            int oldVertex = selected[bestIndex];

            coverage.remove(oldVertex);
            inSolution[oldVertex] = false;

            selected[bestIndex] = bestCandidate;

            coverage.add(bestCandidate);
            inSolution[bestCandidate] = true;

            improved = true;
        }

        return improved;
    }

    // --------------------------------------------------------
    // Local search.
    // --------------------------------------------------------

    void localSearch() {
        bool changed;

        do {
            changed = false;

            if (removeRedundant()) {
                changed = true;
            }

            if (oneForOneExchange()) {
                changed = true;
            }

        } while (changed);
    }

    // --------------------------------------------------------
    // Perturbation.
    //
    // Randomly remove centers, but only when connectivity
    // of the remaining covered set is preserved.
    //
    // Then reconstruct greedily.
    // --------------------------------------------------------

    void perturb() {
        if (selected.empty()) {
            constructFromScratch();
            return;
        }

        std::vector<int> order = selected;
        std::shuffle(order.begin(), order.end(), rng);

        int removed = 0;

        for (int v : order) {
            if (removed >= config.perturbationSize) {
                break;
            }

            coverage.remove(v);
            inSolution[v] = false;

            if (coverage.isConnected()) {
                auto it = std::find(selected.begin(), selected.end(), v);

                if (it != selected.end()) {
                    selected.erase(it);
                }

                ++removed;
            } else {
                // Undo removal.
                coverage.add(v);
                inSolution[v] = true;
            }
        }

        // If no valid perturbation was possible, restart.
        if (removed == 0) {
            constructFromScratch();
            return;
        }

        // Extend the perturbed solution.
        randomizedGreedy();
    }

    // --------------------------------------------------------
    // Save best feasible solution.
    // --------------------------------------------------------

    void updateBestSolution() {
        if (!coverage.isConnected()) {
            return;
        }

        int value = coverage.coveredSize();

        if (value > bestValue) {
            bestValue = value;
            bestSolution = selected;
        }
    }

    // --------------------------------------------------------
    // Restore a previously stored solution.
    // --------------------------------------------------------

    void restoreSolution(const std::vector<int> &solution) {
        selected = solution;

        std::fill(inSolution.begin(), inSolution.end(), false);

        for (int v : selected) {
            inSolution[v] = true;
        }

        rebuildCoverage(selected);
    }

  public:
    // --------------------------------------------------------
    // Constructor.
    // --------------------------------------------------------

    GRASPSolver(Instance &instance, const GRASPConfig &config = GRASPConfig())
        : instance(instance), neighborhoods(instance), coverage(instance, neighborhoods),
          config(config), rng(config.seed == 0 ? std::random_device{}() : config.seed),
          candidateAllowed(instance.n, true), inSolution(instance.n, false) {

        if (config.useDominance) {
            candidateAllowed =
                DominancePruner::compute(neighborhoods, config.maxDominanceComparisons);
        }
    }

    // --------------------------------------------------------
    // Main algorithm: GRASP + ILS.
    // --------------------------------------------------------

    void solve() {
        bestValue = -1;
        bestSolution.clear();

        // Initial randomized greedy solution.
        constructFromScratch();
        localSearch();
        updateBestSolution();

        int currentValue = coverage.coveredSize();

        for (int iteration = 0; iteration < config.maxIterations; ++iteration) {

            std::vector<int> previousSolution = selected;

            // Perturb and reconstruct.
            perturb();

            // Improve the new solution.
            localSearch();

            int newValue = coverage.coveredSize();

            updateBestSolution();

            // Accept improvements unconditionally.
            // Occasionally accept worse solutions to diversify.
            bool accept = newValue >= currentValue;

            if (!accept) {
                std::bernoulli_distribution distribution(config.worseAcceptanceProbability);

                accept = distribution(rng);
            }

            if (accept) {
                currentValue = newValue;
            } else {
                restoreSolution(previousSolution);
            }

            if (config.verbose) {
                std::cout << "Iteration " << iteration + 1 << " | Current: " << currentValue
                          << " | Best: " << bestValue << " | Centers: " << bestSolution.size()
                          << '\n';
            }
        }

        // Store the best solution in Instance.
        instance.solution.assign(instance.n, 0);

        for (int v : bestSolution) {
            instance.solution[v] = 1;
        }
    }

    int getBestValue() const { return bestValue; }

    int getCardinality() const { return static_cast<int>(bestSolution.size()); }

    const std::vector<int> &getBestSolution() const { return bestSolution; }
};

#endif
