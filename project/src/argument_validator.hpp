#pragma once

#include <ostream>
#include <string>

enum class Mode { Help, Solve, Evaluate };

struct Arguments {
    Mode mode = Mode::Help;
    std::string inputFile;
    std::string outputFile;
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

        // -in und -out dürfen in beiden Reihenfolgen stehen.
        if (argc == 5) {
            const std::string arg1 = argv[1];
            const std::string arg3 = argv[3];

            if ((arg1 == "-in" && arg3 == "-out") || (arg1 == "-out" && arg3 == "-in")) {

                if (std::string(argv[2]).empty() || std::string(argv[4]).empty()) {
                    result.error = "File paths must not be empty.";
                    return result;
                }

                result.arguments.mode = Mode::Solve;

                if (arg1 == "-in") {
                    result.arguments.inputFile = argv[2];
                    result.arguments.outputFile = argv[4];
                } else {
                    result.arguments.outputFile = argv[2];
                    result.arguments.inputFile = argv[4];
                }

                result.valid = true;
                return result;
            }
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

        result.error = "Invalid arguments.";
        return result;
    }

    inline static void printUsage(std::ostream &out, const std::string &programName) {
        out << "Usage:\n"
            << "  " << programName << "\n"
            << "      Display this help message.\n\n"
            << "  " << programName << " -in <input> -out <output>\n"
            << "      Solve the instance and write the solution.\n\n"
            << "  " << programName << " -eval <input>\n"
            << "      Evaluate a given solution.\n";
    }
};
