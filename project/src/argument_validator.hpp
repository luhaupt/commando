#pragma once

#include <charconv>
#include <ostream>
#include <string>

enum class Mode { Help, Solve, Evaluate };

struct Arguments {
    Mode mode = Mode::Help;
    std::string inputFile;
    std::string outputFile;
    int iterations = 10;
    unsigned int seed = 42;
    int timeLimit = 0;
};

struct Result {
    bool valid = false;
    Arguments arguments;
    std::string error;
};

class ArgumentValidator {
  public:
    inline static Result validate(int argc, char *argv[]) {
        Result result;

        // Kein Parameter: Hilfe anzeigen.
        if (argc == 1) {
            result.valid = true;
            result.arguments.mode = Mode::Help;
            return result;
        }

        // -eval braucht nur den Pfad zur Lösungsdatei.
        if (argc == 3 && std::string(argv[1]) == "-eval") {
            if (std::string(argv[2]).empty()) {
                result.error = "Input file path must not be empty.";
                return result;
            }

            result.arguments.mode = Mode::Evaluate;
            result.arguments.inputFile = argv[2];

            result.valid = true;
            return result;
        }

        // Alle Optionen haben einen Wert und dürfen in beliebiger Reihenfolge stehen.
        bool have_iterations = false;
        bool have_seed = false;
        bool have_time = false;
        for (int i = 1; i < argc; i += 2) {
            if (i + 1 == argc || std::string(argv[i + 1]).empty()) {
                result.error = "Missing option value.";
                return result;
            }
            const std::string option = argv[i];
            const std::string value = argv[i + 1];

            if (option == "-in" && result.arguments.inputFile.empty()) {
                result.arguments.inputFile = value;
            } else if (option == "-out" && result.arguments.outputFile.empty()) {
                result.arguments.outputFile = value;
            } else if (option == "-iterations" && !have_iterations) {
                if (!read_number(value, result.arguments.iterations)) {
                    result.error = "Iterations must be an integer between 0 and 2147483647.";
                    return result;
                }
                have_iterations = true;
            } else if (option == "-seed" && !have_seed) {
                if (!read_number(value, result.arguments.seed)) {
                    result.error = "Seed must be an unsigned integer.";
                    return result;
                }
                have_seed = true;
            } else if (option == "-time" && !have_time) {
                if (!read_number(value, result.arguments.timeLimit) ||
                    result.arguments.timeLimit == 0) {
                    result.error = "Time limit must be a positive integer in seconds.";
                    return result;
                }
                have_time = true;
            } else {
                result.error = "Unknown or repeated option: " + option;
                return result;
            }
        }

        if (have_time && have_iterations) {
            result.error = "Use either -iterations or -time, not both.";
            return result;
        }
        if (result.arguments.inputFile.empty() || result.arguments.outputFile.empty()) {
            result.error = "Solving requires -in and -out.";
            return result;
        }
        result.arguments.mode = Mode::Solve;
        result.valid = true;
        return result;
    }

    inline static void printUsage(std::ostream &out, const std::string &programName) {
        out << "Usage:\n"
            << "  " << programName << "\n"
            << "      Display this help message.\n\n"
            << "  " << programName
            << " -in <input> -out <output> [-iterations <number> | -time <seconds>]"
            << " [-seed <number>]\n"
            << "      Solve the instance and write the solution.\n\n"
            << "      Defaults: 10 ILS iterations, seed 42.\n"
            << "      With 0 iterations: greedy construction and local search only.\n\n"
            << "      With -time: search until the time limit instead of counting iterations.\n"
            << "      The current iteration finishes before stopping.\n\n"
            << "  " << programName << " -eval <input>\n"
            << "      Evaluate a given solution.\n";
    }

  private:
    template <typename Number>
    inline static bool read_number(const std::string &text, Number &value) {
        if (text.empty() || text[0] < '0' || text[0] > '9')
            return false;
        const auto result = std::from_chars(text.data(), text.data() + text.size(), value);
        return result.ec == std::errc{} && result.ptr == text.data() + text.size();
    }
};
