#pragma once

#include <string>
#include <utility>
#include <vector>

class Instance {
  public:
    std::string description;
    int n = 0;                               // Anzahl der Knoten
    int m = 0;                               // Anzahl der Kanten
    int k = 0;                               // Höchstens so viele Knoten dürfen gewählt werden
    std::vector<int> r;                      // Reichweite jedes Knotens
    std::vector<std::pair<int, int>> edges;  // Alle Kanten
    std::vector<std::vector<int>> adjacency; // Nachbarn jedes Knotens
    std::vector<int> solution;               // 1 = gewählt, 0 = nicht gewählt

    static bool read(const std::string &path, Instance &instance, bool read_solution = false);
    static bool write_solution(const std::string &path, const Instance &instance);
};
