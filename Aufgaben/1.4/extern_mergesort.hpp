#ifndef EXTERN_MERGESORT
#define EXTERN_MERGESORT

#include <cstdint>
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

struct Pair {
    std::size_t memory_bytes;
    std::size_t block_bytes;
    const char *label;
};

struct Fat {
    std::uint64_t key = 0;
    char pad[56]{};
};
static_assert(sizeof(Fat) == 64, "Fat-Element soll 64 Byte belegen");

// k = M / (2B) concurrent runs, each with a block of size B.
// The runs in the first stage are at most M/2 bytes long.
template <class T, class KeyOf>
void external_mergesort(std::vector<T> &data, std::size_t memory_bytes, std::size_t block_bytes, KeyOf key_of,
                        Stats &stats);

template <class T, class KeyOf>
void merge_runs(const std::vector<T> &source, std::vector<T> &target, const Run *runs, std::size_t run_count,
                std::size_t &written, std::size_t per_block, KeyOf key_of, Stats &stats);

template <class T, class Gen, class KeyOf>
bool one_case(const char *kind, std::size_t n, std::size_t memory_bytes, std::size_t block_bytes, Gen generate,
              KeyOf key_of);

bool self_test();
void print_header();
bool run_matrix();
bool run_single(int exponent, int elem, std::size_t memory_bytes, std::size_t block_bytes);

#endif
