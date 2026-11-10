#include "instance.hpp"

#include <fstream>
#include <iostream>
#include <string>

namespace {
constexpr const char *PATH_PREFIX = "project/instances/";
}

bool Instance::read(const std::string &path, Instance &instance, bool read_solution) {
    std::ifstream input(std::string(PATH_PREFIX) + path);
    std::cout << std::string(PATH_PREFIX) + path << std::endl;

    if (!input) {
        std::cerr << "ERROR: Could not open input file.\n";
        return false;
    }

    instance = Instance{};

    if (!std::getline(input, instance.description)) {
        std::cerr << "ERROR: Missing instance description.\n";
        return false;
    }

    if (!(input >> instance.n >> instance.m >> instance.k) || instance.n < 1 || instance.m < 0 ||
        instance.k < 1) {
        std::cerr << "ERROR: Invalid values for n, m or k.\n";
        return false;
    }

    instance.r.resize(instance.n);
    instance.adjacency.resize(instance.n);
    instance.solution.assign(instance.n, 0);

    for (int i = 0; i < instance.n; i++) {
        if (!(input >> instance.r[i]) || instance.r[i] < 1) {
            std::cerr << "ERROR: Missing or invalid radius value.\n";
            return false;
        }
    }

    for (int i = 0; i < instance.m; i++) {
        int u, v;

        if (!(input >> u >> v) || u < 1 || u > instance.n || v < 1 || v > instance.n) {
            std::cerr << "ERROR: Missing edge or invalid vertex index.\n";
            return false;
        }

        // Convert 1-based file indices to 0-based internal indices.
        --u;
        --v;

        instance.edges.push_back({u, v});
        instance.adjacency[u].push_back(v);
        instance.adjacency[v].push_back(u);
    }

    if (read_solution) {
        for (int v = 0; v < instance.n; v++) {
            if (!(input >> instance.solution[v]) ||
                (instance.solution[v] != 0 && instance.solution[v] != 1)) {
                std::cerr << "ERROR: Solution must contain exactly n binary values.\n";
                return false;
            }
        }

        std::string extra;
        if (input >> extra) {
            std::cerr << "ERROR: Unexpected data after the solution.\n";
            return false;
        }
    }

    return true;
}

bool Instance::write_solution(const std::string &path, const Instance &instance) {
    if (instance.n < 1 || instance.m < 0 || instance.k < 1 ||
        instance.r.size() != static_cast<std::size_t>(instance.n) ||
        instance.edges.size() != static_cast<std::size_t>(instance.m) ||
        instance.solution.size() != static_cast<std::size_t>(instance.n)) {
        std::cerr << "ERROR: Inconsistent instance data.\n";
        return false;
    }

    for (int radius : instance.r) {
        if (radius < 1) {
            std::cerr << "ERROR: Radius values must be positive.\n";
            return false;
        }
    }

    for (const auto &edge : instance.edges) {
        if (edge.first < 0 || edge.first >= instance.n || edge.second < 0 ||
            edge.second >= instance.n) {
            std::cerr << "ERROR: Invalid vertex index in edge list.\n";
            return false;
        }
    }

    for (int flag : instance.solution) {
        if (flag != 0 && flag != 1) {
            std::cerr << "ERROR: Solution entries must be either 0 or 1.\n";
            return false;
        }
    }

    std::ofstream output(path);

    if (!output) {
        std::cerr << "ERROR: Could not open output file.\n";
        return false;
    }

    output << instance.description << '\n';
    output << instance.n << ' ' << instance.m << ' ' << instance.k << '\n';

    for (int v = 0; v < instance.n; v++) {
        if (v > 0) {
            output << ' ';
        }
        output << instance.r[v];
    }
    output << '\n';

    for (const auto &edge : instance.edges) {
        output << edge.first + 1 << ' ' << edge.second + 1 << '\n';
    }

    for (int v = 0; v < instance.n; v++) {
        if (v > 0) {
            output << ' ';
        }
        output << instance.solution[v];
    }
    output << '\n';

    output.close();

    if (!output) {
        std::cerr << "ERROR: Could not write the output file completely.\n";
        return false;
    }

    return true;
}
