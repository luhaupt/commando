#pragma once

#include "instance.hpp"

int solve(Instance &instance, int iterations = 10, unsigned int seed = 42, int time_limit = 0);

int evaluate(const Instance &instance);
