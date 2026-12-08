#include "argument_validator.hpp"
#include "commando.hpp"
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

        // Nur die Berechnung messen, nicht das Lesen und Schreiben.
        const auto start = std::chrono::steady_clock::now();
        const int score = solve(instance, args.iterations, args.seed, args.timeLimit);
        const auto end = std::chrono::steady_clock::now();
        const double seconds = std::chrono::duration<double>(end - start).count();

        if (!Instance::write_solution(args.outputFile, instance))
            return 1;

        // Abdeckung und Laufzeit durch einen Tabulator trennen.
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
