#pragma once

#include "commando.hpp"

#include <charconv>
#include <ostream>
#include <string>

enum class Mode { Help, Solve, Evaluate };

struct Arguments {
    Mode mode = Mode::Help;
    std::string inputFile;
    std::string outputFile;
    SolveOptions options;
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

        bool has_in = false;
        bool has_out = false;
        bool has_eval = false;
        bool algo_set = false;
        bool have_starts = false;
        bool have_iterations = false;
        bool have_seed = false;
        bool have_time = false;

        for (int i = 1; i < argc; ++i) {
            const std::string arg = argv[i];

            // Compatibility with the genetic-algorithm switch from lukas-testing.
            if (arg == "-ga") {
                if (algo_set) {
                    result.error = "Use either -algo or -ga, not both.";
                    return result;
                }
                algo_set = true;
                result.arguments.options.algorithm = Algorithm::Genetic;
                continue;
            }

            if (arg != "-in" && arg != "-out" && arg != "-eval" && arg != "-algo" &&
                arg != "-starts" && arg != "-iterations" && arg != "-seed" && arg != "-time") {
                result.error = "Unknown option: " + arg;
                return result;
            }
            if (i + 1 >= argc || std::string(argv[i + 1]).empty()) {
                result.error = "Missing value for " + arg + ".";
                return result;
            }

            const std::string value = argv[++i];
            SolveOptions &options = result.arguments.options;

            if (arg == "-in") {
                if (has_in) {
                    result.error = "Option -in given more than once.";
                    return result;
                }
                has_in = true;
                result.arguments.inputFile = value;
            } else if (arg == "-out") {
                if (has_out) {
                    result.error = "Option -out given more than once.";
                    return result;
                }
                has_out = true;
                result.arguments.outputFile = value;
            } else if (arg == "-eval") {
                if (has_eval) {
                    result.error = "Option -eval given more than once.";
                    return result;
                }
                has_eval = true;
                result.arguments.inputFile = value;
            } else if (arg == "-algo") {
                if (algo_set) {
                    result.error = "Option -algo given more than once.";
                    return result;
                }
                algo_set = true;
                if (value == "grow")
                    options.algorithm = Algorithm::Grow;
                else if (value == "ils")
                    options.algorithm = Algorithm::Ils;
                else if (value == "grasp")
                    options.algorithm = Algorithm::Grasp;
                else if (value == "genetic")
                    options.algorithm = Algorithm::Genetic;
                else {
                    result.error = "Option -algo expects grow, ils, grasp, or genetic.";
                    return result;
                }
            } else if (arg == "-starts") {
                if (have_starts) {
                    result.error = "Option -starts given more than once.";
                    return result;
                }
                have_starts = true;
                if (!read_number(value, options.starts) || options.starts == 0) {
                    result.error = "Option -starts expects a positive integer.";
                    return result;
                }
            } else if (arg == "-iterations") {
                if (have_iterations) {
                    result.error = "Option -iterations given more than once.";
                    return result;
                }
                have_iterations = true;
                if (!read_number(value, options.iterations)) {
                    result.error = "Iterations must be an integer between 0 and 2147483647.";
                    return result;
                }
            } else if (arg == "-seed") {
                if (have_seed) {
                    result.error = "Option -seed given more than once.";
                    return result;
                }
                have_seed = true;
                if (!read_number(value, options.seed)) {
                    result.error = "Seed must be an unsigned integer.";
                    return result;
                }
            } else if (arg == "-time") {
                if (have_time) {
                    result.error = "Option -time given more than once.";
                    return result;
                }
                have_time = true;
                if (!read_number(value, options.time_limit) || options.time_limit == 0) {
                    result.error = "Time limit must be a positive integer in seconds.";
                    return result;
                }
            }
        }

        const bool ils_options = have_iterations || have_seed;

        // -eval prüft eine fertige Lösung und verträgt keine Löser-Optionen.
        if (has_eval) {
            if (has_in || has_out || algo_set || have_starts || ils_options || have_time) {
                result.error = "Option -eval cannot be combined with solve options.";
                return result;
            }
            result.arguments.mode = Mode::Evaluate;
            result.valid = true;
            return result;
        }

        if (have_time && have_iterations) {
            result.error = "Use either -iterations or -time, not both.";
            return result;
        }
        if (!has_in || !has_out) {
            result.error = "Solving requires -in and -out.";
            return result;
        }

        SolveOptions &options = result.arguments.options;
        if (!algo_set) {
            if (have_starts && ils_options) {
                result.error = "Use either grow options (-starts) or ILS options, not both.";
                return result;
            }
            // Ohne -algo bleibt der zusammenhängende Greedy. ILS-Optionen wählen ILS.
            if (ils_options || (have_time && !have_starts))
                options.algorithm = Algorithm::Ils;
        } else if (options.algorithm == Algorithm::Grow && ils_options) {
            result.error = "Grow does not take -iterations or -seed.";
            return result;
        } else if (options.algorithm != Algorithm::Grow && have_starts) {
            result.error = "ILS, GRASP, and the genetic algorithm do not take -starts.";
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
            << " -in <input> -out <output> [-algo grow|ils|grasp|genetic]\n"
            << "      [-starts N] [-iterations <number> | -time <seconds>] [-seed <number>]\n"
            << "      Solve the instance and write the solution.\n\n"
            << "      Default algorithm: grow.\n"
            << "      grow    Connected coverage from strong seeds.\n"
            << "              -starts N    Number of seeds (default depends on the graph size).\n"
            << "              With -time: try further seeds within the time budget.\n"
            << "              A supplied -starts N still caps the number of seeds.\n\n"
            << "      ils     Iterated local search.\n"
            << "              Defaults: 10 iterations, seed 42.\n"
            << "              With 0 iterations: greedy construction and local search only.\n"
            << "              With -time: search until the time limit instead of counting iterations.\n"
            << "              Both algorithms count preprocessing towards -time.\n"
            << "              They stop at safe checkpoints; finishing an operation can exceed the budget.\n"
            << "              Without -algo, -iterations or -seed selects ils.\n"
            << "              -time alone also selects ils; together with -starts it selects grow.\n\n"
            << "      grasp   GRASP + ILS from lukas-testing.\n"
            << "              Takes -iterations, -seed, and -time, like ils.\n\n"
            << "      genetic Genetic algorithm from lukas-testing; also selected with -ga.\n"
            << "              Takes -iterations (generations), -seed, and -time.\n\n"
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
