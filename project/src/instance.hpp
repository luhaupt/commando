#pragma once

#include <string>
#include <utility>
#include <vector>

class Instance {
  public:
    std::string description;
    int n = 0;
    int m = 0;
    int k = 0;
    std::vector<int> r;
    std::vector<std::pair<int, int>> edges;
    std::vector<std::vector<int>> adjacency;
    std::vector<int> solution;

    static bool read(const std::string &path, Instance &instance, bool read_solution = false);
    static bool write_solution(const std::string &path, const Instance &instance);
};
