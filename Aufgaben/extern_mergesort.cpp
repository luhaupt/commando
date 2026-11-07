// Externes Merge-Sort aus der Vorlesung (k-Way-Merge), Aufgabe 1.4.
//
// Die Daten bleiben im RAM. M und B sind Bytes und unabhängig von der
// echten Cache-Grösse. Ein "I/O" ist das Kopieren eines Blocks der
// Grösse B zwischen dem grossen Array (Externspeicher) und den kleinen
// Puffern (interner Speicher). Die Laufzeit misst, was Cache und RAM
// daraus machen, nicht eine Festplatte.
//
// übersetzen, in diesem Ordner:
//   g++ -O3 -std=c++17 -o extern_mergesort extern_mergesort.cpp
//
// Ohne Argumente: kleine Messreihe (n = 2^12, 2^16, 2^20).
// Ein einzelner Punkt, --n ist der Exponent der Zweierpotenz:
//   extern_mergesort --n 20 --elem 64 --M 262144 --B 4096

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <iomanip>
#include <iostream>
#include <queue>
#include <random>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

struct Stats {
    std::uint64_t reads = 0;
    std::uint64_t writes = 0;
    std::uint64_t levels = 0;
    std::uint64_t ios() const { return reads + writes; }
};

struct Run {
    std::size_t begin = 0;
    std::size_t end = 0;
};

template <class T, class KeyOf>
void merge_runs(const std::vector<T>& source, std::vector<T>& target, const Run* runs,
                std::size_t run_count, std::size_t& written, std::size_t per_block, KeyOf key_of,
                Stats& stats);

// k = M / (2B) Läufe gleichzeitig, jeder mit einem Block der Grösse B.
// Die Runs der ersten Stufe sind höchstens M/2 Bytes lang.
template <class T, class KeyOf>
void external_mergesort(std::vector<T>& data, std::size_t memory_bytes, std::size_t block_bytes,
                        KeyOf key_of, Stats& stats) {
    const std::size_t n = data.size();
    if (n <= 1) {
        return;
    }
    if (block_bytes == 0 || memory_bytes == 0) {
        throw std::invalid_argument("M und B muessen grösser als 0 sein");
    }
    if (block_bytes < sizeof(T)) {
        throw std::invalid_argument("B ist kleiner als ein Element");
    }
    if (memory_bytes < 4 * block_bytes) {
        throw std::invalid_argument("M muss mindestens 4B sein, damit k = M/(2B) mindestens 2 ist");
    }
    if (memory_bytes / 2 < sizeof(T)) {
        throw std::invalid_argument("M/2 fasst kein Element");
    }

    const std::size_t per_block = block_bytes / sizeof(T);
    const std::size_t ways = memory_bytes / (2 * block_bytes);
    const std::size_t per_chunk = (memory_bytes / 2) / sizeof(T);

    for (std::size_t i = 0; i < n; i += per_chunk) {
        const std::size_t len = std::min(per_chunk, n - i);
        const std::uint64_t blocks = (len + per_block - 1) / per_block;
        stats.reads += blocks;
        std::sort(data.begin() + static_cast<std::ptrdiff_t>(i),
                  data.begin() + static_cast<std::ptrdiff_t>(i + len),
                  [&](const T& left, const T& right) { return key_of(left) < key_of(right); });
        stats.writes += blocks;
    }

    std::vector<Run> runs;
    runs.reserve((n + per_chunk - 1) / per_chunk);
    for (std::size_t i = 0; i < n; i += per_chunk) {
        runs.push_back(Run{i, std::min(i + per_chunk, n)});
    }

    std::vector<T> other(n);
    bool source_is_other = false;

    while (runs.size() > 1) {
        const std::vector<T>& source = source_is_other ? other : data;
        std::vector<T>& target = source_is_other ? data : other;
        std::vector<Run> next;
        next.reserve((runs.size() + ways - 1) / ways);
        std::size_t written = 0;

        for (std::size_t group = 0; group < runs.size(); group += ways) {
            const std::size_t count = std::min(ways, runs.size() - group);
            const std::size_t before = written;
            merge_runs(source, target, runs.data() + group, count, written, per_block, key_of, stats);
            next.push_back(Run{before, written});
        }
        if (written != n) {
            throw std::logic_error("Merge hat nicht alle Elemente geschrieben");
        }
        runs.swap(next);
        source_is_other = !source_is_other;
        ++stats.levels;
    }

    if (source_is_other) {
        data.swap(other);
    }
}

