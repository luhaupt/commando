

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

    // Normalize parameters once, rather than checking them in hot loops.
    this->config.maxIterations = std::max(0, this->config.maxIterations);
    this->config.rclSize = std::max(1, this->config.rclSize);
    this->config.maxLocalCandidates = std::max(0, this->config.maxLocalCandidates);
    this->config.perturbationSize = std::max(0, this->config.perturbationSize);
    this->config.worseAcceptanceProbability =
        std::max(0.0, std::min(1.0, this->config.worseAcceptanceProbability));

    if (this->config.useDominance) {
        candidateAllowed = DominancePruner::compute(neighborhoods, config.maxDominanceComparisons);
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
        // Only feasible solutions may become the current solution.
        const bool feasible = coverage.isConnected();
        bool accept = feasible && newValue >= currentValue;

        if (feasible && !accept) {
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
                      << " | Best: " << bestValue << " | Centers: " << bestSolution.size() << '\n';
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
}
;

#endif
