#include "commando.hpp"

#include <fstream>
#include <iostream>

bool read_instance(const std::string& path, Instance& instance, bool read_solution) {
    std::ifstream input(path);
    if (!input) {
        std::cout << "ERROR: Eingabedatei kann nicht geoeffnet werden.\n";
        return false;
    }

    instance = Instance{};
    std::getline(input, instance.description);
    if (!(input >> instance.n >> instance.m >> instance.k)
        || instance.n < 1 || instance.m < 0 || instance.k < 1) {
        std::cout << "ERROR: Ungueltige Werte fuer n, m oder k.\n";
        return false;
    }

    instance.ranges.resize(instance.n);
    instance.adjacency.resize(instance.n);
    instance.solution.assign(instance.n, 0);

    for (int i = 0; i < instance.n; i++) {
        if (!(input >> instance.ranges[i]) || instance.ranges[i] < 1) {
            std::cout << "ERROR: Fehlende oder ungueltige Reichweite.\n";
            return false;
        }
    }

    for (int i = 0; i < instance.m; i++) {
        int u, v;
        if (!(input >> u >> v) || u < 1 || u > instance.n || v < 1 || v > instance.n) {
            std::cout << "ERROR: Fehlende Kante oder ungueltiger Knotenindex.\n";
            return false;
        }
        // Dateien nummerieren ab 1; intern nummerieren wir ab 0.
        u--;
        v--;
        instance.edges.push_back({u, v});
        instance.adjacency[u].push_back(v);
        instance.adjacency[v].push_back(u);
    }

    // Beim normalen Loesen wird eine vorhandene Loesungszeile ignoriert.
    if (read_solution) {
        for (int v = 0; v < instance.n; v++) {
            if (!(input >> instance.solution[v])
                || (instance.solution[v] != 0 && instance.solution[v] != 1)) {
                std::cout << "ERROR: Die Loesung muss n Eintraege aus 0 und 1 enthalten.\n";
                return false;
            }
        }
        std::string extra;
        if (input >> extra) {
            std::cout << "ERROR: Zusaetzliche Daten nach der Loesung.\n";
            return false;
        }
    }
    return true;
}

bool write_solution(const std::string& path, const Instance& instance) {
    // Vor dem Schreiben pruefen, damit eine falsche Auswahl keine Datei leert.
    if (instance.solution.size() != static_cast<std::size_t>(instance.n)) {
        std::cout << "ERROR: Die Loesung muss n Eintraege enthalten.\n";
        return false;
    }
    for (int flag : instance.solution) {
        if (flag != 0 && flag != 1) {
            std::cout << "ERROR: Loesungseintraege muessen 0 oder 1 sein.\n";
            return false;
        }
    }

    std::ofstream output(path);
    if (!output) {
        std::cout << "ERROR: Ausgabedatei kann nicht geoeffnet werden.\n";
        return false;
    }
    output << instance.description << '\n';
    output << instance.n << ' ' << instance.m << ' ' << instance.k << '\n';
    for (int v = 0; v < instance.n; v++) {
        if (v > 0) output << ' ';
        output << instance.ranges[v];
    }
    output << '\n';
    for (int i = 0; i < instance.m; i++) {
        output << instance.edges[i].first + 1 << ' ' << instance.edges[i].second + 1 << '\n';
    }
    for (int v = 0; v < instance.n; v++) {
        if (v > 0) output << ' ';
        output << instance.solution[v];
    }
    output << '\n';
    output.close();
    if (!output) {
        std::cout << "ERROR: Datei konnte nicht vollstaendig geschrieben werden.\n";
        return false;
    }
    return true;
}
