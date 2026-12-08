#include "commando.hpp"
#include "heuristics/grasp/GRASPSolver.hpp"

#include <limits>

int solve_grasp(Instance &instance, const SolveOptions &options) {
    GRASPConfig config;
    // Preserve the tuned parameters from lukas-testing; share the CLI budget and seed.
    config.maxIterations = options.time_limit > 0 ? std::numeric_limits<int>::max()
                                                : options.iterations;
    config.timeLimitSeconds = options.time_limit;
    config.rclSize = 4;
    config.maxLocalCandidates = 10;
    config.perturbationSize = 10;
    config.lowLossCenters = 16;
    config.maxSwapTries = 6;
    config.worseAcceptanceProbability = 0.15;
    config.useDominance = false;
    config.seed = options.seed;

    GRASPSolver solver(instance, config);
    solver.solve();
    return solver.getBestValue();
}
