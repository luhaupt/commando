#ifndef GRASP_SOLVER_H
#define GRASP_SOLVER_H

#include "../../DominancePruner.hpp"
#include "../../coverage.hpp"
#include "../../instance.hpp"
#include "../../neighborhoods.hpp"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <random>
#include <vector>

// ============================================================
// Configuration
// ============================================================

struct GRASPConfig {
  int maxIterations = 20;

  // Stop after this many seconds. 0 means no time limit.
  double timeLimitSeconds = 0.0;

  int rclSize = 10;

  // Number of candidates examined per local search pass.
  int maxLocalCandidates = 50;

  // Number of centers with the smallest loss that are considered
  // as exchange partners for every candidate.
  int lowLossCenters = 16;

  // Maximum number of connectivity checks per candidate.
  int maxSwapTries = 3;

  // Number of centers we try to remove during perturbation.
  int perturbationSize = 5;

  // Probability of accepting a worse perturbed solution.
  double worseAcceptanceProbability = 0.15;

  // Optional dominance pruning.
  bool useDominance = false;

  // Pad the final solution with zero-gain centers up to k.
  bool requireExactlyK = false;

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
protected:
  struct Candidate {
    int vertex;
    int gain;
  };

  struct HeapEntry {
    int gain;
    std::uint32_t tieBreak;
    int vertex;

    bool operator<(const HeapEntry &other) const {
      if (gain != other.gain) {
        return gain < other.gain;
      }

      return tieBreak < other.tieBreak;
    }
  };

  Instance &instance;

  // Start the budget before neighborhood preprocessing, as for Grow and ILS.
  const std::chrono::steady_clock::time_point deadline;

  Neighborhoods neighborhoods;
  Coverage coverage;

  GRASPConfig config;
  std::mt19937 rng;

  // Candidates remaining after optional dominance pruning.
  std::vector<bool> candidateAllowed;

  // Current solution.
  std::vector<int> selected;
  std::vector<int> position; // Index in selected, -1 if not selected.

  // Best solution found.
  std::vector<int> bestSolution;
  int bestValue = -1;

  // Reusable memory.
  std::vector<int> mark;
  int markStamp = 0;
  std::vector<int> scratch;

  bool timeUp() const {
    return deadline != std::chrono::steady_clock::time_point::max() &&
           std::chrono::steady_clock::now() >= deadline;
  }

  bool inSolution(int v) const { return position[v] >= 0; }

  void addCenter(int v) {
    position[v] = static_cast<int>(selected.size());
    selected.push_back(v);
    coverage.add(v);
  }

  void removeCenter(int v, std::vector<int> *uncovered = nullptr) {
    int i = position[v];
    int last = selected.back();

    selected[i] = last;
    position[last] = i;
    selected.pop_back();
    position[v] = -1;

    coverage.remove(v, uncovered);
  }

  // Removes v if the covered set stays connected.
  bool tryRemoveCenter(int v) {
    scratch.clear();
    removeCenter(v, &scratch);

    if (coverage.connectedAfterLoss(scratch)) {
      return true;
    }

    addCenter(v);
    return false;
  }

  // --------------------------------------------------------
  // Randomized greedy construction.
  //
  // Extends the current solution until the budget is reached
  // or no feasible candidate with positive marginal gain exists.
  //
  // Gains are maintained by Coverage and only decrease while
  // centers are added, so a lazy max-heap yields the best
  // candidates. A vertex enters the heap once its neighborhood
  // touches the closed neighborhood of the covered set.
  // --------------------------------------------------------

