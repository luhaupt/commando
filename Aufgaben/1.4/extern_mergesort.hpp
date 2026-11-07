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

template <class T, class KeyOf>
void merge_runs(const std::vector<T> &source, std::vector<T> &target, const Run *runs, std::size_t run_count,
                std::size_t &written, std::size_t per_block, KeyOf key_of, Stats &stats);

bool self_test();

bool run_matrix();
bool run_single(int exponent, int elem, std::size_t memory_bytes, std::size_t block_bytes);

#endif
