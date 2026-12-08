#pragma once

#include "instance.hpp"

// grow: zusammenhängend wachsen, mit CELF.
// ils: iterated local search aus ils.cpp.
enum class Algorithm { Grow, Ils, Grasp, Genetic };

struct SolveOptions {
    Algorithm algorithm = Algorithm::Grow;
    int starts = 0;
    int iterations = 10;
    unsigned int seed = 42;
    int time_limit = 0;
};

int solve_grow(Instance &instance, const SolveOptions &options);

int solve_ils(Instance &instance, int iterations, unsigned int seed, int time_limit);

int solve_grasp(Instance &instance, const SolveOptions &options);

int solve_genetic(Instance &instance, const SolveOptions &options);

int solve(Instance &instance, const SolveOptions &options = {});

int evaluate(const Instance &instance);
