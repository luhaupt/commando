#ifndef GENETIC_SOLVER_H
#define GENETIC_SOLVER_H

#include "../grasp/GRASPSolver.hpp"

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <queue>
#include <random>
#include <vector>

// ============================================================
// Memetic (genetic) algorithm.
// ============================================================

struct GeneticConfig {
  // Settings for construction, local search and mutation.
  GRASPConfig search;

  int populationSize = 40;

  int maxGenerations = 100000;

  // Stop after this many seconds. 0 means no time limit.
  double timeLimitSeconds = 10.0;

  // RCL size for the initial population. Larger values give
  // more diverse initial solutions.
  int initialRclSize = 5;

  // Minimum number of differing centers between a new child and
  // every population member, as a fraction of k (at least 1).
  double minDistanceFraction = 0.02;

  // Mutations applied to a child that is too close to the
  // population before it is discarded.
  int maxMutations = 3;

  bool verbose = false;
};

class GeneticSolver : public GRASPSolver {
private:
  struct Individual {
    std::vector<int> centers; // Sorted.
    int value;
  };

  GeneticConfig geneticConfig;

  std::vector<Individual> population;

  // Reusable component labels.
  std::vector<int> component;

  static GRASPConfig searchConfig(const GeneticConfig &options) {
    auto search = options.search;
    // The inherited deadline starts before neighborhood preprocessing.
    search.timeLimitSeconds = options.timeLimitSeconds;
    return search;
  }

  Individual currentIndividual() const {
    Individual individual{selected, coverage.coveredSize()};
    std::sort(individual.centers.begin(), individual.centers.end());
    return individual;
  }

  // Number of centers of a that are not in b.
  static int distance(const std::vector<int> &a, const std::vector<int> &b) {
    int common = 0;
    auto i = a.begin();
    auto j = b.begin();

    while (i != a.end() && j != b.end()) {
      if (*i < *j) {
        ++i;
      } else if (*j < *i) {
        ++j;
      } else {
        ++common;
        ++i;
        ++j;
      }
    }

    return static_cast<int>(std::max(a.size(), b.size())) - common;
  }

  int distanceToPopulation(const Individual &individual) const {
    int result = instance.n;

    for (const Individual &member : population) {
      result = std::min(result, distance(individual.centers, member.centers));
    }

    return result;
  }

  int minDistance() const {
    return std::max(
        1, static_cast<int>(geneticConfig.minDistanceFraction * instance.k));
  }

  // --------------------------------------------------------
  // Keep only the centers of the largest connected component
  // of the covered set. Every D(v) is connected, so it lies
  // completely inside one component.
  // --------------------------------------------------------

  void keepLargestComponent() {
    std::fill(component.begin(), component.end(), -1);

    std::vector<int> sizes;
    std::vector<int> queue;

    for (int v : selected) {
      if (component[v] != -1) {
        continue;
      }

      int label = static_cast<int>(sizes.size());
      component[v] = label;
      queue.assign(1, v);

      for (std::size_t head = 0; head < queue.size(); ++head) {
        for (int w : instance.adjacency[queue[head]]) {
          if (coverage.isCovered(w) && component[w] == -1) {
            component[w] = label;
            queue.push_back(w);
          }
        }
      }

      sizes.push_back(static_cast<int>(queue.size()));
    }

    if (sizes.size() <= 1) {
      return;
    }

    int best = static_cast<int>(std::max_element(sizes.begin(), sizes.end()) -
                                sizes.begin());

    std::vector<int> others;

    for (int v : selected) {
      if (component[v] != best) {
        others.push_back(v);
      }
    }

    for (int v : others) {
      removeCenter(v);
    }
  }

  // --------------------------------------------------------
  // Drop centers with the smallest loss until at most k remain.
  //
  // Losses only grow while centers are removed, so a lazy
  // min-heap always yields the current minimum. Centers whose
  // removal would disconnect the covered set are skipped.
  //
  // Returns false if k could not be reached.
  // --------------------------------------------------------