  void randomizedGreedy(int rclSize) {
    if (static_cast<int>(selected.size()) >= instance.k) {
      return;
    }

    if (timeUp()) {
      if (selected.empty()) {
        int best = 0;
        for (int v = 1; v < instance.n; ++v)
          if (coverage.marginalGain(v) > coverage.marginalGain(best))
            best = v;
        addCenter(best);
      }
      return;
    }

    ++markStamp;

    std::vector<HeapEntry> heap;

    auto push = [&](int v) {
      if (!candidateAllowed[v] || inSolution(v) || mark[v] == markStamp ||
          coverage.marginalGain(v) <= 0) {
        return;
      }

      mark[v] = markStamp;
      heap.push_back(
          {coverage.marginalGain(v), static_cast<std::uint32_t>(rng()), v});
      std::push_heap(heap.begin(), heap.end());
    };

    bool empty = coverage.coveredSize() == 0;

    for (int v = 0; v < instance.n; ++v) {
      if (coverage.marginalGain(v) > 0 && (empty || coverage.canAdd(v))) {
        push(v);
      }
    }

    std::vector<int> newlyClosed;
    std::vector<HeapEntry> rcl;

    coverage.recordNewlyClosed(&newlyClosed);

    while (static_cast<int>(selected.size()) < instance.k &&
           (selected.empty() || !timeUp())) {
      rcl.clear();

      while (!heap.empty() && static_cast<int>(rcl.size()) < rclSize) {
        std::pop_heap(heap.begin(), heap.end());
        HeapEntry entry = heap.back();
        heap.pop_back();

        int v = entry.vertex;
        int gain = coverage.marginalGain(v);

        // Dropped entries are pushed again once D(v) touches
        // the covered set.
        if (inSolution(v) || gain <= 0 || !coverage.canAdd(v)) {
          mark[v] = 0;
          continue;
        }

        // Stale entry: reinsert with its current gain.
        if (gain != entry.gain) {
          entry.gain = gain;
          heap.push_back(entry);
          std::push_heap(heap.begin(), heap.end());
          continue;
        }

        rcl.push_back(entry);
      }

      if (rcl.empty()) {
        break;
      }

      std::uniform_int_distribution<int> distribution(
          0, static_cast<int>(rcl.size()) - 1);
      int chosenIndex = distribution(rng);

      for (int i = 0; i < static_cast<int>(rcl.size()); ++i) {
        if (i != chosenIndex) {
          heap.push_back(rcl[i]);
          std::push_heap(heap.begin(), heap.end());
        }
      }

      int chosen = rcl[chosenIndex].vertex;
      mark[chosen] = 0;
      addCenter(chosen);

      // New candidates whose neighborhood now touches the
      // covered set.
      for (int x : newlyClosed) {
        for (int w : neighborhoods.reverse(x)) {
          push(w);
        }
      }

      newlyClosed.clear();
    }

    coverage.recordNewlyClosed(nullptr);
  }

  void constructFromScratch() {
    for (int v : selected) {
      position[v] = -1;
    }

    selected.clear();
    coverage.clear();

    randomizedGreedy(config.rclSize);
  }

  // --------------------------------------------------------
  // Remove redundant centers.
  //
  // A center is redundant if removing it does not reduce
  // coverage. Then the covered set does not change, so
  // connectivity is preserved automatically.
  // --------------------------------------------------------