template <class T, class KeyOf>
void merge_runs(const std::vector<T>& source, std::vector<T>& target, const Run* runs,
                std::size_t run_count, std::size_t& written, std::size_t per_block, KeyOf key_of,
                Stats& stats) {
    using Key = std::decay_t<decltype(key_of(source.front()))>;

    struct Buffer {
        std::size_t next = 0;
        std::size_t end = 0;
        std::size_t pos = 0;
        std::size_t filled = 0;
        std::vector<T> items;
    };
    struct Head {
        Key key{};
        std::uint32_t run = 0;
        bool operator<(const Head& other) const { return key < other.key; }
        bool operator>(const Head& other) const { return key > other.key; }
    };

    std::vector<Buffer> buffers(run_count);
    for (std::size_t i = 0; i < run_count; ++i) {
        buffers[i].next = runs[i].begin;
        buffers[i].end = runs[i].end;
        buffers[i].items.resize(per_block);
    }

    auto load = [&](std::size_t index) -> bool {
        Buffer& buffer = buffers[index];
        if (buffer.next >= buffer.end) {
            return false;
        }
        const std::size_t take = std::min(per_block, buffer.end - buffer.next);
        std::copy_n(source.begin() + static_cast<std::ptrdiff_t>(buffer.next), take, buffer.items.begin());
        buffer.next += take;
        buffer.pos = 0;
        buffer.filled = take;
        ++stats.reads;
        return true;
    };

    // Min-Heap: greater dreht die Ordnung von operator< um.
    std::priority_queue<Head, std::vector<Head>, std::greater<Head>> heap;
    for (std::size_t i = 0; i < run_count; ++i) {
        if (!load(i)) {
            continue;
        }
        heap.push(Head{key_of(buffers[i].items[0]), static_cast<std::uint32_t>(i)});
    }

    std::vector<T> out;
    out.reserve(per_block);
    auto flush = [&]() {
        if (out.empty()) {
            return;
        }
        std::copy(out.begin(), out.end(), target.begin() + static_cast<std::ptrdiff_t>(written));
        written += out.size();
        out.clear();
        ++stats.writes;
    };

    while (!heap.empty()) {
        const Head head = heap.top();
        heap.pop();
        Buffer& buffer = buffers[head.run];
        out.push_back(buffer.items[buffer.pos]);
        if (out.size() == per_block) {
            flush();
        }
        ++buffer.pos;
        if (buffer.pos == buffer.filled && !load(head.run)) {
            continue;
        }
        heap.push(Head{key_of(buffer.items[buffer.pos]), head.run});
    }
    flush();
}

struct Fat {
    std::uint64_t key = 0;
    char pad[56]{};
};
static_assert(sizeof(Fat) == 64, "Fat-Element soll 64 Byte belegen");

template <class T, class Gen, class KeyOf>
bool one_case(const char* kind, std::size_t n, std::size_t memory_bytes, std::size_t block_bytes,
              Gen generate, KeyOf key_of) {
    std::vector<T> data(n);
    std::uint64_t fingerprint = 0;
    std::uint64_t sum = 0;
    for (std::size_t i = 0; i < n; ++i) {
        data[i] = generate(i);
        const auto key = static_cast<std::uint64_t>(key_of(data[i]));
        fingerprint ^= key;
        sum += key;
    }

    std::vector<T> reference;
    if (n <= (1u << 16)) {
        reference = data;
    }

    Stats stats;
    const auto started = std::chrono::steady_clock::now();
    external_mergesort(data, memory_bytes, block_bytes, key_of, stats);
    const auto stopped = std::chrono::steady_clock::now();
    const double seconds = std::chrono::duration<double>(stopped - started).count();

    auto by_key = [&](const T& left, const T& right) { return key_of(left) < key_of(right); };
    bool ok = std::is_sorted(data.begin(), data.end(), by_key);
    std::uint64_t after = 0;
    std::uint64_t sum_after = 0;
    for (const T& item : data) {
        const auto key = static_cast<std::uint64_t>(key_of(item));
        after ^= key;
        sum_after += key;
    }
    ok = ok && after == fingerprint && sum_after == sum;

    if (!reference.empty()) {
        std::sort(reference.begin(), reference.end(), by_key);
        for (std::size_t i = 0; i < n; ++i) {
            if (key_of(reference[i]) != key_of(data[i])) {
                ok = false;
                break;
            }
        }
    }

    std::cout << std::left << std::setw(8) << kind << std::setw(12) << n << std::setw(8) << sizeof(T)
              << std::setw(12) << memory_bytes << std::setw(10) << block_bytes << std::setw(12) << std::fixed
              << std::setprecision(4) << seconds << std::setw(16) << std::scientific << std::setprecision(3)
              << (n == 0 ? 0.0 : seconds / static_cast<double>(n)) << std::defaultfloat << std::setw(14)
              << stats.ios() << (ok ? "ok" : "FEHLER") << '\n';
    return ok;
}

