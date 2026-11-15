#include "extern_mergesort.hpp"

#include <algorithm>
#include <chrono>
#include <iomanip>
#include <iostream>
#include <queue>
#include <random>
#include <stdexcept>
#include <string>

template <class T, class KeyOf>
void internal_mergesort(std::vector<T> &data, KeyOf key_of, Stats &stats) {
    const std::size_t n = data.size();
    if (n <= 1) return;
    // Allocate inside the timed sort, just as in external_mergesort.
    std::vector<T> other(n);
    bool source_is_other = false;
    auto by_key = [&](const T &left, const T &right) { return key_of(left) < key_of(right); };
    for (std::size_t width = 1; width < n;) {
        const auto &source = source_is_other ? other : data;
        auto &target = source_is_other ? data : other;
        for (std::size_t begin = 0; begin < n;) {
            const std::size_t middle = begin + std::min(width, n - begin);
            const std::size_t end = middle + std::min(width, n - middle);
            std::merge(source.begin() + static_cast<std::ptrdiff_t>(begin),
                       source.begin() + static_cast<std::ptrdiff_t>(middle),
                       source.begin() + static_cast<std::ptrdiff_t>(middle),
                       source.begin() + static_cast<std::ptrdiff_t>(end),
                       target.begin() + static_cast<std::ptrdiff_t>(begin), by_key);
            begin = end;
        }
        source_is_other = !source_is_other;
        ++stats.levels;
        if (width >= n - width) break;
        width *= 2;
    }
    if (source_is_other) data.swap(other);
}

