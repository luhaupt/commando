#include "commando.hpp"

#include <chrono>
#include <iomanip>
#include <iostream>

int main(int argc, char* argv[]) {
    if (argc == 1) {
        std::cout << "Aufrufe:\n"
                  << "  " << argv[0] << " -in EINGABE -out AUSGABE\n"
                  << "  " << argv[0] << " -eval LOESUNG\n"
                  << "Stand: Loesen und Pruefen sind noch TODOs.\n";
        return 0;
    }

    Instance instance;

    if (argc == 3 && std::string(argv[1]) == "-eval") {
        if (!read_instance(argv[2], instance, true)) return 1;
        int score = evaluate(instance);
        if (score < 0) return 1;
        std::cout << score << '\n';
        return 0;
    }

    std::string input_path;
    std::string output_path;
    if (argc == 5 && std::string(argv[1]) == "-in" && std::string(argv[3]) == "-out") {
        input_path = argv[2];
        output_path = argv[4];
    } else if (argc == 5 && std::string(argv[1]) == "-out" && std::string(argv[3]) == "-in") {
        output_path = argv[2];
        input_path = argv[4];
    } else {
        std::cout << "ERROR: Erwartet wird -in DATEI -out DATEI oder -eval DATEI.\n";
        return 1;
    }

    if (!read_instance(input_path, instance)) return 1;

    auto start = std::chrono::steady_clock::now();
    int score = solve(instance);
    auto end = std::chrono::steady_clock::now();
    double seconds = std::chrono::duration<double>(end - start).count();

    // Bis solve() ergaenzt wird, enthaelt die Datei einen Nullvektor als Platzhalter.
    if (!write_solution(output_path, instance)) return 1;
    std::cout << score << '\t' << std::fixed << std::setprecision(9) << seconds << '\n';
    return 0;
}