bool self_test() {
    {
        std::vector<int> values{3, 1, 4, 1, 5, 9, 2, 6, 5, 3, 5};
        Stats stats;
        external_mergesort(values, 64, 16, [](int value) { return value; }, stats);
        if (!std::is_sorted(values.begin(), values.end()) || stats.ios() == 0) {
            return false;
        }
    }
    {
        std::vector<Fat> values(100);
        for (std::size_t i = 0; i < values.size(); ++i) {
            values[i].key = 1000 - i * 3;
        }
        Stats stats;
        external_mergesort(values, 512, 64, [](const Fat& item) { return item.key; }, stats);
        if (!std::is_sorted(values.begin(), values.end(),
                            [](const Fat& left, const Fat& right) { return left.key < right.key; })) {
            return false;
        }
        if (values.front().key != 1000 - 99 * 3 || values.back().key != 1000) {
            return false;
        }
    }
    return true;
}

void print_header() {
    std::cout << std::left << std::setw(8) << "typ" << std::setw(12) << "n" << std::setw(8) << "Byte"
              << std::setw(12) << "M" << std::setw(10) << "B" << std::setw(12) << "Sekunden" << std::setw(16)
              << "Sek/Schlüssel" << std::setw(14) << "I/Os" << "Prüfung" << '\n';
}

struct Pair {
    std::size_t memory_bytes;
    std::size_t block_bytes;
    const char* label;
};

bool run_matrix() {
    // Klein, in der Grösse eines L1/L2, und deutlich darüber.
    // Daten bleiben im RAM; M und B sind nicht die Hardware-Cache-Grössen.
    const Pair pairs[] = {
        {64 * 1024, 4 * 1024, "klein"},
        {256 * 1024, 4 * 1024, "cache"},
        {4 * 1024 * 1024, 64 * 1024, "gross"},
    };
    const int exponents[] = {12, 16, 20};
    std::mt19937 rng(1);
    bool ok = true;
    print_header();

    for (int exponent : exponents) {
        const std::size_t n = std::size_t{1} << exponent;
        std::vector<int> ints(n);
        std::vector<Fat> fats(n);
        std::uniform_int_distribution<int> int_dist;
        std::uniform_int_distribution<std::uint64_t> fat_dist;
        for (std::size_t i = 0; i < n; ++i) {
            ints[i] = int_dist(rng);
            fats[i].key = fat_dist(rng);
        }

        for (const Pair& pair : pairs) {
            ok = one_case<int>(
                     pair.label, n, pair.memory_bytes, pair.block_bytes,
                     [&](std::size_t i) { return ints[i]; }, [](int value) { return value; }) &&
                 ok;
            ok = one_case<Fat>(
                     pair.label, n, pair.memory_bytes, pair.block_bytes,
                     [&](std::size_t i) { return fats[i]; },
                     [](const Fat& item) { return item.key; }) &&
                 ok;
        }
    }
    return ok;
}

bool run_single(int exponent, int elem, std::size_t memory_bytes, std::size_t block_bytes) {
    if (exponent < 1 || exponent > 28) {
        throw std::invalid_argument("--n ist der Exponent, sinnvoll zwischen 1 und 28");
    }
    if (elem != 4 && elem != 64) {
        throw std::invalid_argument("--elem ist 4 (int) oder 64 (Fat)");
    }
    const std::size_t n = std::size_t{1} << exponent;
    std::mt19937 rng(1);
    print_header();
    if (elem == 4) {
        std::uniform_int_distribution<int> dist;
        std::vector<int> pool(n);
        for (int& value : pool) {
            value = dist(rng);
        }
        return one_case<int>(
            "int", n, memory_bytes, block_bytes, [&](std::size_t i) { return pool[i]; },
            [](int value) { return value; });
    }
    std::uniform_int_distribution<std::uint64_t> dist;
    std::vector<Fat> pool(n);
    for (Fat& item : pool) {
        item.key = dist(rng);
    }
    return one_case<Fat>(
        "fat", n, memory_bytes, block_bytes, [&](std::size_t i) { return pool[i]; },
        [](const Fat& item) { return item.key; });
}

void usage() {
    std::cout
        << "extern_mergesort [--n EXP] [--elem 4|64] [--M BYTES] [--B BYTES]\n"
        << "  ohne Argumente: Messreihe n = 2^12, 2^16, 2^20\n"
        << "  --n ist der Exponent, z.B. --n 20 für 2^20 Elemente\n";
}

int main(int argc, char** argv) {
    try {
        if (!self_test()) {
            std::cerr << "Selbsttest fehlgeschlagen\n";
            return 1;
        }
        if (argc == 1) {
            std::cout << "Daten im RAM. M und B in Bytes, nicht die Hardware-Cache-Grösse.\n";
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
            auto need = [&](const char* name) -> std::string {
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
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