template <class T, class KeyOf>
void external_mergesort(std::vector<T> &data, std::size_t memory_bytes, std::size_t block_bytes,
                        KeyOf key_of, Stats &stats) {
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
    if (memory_bytes / block_bytes < 4) {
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
                  [&](const T &left, const T &right) { return key_of(left) < key_of(right); });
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
        const std::vector<T> &source = source_is_other ? other : data;
        std::vector<T> &target = source_is_other ? data : other;
        std::vector<Run> next;
        next.reserve((runs.size() + ways - 1) / ways);
        std::size_t written = 0;

        for (std::size_t group = 0; group < runs.size(); group += ways) {
            const std::size_t count = std::min(ways, runs.size() - group);
            const std::size_t before = written;
            merge_runs(source, target, runs.data() + group, count, written, per_block, key_of,
                       stats);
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
void merge_runs(const std::vector<T> &source, std::vector<T> &target, const Run *runs,
                std::size_t run_count, std::size_t &written, std::size_t per_block, KeyOf key_of,
                Stats &stats) {
    using Key = key_type_t<T, KeyOf>;
    using Buffer = Buffer<T>;
    using Head = Head<Key>;

    std::vector<Buffer> buffers(run_count);
    for (std::size_t i = 0; i < run_count; ++i) {
        buffers[i].next = runs[i].begin;
        buffers[i].end = runs[i].end;
        buffers[i].items.resize(per_block);
    }

    auto load = [&](std::size_t index) -> bool {
        Buffer &buffer = buffers[index];
        if (buffer.next >= buffer.end) {
            return false;
        }
        const std::size_t take = std::min(per_block, buffer.end - buffer.next);
        std::copy_n(source.begin() + static_cast<std::ptrdiff_t>(buffer.next), take,
                    buffer.items.begin());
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
        Buffer &buffer = buffers[head.run];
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

template <class T, class Gen, class KeyOf>
bool one_case(const char *kind, std::size_t n, std::size_t memory_bytes, std::size_t block_bytes,
              Gen generate, KeyOf key_of, const Measurement &measurement) {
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
    const bool internal = measurement.algorithm == Algorithm::Internal;
    if (internal) {
        internal_mergesort(data, key_of, stats);
    } else {
        external_mergesort(data, memory_bytes, block_bytes, key_of, stats);
    }
    const auto stopped = std::chrono::steady_clock::now();
    const double seconds = std::chrono::duration<double>(stopped - started).count();

    auto by_key = [&](const T &left, const T &right) { return key_of(left) < key_of(right); };
    bool ok = std::is_sorted(data.begin(), data.end(), by_key);
    std::uint64_t after = 0;
    std::uint64_t sum_after = 0;
    for (const T &item : data) {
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

    if (!measurement.report) {
        return ok;
    }
    if (measurement.csv) {
        std::cout << (internal ? "internal" : "external") << ','
                  << kind << ',' << n << ',' << sizeof(T) << ',' << n * sizeof(T) << ','
                  << memory_bytes << ',' << block_bytes << ','
                  << (internal ? 0 : memory_bytes / (2 * block_bytes)) << ',' << measurement.repetition << ','
                  << measurement.seed << ',' << std::setprecision(17) << seconds << ','
                  << (n == 0 ? 0.0 : seconds / static_cast<double>(n)) << ',';
        // No simulated block transfers are counted for the internal algorithm.
        if (internal) std::cout << ",,";
        else std::cout << stats.reads << ',' << stats.writes << ',';
        std::cout << stats.levels << ',' << (ok ? 1 : 0) << '\n';
        return ok;
    }
    std::cout << std::left << std::setw(10) << (internal ? "internal" : "external")
              << std::setw(8) << kind << std::setw(12) << n << std::setw(8)
              << sizeof(T) << std::setw(12) << memory_bytes << std::setw(10) << block_bytes
              << std::setw(12) << std::fixed << std::setprecision(4) << seconds << std::setw(16)
              << std::scientific << std::setprecision(3)
              << (n == 0 ? 0.0 : seconds / static_cast<double>(n)) << std::defaultfloat
              << std::setw(14) << (internal ? "n/a" : std::to_string(stats.ios()))
              << std::setw(8) << measurement.repetition
              << (ok ? "ok" : "FEHLER") << '\n';
    return ok;
}

bool self_test() {
    // Both record sizes, odd lengths, duplicates and alternating-array parity.
    for (std::size_t n : {0u, 1u, 2u, 3u, 11u, 64u, 100u}) {
        std::vector<int> values(n);
        std::vector<Fat> fat(n);
        for (std::size_t i = 0; i < n; ++i) {
            values[i] = static_cast<int>((n - i) % 7);
            fat[i].key = static_cast<std::uint64_t>(values[i]);
            fat[i].pad[0] = static_cast<char>(i);
        }
        auto expected = values;
        auto expected_fat = fat;
        std::sort(expected.begin(), expected.end());
        auto by_key = [](const Fat &a, const Fat &b) { return a.key < b.key; };
        std::stable_sort(expected_fat.begin(), expected_fat.end(), by_key);
        Stats stats, fat_stats;
        internal_mergesort(values, [](int v) { return v; }, stats);
        internal_mergesort(fat, [](const Fat &v) { return v.key; }, fat_stats);
        if (values != expected) return false;
        for (std::size_t i = 0; i < n; ++i) {
            if (fat[i].key != expected_fat[i].key || fat[i].pad[0] != expected_fat[i].pad[0])
                return false;
        }
    }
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
        external_mergesort(values, 512, 64, [](const Fat &item) { return item.key; }, stats);
        if (!std::is_sorted(values.begin(), values.end(), [](const Fat &left, const Fat &right) {
                return left.key < right.key;
            })) {
            return false;
        }
        if (values.front().key != 1000 - 99 * 3 || values.back().key != 1000) {
            return false;
        }
    }
    return true;
}

void print_header(bool csv) {
    if (csv) {
        std::cout << "algorithm,type,n,element_bytes,data_bytes,M_bytes,B_bytes,ways,repetition,seed,"
                     "seconds,seconds_per_key,reads,writes,merge_levels,ok\n";
        return;
    }
    std::cout << std::left << std::setw(10) << "algorithm" << std::setw(8) << "typ"
              << std::setw(12) << "n" << std::setw(8)
              << "Byte" << std::setw(12) << "M" << std::setw(10) << "B" << std::setw(12)
              << "Sekunden" << std::setw(16) << "Sek/Schlüssel" << std::setw(14) << "I/Os"
              << std::setw(8) << "Lauf" << "Prüfung" << '\n';
}

bool run_matrix() {
    // Small smoke test; benchmark.py provides the extended measurement series.
    const Pair pairs[] = {
        {64 * 1024, 4 * 1024},
        {256 * 1024, 4 * 1024},
        {4 * 1024 * 1024, 64 * 1024},
    };
    const int exponents[] = {12, 16, 20};
    bool ok = true;
    print_header();

    for (int exponent : exponents) {
        for (const Pair &pair : pairs) {
            ok = run_single(exponent, 4, pair.memory_bytes, pair.block_bytes, {}, false) && ok;
            ok = run_single(exponent, 64, pair.memory_bytes, pair.block_bytes, {}, false) && ok;
        }
    }
    return ok;
}

bool run_single(int exponent, int elem, std::size_t memory_bytes, std::size_t block_bytes,
                const BenchmarkOptions &options, bool header) {
    if (exponent < 1 || exponent > 28) {
        throw std::invalid_argument("--n ist der Exponent, sinnvoll zwischen 1 und 28");
    }
    if (elem != 4 && elem != 64) {
        throw std::invalid_argument("--elem ist 4 (int) oder 64 (Fat)");
    }
    if (options.repeats == 0) {
        throw std::invalid_argument("--repeat muss mindestens 1 sein");
    }
    static_assert(sizeof(int) == 4, "Die Messreihe benoetigt 4-Byte-int");
    if (options.algorithm == Algorithm::Internal) {
        memory_bytes = 0;
        block_bytes = 0;
    }
    const std::size_t n = std::size_t{1} << exponent;
    if (header) {
        print_header(options.csv);
    }
    // Recreate identical unsorted input before every run, outside the timer.
    // mt19937 output and the mapping below are reproducible across standard libraries.
    auto run = [&](bool report, unsigned repetition) {
        std::mt19937 rng(options.seed);
        const Measurement measurement{options.csv, report, repetition, options.seed, options.algorithm};
        if (elem == 4) {
            return one_case<int>(
                "int", n, memory_bytes, block_bytes,
                [&](std::size_t) { return static_cast<int>(rng() & 0x7fffffffU); },
                [](int value) { return value; }, measurement);
        }
        return one_case<Fat>(
            "fat", n, memory_bytes, block_bytes,
            [&](std::size_t) {
                Fat item;
                // Same numeric keys as in the int case; only the record size changes.
                item.key = rng() & 0x7fffffffU;
                return item;
            }, [](const Fat &item) { return item.key; }, measurement);
    };
    for (unsigned i = 0; i < options.warmups; ++i) {
        if (!run(false, 0)) return false;
    }
    for (unsigned i = 0; i < options.repeats; ++i) {
        if (!run(true, i + 1)) return false;
    }
    return true;
}
