#include "commando.hpp"
#include "heuristics/genetic/GeneticSolver.hpp"

#include <limits>

int solve_genetic(Instance &instance, const SolveOptions &options) {
    GeneticConfig config;
    // Same construction, local search and population settings as lukas-testing.
    config.search.timeLimitSeconds = options.time_limit;
    config.search.rclSize = 4;
    config.search.maxLocalCandidates = 10;
    config.search.perturbationSize = 10;
    config.search.lowLossCenters = 16;
    config.search.maxSwapTries = 6;
    config.search.worseAcceptanceProbability = 0.15;
    config.search.useDominance = false;
    config.search.seed = options.seed;
    config.populationSize = 40;
    config.maxGenerations = options.time_limit > 0 ? std::numeric_limits<int>::max()
                                                 : options.iterations;
    config.timeLimitSeconds = options.time_limit;
    config.initialRclSize = 5;
    config.minDistanceFraction = 0.02;
    config.maxMutations = 3;

    GeneticSolver solver(instance, config);
    solver.solve();
    return solver.getBestValue();
}
