#pragma once

#include <string>
#include <utility>
#include <vector>

struct Instance {
    std::string description;
    int n = 0;
    int m = 0;
    int k = 0;
    std::vector<int> ranges;
    std::vector<std::pair<int, int>> edges;
    std::vector<std::vector<int>> adjacency;
    std::vector<int> solution;  // Ein 0/1-Eintrag pro Knoten.
};

bool read_instance(const std::string& path, Instance& instance, bool read_solution = false);
bool write_solution(const std::string& path, const Instance& instance);

int solve(Instance& instance);

int evaluate(const Instance& instance);