  bool dropToK() {
    using Entry = std::pair<int, int>; // (loss, vertex)
    std::priority_queue<Entry, std::vector<Entry>, std::greater<Entry>> heap;

    for (int v : selected) {
      heap.push({coverage.loss(v), v});
    }

    while (static_cast<int>(selected.size()) > instance.k && !heap.empty() && !timeUp()) {
      auto [loss, v] = heap.top();
      heap.pop();

      int current = coverage.loss(v);

      if (current != loss) {
        heap.push({current, v});
        continue;
      }

      tryRemoveCenter(v);
    }

    return static_cast<int>(selected.size()) <= instance.k;
  }

  // --------------------------------------------------------
  // Merge-drop crossover followed by local search.
  // --------------------------------------------------------

  void crossover(const Individual &a, const Individual &b) {
    std::vector<int> merged;
    std::set_union(a.centers.begin(), a.centers.end(), b.centers.begin(),
                   b.centers.end(), std::back_inserter(merged));

    restoreSolution(merged);
    keepLargestComponent();

    if (!dropToK()) {
      // Fall back to the better parent.
      restoreSolution(a.value >= b.value ? a.centers : b.centers);
      perturb();
    }

    // Refill freed budget.
    randomizedGreedy(1);
    localSearch();
  }

  void constructRandomized() {
    restoreSolution({});
    randomizedGreedy(geneticConfig.initialRclSize);
    localSearch();
  }

  void mutate() {
    perturb();
    localSearch();
  }

  int worstIndex() const {
    int worst = 0;

    for (int i = 1; i < static_cast<int>(population.size()); ++i) {
      if (population[i].value < population[worst].value) {
        worst = i;
      }
    }

    return worst;
  }

  void updateBest(const Individual &individual) {
    if (individual.value > bestValue) {
      bestValue = individual.value;
      bestSolution = individual.centers;
    }
  }

public:
  GeneticSolver(Instance &instance,
                const GeneticConfig &geneticConfig = GeneticConfig())
      : GRASPSolver(instance, searchConfig(geneticConfig)),
        geneticConfig(geneticConfig), component(instance.n, -1) {}

  void solve() {
    bestValue = -1;
    bestSolution.clear();
    population.clear();

    // Initial population: randomized greedy + local search.
    // Near duplicates are mutated, but kept if that fails so the
    // population always reaches its size.
    int size = std::max(2, geneticConfig.populationSize);

    // Even an expired preprocessing budget must yield one feasible individual.
    while (static_cast<int>(population.size()) < size && (population.empty() || !timeUp())) {
      constructRandomized();
      Individual individual = currentIndividual();

      for (int i = 0; i < geneticConfig.maxMutations && !timeUp() &&
                      distanceToPopulation(individual) < minDistance();
           ++i) {
        mutate();
        individual = currentIndividual();
      }

      updateBest(individual);
      population.push_back(std::move(individual));
    }

    int accepted = 0;
    int rejected = 0;

    for (int generation = 0; generation < geneticConfig.maxGenerations && bestValue < instance.n &&
                             population.size() >= 2 && !timeUp();
         ++generation) {

      // Uniform random parent selection.
      std::uniform_int_distribution<int> pick(
          0, static_cast<int>(population.size()) - 1);

      int first = pick(rng);
      int second = pick(rng);

      while (second == first) {
        second = pick(rng);
      }

      crossover(population[first], population[second]);
      Individual child = currentIndividual();

      // Population management: mutate children that are too
      // close to the population.
      for (int i = 0; i < geneticConfig.maxMutations && !timeUp() &&
                      distanceToPopulation(child) < minDistance();
           ++i) {
        mutate();
        child = currentIndividual();
      }

      updateBest(child);

      int worst = worstIndex();

      if (distanceToPopulation(child) >= minDistance() &&
          child.value >= population[worst].value) {
        population[worst] = std::move(child);
        ++accepted;
      } else {
        ++rejected;
      }

      if (geneticConfig.verbose && (generation + 1) % 100 == 0) {
        std::cout << "Generation " << generation + 1 << " | Best: " << bestValue
                  << " | Worst: " << population[worstIndex()].value
                  << " | Accepted: " << accepted << " | Rejected: " << rejected
                  << '\n';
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
};

#endif
