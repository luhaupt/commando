// External merge sort from the lecture (k-way merge), Exercise 1.4.
//
// The data remains in RAM. M and B are bytes and independent of the
// actual cache size. An “I/O” operation is the copying of a block of
// size B between the large array (external memory) and the small
// buffers (internal memory). The runtime measures how the cache and RAM
// handle this, not a hard drive.
//
// Without arguments: small test suite (n = 2^12, 2^16, 2^20).
// A single data point; --n is the exponent of the power of two:
//   extern_mergesort --n 20 --elem 64 --M 262144 --B 4096
// Full, reproducible benchmark: python3 benchmark.py --output messung

#ifndef EXTERN_MERGESORT
#define EXTERN_MERGESORT

#include <cstdint>
#include <type_traits>
#include <vector>

enum class Algorithm { External, Internal };

struct BenchmarkOptions {
    unsigned repeats = 1;
    unsigned warmups = 0;
    std::uint32_t seed = 1;
    bool csv = false;
    Algorithm algorithm = Algorithm::External;
};

struct Measurement {
    bool csv = false;
    bool report = true;
    unsigned repetition = 1;
    std::uint32_t seed = 1;
    Algorithm algorithm = Algorithm::External;
};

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
};

struct Fat {
    std::uint64_t key = 0;
    char pad[56]{};
};
static_assert(sizeof(Fat) == 64, "Fat-Element soll 64 Byte belegen");

// Input buffer for one run
template <class T> struct Buffer {
    std::size_t next = 0;
    std::size_t end = 0;
    std::size_t pos = 0;
    std::size_t filled = 0;
    std::vector<T> items;
};

// Key type extracted by KeyOf from an element of type T
template <class T, class KeyOf>
using key_type_t = std::decay_t<std::invoke_result_t<KeyOf &, const T &>>;

// Current smallest element of a run, used in the priority queue
template <class Key> struct Head {
    Key key{};
    std::uint32_t run = 0;
    bool operator<(const Head &other) const { return key < other.key; }
    bool operator>(const Head &other) const { return key > other.key; }
};

// k = M / (2B) concurrent runs, each with a block of size B.
// The runs in the first stage are at most M/2 bytes long.
template <class T, class KeyOf>
void external_mergesort(std::vector<T> &data, std::size_t memory_bytes, std::size_t block_bytes,
                        KeyOf key_of, Stats &stats);

// Classical bottom-up two-way mergesort, independent of M and B.
template <class T, class KeyOf>
void internal_mergesort(std::vector<T> &data, KeyOf key_of, Stats &stats);

template <class T, class KeyOf>
void merge_runs(const std::vector<T> &source, std::vector<T> &target, const Run *runs,
                std::size_t run_count, std::size_t &written, std::size_t per_block, KeyOf key_of,
                Stats &stats);

template <class T, class Gen, class KeyOf>
bool one_case(const char *kind, std::size_t n, std::size_t memory_bytes, std::size_t block_bytes,
              Gen generate, KeyOf key_of, const Measurement &measurement = {});

bool self_test();
void print_header(bool csv = false);
bool run_matrix();
bool run_single(int exponent, int elem, std::size_t memory_bytes, std::size_t block_bytes,
                const BenchmarkOptions &options = {}, bool header = true);

#endif
