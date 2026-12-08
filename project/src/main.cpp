#include "argument_validator.hpp"
#include "commando.hpp"
#include "heuristics/grasp/GRASPSolver.hpp"
#include "instance.hpp"

#include <chrono>
#include <iomanip>
#include <iostream>

int main(int argc, char *argv[]) {
    // Prüfen, ob die Aufrufparameter stimmen.
    const Result result = ArgumentValidator::validate(argc, argv);

    if (!result.valid) {
        std::cerr << "ERROR: " << result.error << '\n';
        ArgumentValidator::printUsage(std::cerr, argv[0]);
        return 1;
    }

    const Arguments &args = result.arguments;
    Instance instance;

    switch (args.mode) {
    // Eine vorhandene Lösung prüfen.
    case Mode::Evaluate: {
        if (!Instance::read(args.inputFile, instance, true))
            return 1;

        const int score = evaluate(instance);

        if (score < 0)
            return 1;

        std::cout << score << '\n';
        break;
    }

    // Eine neue Lösung berechnen und speichern.
    case Mode::Solve: {
        if (!Instance::read(args.inputFile, instance))
            return 1;

        GRASPConfig config;

        // Baseline before tuning:
        //   maxIterations = 1000, timeLimitSeconds = 0.0, rclSize = 3,
        //   maxLocalCandidates = 10, perturbationSize = 10,
        //   lowLossCenters = 16, maxSwapTries = 3,
        //   worseAcceptanceProbability = 0.15
        //
        // Tuned on 15 instances (all families, n = 541..20000) with
        // 5 + 8 seeds: rclSize = 1 reduces the mean gap to the best known
        // value from 0.40% to 0.10% at the same runtime. maxSwapTries = 6
        // helps slightly; all other parameters had no significant effect.
        config.maxIterations = 20000;
        config.timeLimitSeconds = 30.0;
        config.rclSize = 4;
        config.maxLocalCandidates = 10;
        config.perturbationSize = 10;
        config.lowLossCenters = 16;
        config.maxSwapTries = 6;

        config.worseAcceptanceProbability = 0.15;

        // Enable or disable dominance pruning.
        config.useDominance = false;

        // Set to 0 for a random seed.
        config.seed = 0;

        GRASPSolver solver(instance, config);

        // Nur die Berechnung messen, nicht das Lesen und Schreiben.
        const auto start = std::chrono::steady_clock::now();

        solver.solve();

        const auto end = std::chrono::steady_clock::now();
        const double seconds = std::chrono::duration<double>(end - start).count();

        if (!Instance::write_solution(args.outputFile, instance))
            return 1;

        // Abdeckung und Laufzeit durch einen Tabulator trennen.
        const int score = solver.getBestValue();
        const int cardinality = solver.getCardinality();
        std::cout << cardinality << std::endl;
        std::cout << score << '\t' << std::fixed << std::setprecision(9) << seconds << '\n';
        break;
    }

    // Ohne Parameter die Hilfe anzeigen.
    default: {
        ArgumentValidator::printUsage(std::cout, argv[0]);
        return 0;
    }
    }

    return 0;
}
