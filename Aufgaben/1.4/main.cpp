#include "extern_mergesort.hpp"
#include <iostream>

void usage() {
    std::cout << "extern_mergesort [--n EXP] [--elem 4|64] [--M BYTES] [--B BYTES]\n"
              << "  ohne Argumente: Messreihe n = 2^12, 2^16, 2^20\n"
              << "  --n ist der Exponent, z.B. --n 20 für 2^20 Elemente\n";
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
            } else if (arg == "--n") {
                exponent = std::stoi(need("--n"));
            } else if (arg == "--elem") {
                elem = std::stoi(need("--elem"));
            } else if (arg == "--M") {
                memory_bytes = static_cast<std::size_t>(std::stoull(need("--M")));
                got_m = true;
            } else if (arg == "--B") {
                block_bytes = static_cast<std::size_t>(std::stoull(need("--B")));
                got_b = true;
            } else {
                usage();
                throw std::invalid_argument("unbekanntes Argument: " + arg);
            }
        }
        if (!got_m || !got_b) {
            usage();
            throw std::invalid_argument("--M und --B sind im Einzelmodus nötig");
        }
        std::cout << "Daten im RAM. M und B in Bytes, nicht die Hardware-Cache-Grösse.\n";
        return run_single(exponent, elem, memory_bytes, block_bytes) ? 0 : 1;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