  bool removeRedundant() {
    bool changed = false;

    for (int i = static_cast<int>(selected.size()) - 1; i >= 0; --i) {
      if (i >= static_cast<int>(selected.size())) {
        continue;
      }

      int v = selected[i];

      if (selected.size() > 1 && coverage.loss(v) == 0) {
        removeCenter(v);
        changed = true;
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

    for (int v = 0; v < instance.n; ++v) {
      if (!candidateAllowed[v] || inSolution(v)) {
        continue;
      }

      int gain = coverage.marginalGain(v);

      if (gain > 0) {
        candidates.push_back({v, gain});
      }
    }

    int limit = std::min(config.maxLocalCandidates,
                         static_cast<int>(candidates.size()));

    std::shuffle(candidates.begin(), candidates.end(), rng);
    std::partial_sort(
        candidates.begin(), candidates.begin() + limit, candidates.end(),
        [](const Candidate &a, const Candidate &b) { return a.gain > b.gain; });

    candidates.resize(limit);

    return candidates;
  }

  // Centers with the smallest loss.
  std::vector<int> getLowLossCenters() {
    std::vector<Candidate> centers;
    centers.reserve(selected.size());

    for (int v : selected) {
      centers.push_back({v, coverage.loss(v)});
    }

    int limit =
        std::min(config.lowLossCenters, static_cast<int>(centers.size()));

    std::partial_sort(
        centers.begin(), centers.begin() + limit, centers.end(),
        [](const Candidate &a, const Candidate &b) { return a.gain < b.gain; });

    std::vector<int> result;

    for (int i = 0; i < limit; ++i) {
      result.push_back(centers[i].vertex);
    }

    return result;
  }

  // Change in coverage when replacing center out by vertex in.
  int exchangeDelta(int out, int in) {
    ++markStamp;

    int loss = 0;

    for (int u : neighborhoods[out]) {
      if (coverage.coverCount(u) == 1) {
        mark[u] = markStamp;
        ++loss;
      }
    }

    int gain = 0;

    for (int u : neighborhoods[in]) {
      if (!coverage.isCovered(u) || mark[u] == markStamp) {
        ++gain;
      }
    }

    return gain - loss;
  }

  // Replaces out by in if the result is connected.
  bool tryExchange(int out, int in) {
    scratch.clear();
    removeCenter(out, &scratch);

    bool connected;

    if (scratch.empty()) {
      // Covered set unchanged: D(in) only needs to touch it.
      connected = coverage.canAdd(in);
      addCenter(in);
    } else {
      addCenter(in);
      connected = coverage.connectedAfterLoss(scratch, {in});
    }

    if (connected) {
      return true;
    }

    removeCenter(in);
    addCenter(out);
    return false;
  }

  // --------------------------------------------------------
  // 1-for-1 exchange.
  //
  // For promising candidates, try to replace a selected center.
  // Exchange partners are centers with a small loss and centers
  // overlapping the candidate's neighborhood. Accept the first
  // strictly improving connected exchange.
  // --------------------------------------------------------

  bool oneForOneExchange() {
    if (timeUp())
      return false;
    bool improved = false;

    auto candidates = getLocalCandidates();
    auto lowLoss = getLowLossCenters();

    std::vector<int> partners;
    std::vector<Candidate> exchanges;

    for (const Candidate &candidate : candidates) {
      if (timeUp())
        break;
      int v = candidate.vertex;

      if (inSolution(v) || coverage.marginalGain(v) == 0) {
        continue;
      }

      partners.clear();

      for (int c : lowLoss) {
        if (inSolution(c)) {
          partners.push_back(c);
        }
      }

      // Centers that exclusively cover a vertex of D(v).
      for (int u : neighborhoods[v]) {
        if (coverage.coverCount(u) != 1) {
          continue;
        }

        for (int c : neighborhoods.reverse(u)) {
          if (inSolution(c)) {
            partners.push_back(c);
            break;
          }
        }
      }

      std::sort(partners.begin(), partners.end());
      partners.erase(std::unique(partners.begin(), partners.end()),
                     partners.end());

      exchanges.clear();

      for (int c : partners) {
        if (timeUp())
          break;
        int delta = exchangeDelta(c, v);

        if (delta > 0) {
          exchanges.push_back({c, delta});
        }
      }

      std::sort(exchanges.begin(), exchanges.end(),
                [](const Candidate &a, const Candidate &b) {
                  return a.gain > b.gain;
                });

      int tries =
          std::min(config.maxSwapTries, static_cast<int>(exchanges.size()));

      for (int i = 0; i < tries; ++i) {
        if (timeUp())
          break;
        if (tryExchange(exchanges[i].vertex, v)) {
          improved = true;
          break;
        }
      }
    }

    return improved;
  }

  // --------------------------------------------------------
  // Local search.
  // --------------------------------------------------------

  void localSearch() {
    if (timeUp())
      return;
    bool changed;

    do {
      changed = false;

      // Freed budget is refilled greedily.
      if (removeRedundant()) {
        randomizedGreedy(1);
      }

      if (oneForOneExchange()) {
        changed = true;
      }

    } while (changed && !timeUp());
  }

  // --------------------------------------------------------
  // Perturbation.
  //
  // Pick a random center and remove centers close to it, but
  // only when connectivity of the remaining covered set is
  // preserved. Then reconstruct greedily.
  // --------------------------------------------------------

  void perturb() {
    if (timeUp())
      return;
    if (selected.empty()) {
      constructFromScratch();
      return;
    }

    std::uniform_int_distribution<int> distribution(
        0, static_cast<int>(selected.size()) - 1);
    int start = selected[distribution(rng)];

    // Collect centers in BFS order around start.
    std::vector<int> order;
    std::vector<int> queue = {start};

    ++markStamp;
    mark[start] = markStamp;

    int limit = 4 * config.perturbationSize;

    for (std::size_t head = 0;
         head < queue.size() && static_cast<int>(order.size()) < limit && !timeUp();
         ++head) {
      int u = queue[head];

      if (inSolution(u)) {
        order.push_back(u);
      }

      for (int w : instance.adjacency[u]) {
        if (coverage.isCovered(w) && mark[w] != markStamp) {
          mark[w] = markStamp;
          queue.push_back(w);
        }
      }
    }

    int removed = 0;

    for (int v : order) {
      if (removed >= config.perturbationSize || selected.size() <= 1 || timeUp()) {
        break;
      }

      if (tryRemoveCenter(v)) {
        ++removed;
      }
    }

    // If no valid perturbation was possible, restart.
    if (removed == 0) {
      constructFromScratch();
      return;
    }

    // Extend the perturbed solution.
    randomizedGreedy(config.rclSize);
  }

  // --------------------------------------------------------
  // Save best feasible solution.
  //
  // All moves preserve connectivity, so no check is needed.
  // --------------------------------------------------------

  void updateBestSolution() {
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
    for (int v : selected) {
      position[v] = -1;
    }

    selected.clear();
    coverage.clear();

    for (int v : solution) {
      addCenter(v);
    }
  }

  // --------------------------------------------------------
  // Fill up to k centers with zero-gain centers. Any covered
  // vertex works because D(v) contains v.
  // --------------------------------------------------------

  void padToK() {
    for (int v = 0;
         v < instance.n && static_cast<int>(selected.size()) < instance.k;
         ++v) {
      if (!inSolution(v) && coverage.isCovered(v)) {
        addCenter(v);
      }
    }
  }

public:
  // --------------------------------------------------------
  // Constructor.
  // --------------------------------------------------------

  GRASPSolver(Instance &instance, const GRASPConfig &config = GRASPConfig())
      : instance(instance),
        deadline(config.timeLimitSeconds > 0.0
                     ? std::chrono::steady_clock::now() +
                           std::chrono::duration_cast<std::chrono::steady_clock::duration>(
                               std::chrono::duration<double>(config.timeLimitSeconds))
                     : std::chrono::steady_clock::time_point::max()),
        neighborhoods(instance, deadline),
        coverage(instance, neighborhoods), config(config),
        rng(config.seed == 0 ? std::random_device{}() : config.seed),
        candidateAllowed(instance.n, true), position(instance.n, -1),
        mark(instance.n, 0) {

    if (config.useDominance) {
      candidateAllowed = DominancePruner::compute(
          neighborhoods, config.maxDominanceComparisons);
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

    for (int iteration = 0; iteration < config.maxIterations && !timeUp() && bestValue < instance.n;
         ++iteration) {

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
        std::bernoulli_distribution distribution(
            config.worseAcceptanceProbability);

        accept = distribution(rng);
      }

      if (accept) {
        currentValue = newValue;
      } else {
        restoreSolution(previousSolution);
      }

      if (config.verbose) {
        std::cout << "Iteration " << iteration + 1
                  << " | Current: " << currentValue << " | Best: " << bestValue
                  << " | Centers: " << bestSolution.size() << '\n';
      }
    }

    restoreSolution(bestSolution);

    if (config.requireExactlyK) {
      padToK();
      bestSolution = selected;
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
