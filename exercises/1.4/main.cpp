#include "extern_mergesort.hpp"
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

void usage() {
    std::cout << "extern_mergesort [--n EXP] [--elem 4|64] [--M BYTES] [--B BYTES]\n"
              << "  ohne Argumente: Messreihe n = 2^12, 2^16, 2^20\n"
              << "  --n ist der Exponent, z.B. --n 20 für 2^20 Elemente\n"
              << "  --algorithm external|internal (Standard: external)\n"
              << "  internal: klassischer Zweiwege-Mergesort, ohne --M und --B\n"
              << "  --repeat R   gemessene Wiederholungen (Standard: 1)\n"
              << "  --warmup W   ungemessene Aufwaermlaeufe (Standard: 0)\n"
              << "  --seed S     Zufallsseed (Standard: 1)\n"
              << "  --csv        CSV-Ausgabe statt Tabelle\n"
              << "  Vollstaendige Messreihe: python3 benchmark.py --output messung\n";
}

std::uint64_t number(const std::string &value, std::uint64_t maximum, const char *name) {
    if (value.empty() || value.find_first_not_of("0123456789") != std::string::npos) {
        throw std::invalid_argument(std::string(name) + " braucht eine nichtnegative Ganzzahl");
    }
    const auto parsed = std::stoull(value);
    if (parsed > maximum) {
        throw std::invalid_argument(std::string(name) + " ist zu gross");
    }
    return parsed;
}

int main(int argc, char **argv) {
    try {
        if (!self_test()) {
            std::cerr << "Selbsttest fehlgeschlagen\n";
            return 1;
        }
        if (argc == 1) {
            std::cout << "Daten im RAM. M und B in Bytes, nicht die "
                         "Hardware-Cache-Grösse.\n";
            return run_matrix() ? 0 : 1;
        }

        int exponent = 16;
        int elem = 4;
        std::size_t memory_bytes = 0;
        std::size_t block_bytes = 0;
        bool got_m = false;
        bool got_b = false;
        BenchmarkOptions options;
        for (int i = 1; i < argc; ++i) {
            const std::string arg = argv[i];
            auto need = [&](const char *name) -> std::string {
                if (i + 1 >= argc) {
                    throw std::invalid_argument(std::string(name) + " braucht einen Wert");
                }
                return argv[++i];
            };
            if (arg == "--help" || arg == "-h") {
                usage();
                return 0;
            } else if (arg == "--algorithm") {
                const auto value = need("--algorithm");
                if (value == "external") options.algorithm = Algorithm::External;
                else if (value == "internal") options.algorithm = Algorithm::Internal;
                else throw std::invalid_argument("--algorithm ist external oder internal");
            } else if (arg == "--n") {
                exponent = static_cast<int>(number(need("--n"), 28, "--n"));
            } else if (arg == "--elem") {
                elem = static_cast<int>(number(need("--elem"), 64, "--elem"));
            } else if (arg == "--M") {
                memory_bytes = static_cast<std::size_t>(number(
                    need("--M"), std::numeric_limits<std::size_t>::max(), "--M"));
                got_m = true;
            } else if (arg == "--B") {
                block_bytes = static_cast<std::size_t>(number(
                    need("--B"), std::numeric_limits<std::size_t>::max(), "--B"));
                got_b = true;
            } else if (arg == "--repeat") {
                options.repeats = static_cast<unsigned>(number(need("--repeat"), 10000, "--repeat"));
            } else if (arg == "--warmup") {
                options.warmups = static_cast<unsigned>(number(need("--warmup"), 10000, "--warmup"));
            } else if (arg == "--seed") {
                options.seed = static_cast<std::uint32_t>(number(
                    need("--seed"), std::numeric_limits<std::uint32_t>::max(), "--seed"));
            } else if (arg == "--csv") {
                options.csv = true;
            } else {
                usage();
                throw std::invalid_argument("unbekanntes Argument: " + arg);
            }
        }
        if (options.algorithm == Algorithm::External && (!got_m || !got_b)) {
            usage();
            throw std::invalid_argument("--M und --B sind im Einzelmodus nötig");
        }
        if (!options.csv) {
            std::cout << "Daten im RAM. M und B in Bytes, nicht die Hardware-Cache-Grösse.\n";
        }
        return run_single(exponent, elem, memory_bytes, block_bytes, options) ? 0 : 1;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
