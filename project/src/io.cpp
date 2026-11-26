#include "instance.hpp"

#include <fstream>
#include <iostream>
#include <string>

bool Instance::read(const std::string &path, Instance &instance, bool read_solution) {
    // Zuerst den angegebenen Pfad versuchen, danach den Instanzenordner.
    std::ifstream input(path);
    if (!input) {
        input.clear();
        input.open("project/instances/" + path);
    }

    // Ein einfacher Dateiname wird auch in den Instanzordnern gesucht.
    for (const char *folder : {"sensornetz_geometrisch", "gebaeudetrakte", "werksgelaende_fluss",
                              "industriehallen", "advanced/campus_ringnetz",
                              "advanced/verteilnetz_hubs", "advanced/lager_labyrinth",
                              "advanced/industriehallen", "advanced/reales_flugnetz"}) {
        if (input)
            break;
        input.clear();
        input.open("project/instances/" + std::string(folder) + "/" + path);
    }

    if (!input) {
        std::cerr << "ERROR: Could not open input file.\n";
        return false;
    }

    // Alte Daten entfernen.
    instance = Instance{};

    if (!std::getline(input, instance.description)) {
        std::cerr << "ERROR: Missing instance description.\n";
        return false;
    }

    // Knotenzahl, Kantenzahl und Budget einlesen.
    if (!(input >> instance.n >> instance.m >> instance.k) || instance.n < 1 || instance.m < 0 ||
        instance.k < 1) {
        std::cerr << "ERROR: Invalid values for n, m or k.\n";
        return false;
    }

    instance.r.resize(instance.n);
    instance.adjacency.resize(instance.n);
    instance.solution.assign(instance.n, 0);

    // Für jeden Knoten eine Reichweite einlesen.
    for (int i = 0; i < instance.n; i++) {
        if (!(input >> instance.r[i]) || instance.r[i] < 1) {
            std::cerr << "ERROR: Missing or invalid radius value.\n";
            return false;
        }
    }

    // Jede Kante verbindet zwei Knoten.
    for (int i = 0; i < instance.m; i++) {
        int u, v;

        if (!(input >> u >> v) || u < 1 || u > instance.n || v < 1 || v > instance.n) {
            std::cerr << "ERROR: Missing edge or invalid vertex index.\n";
            return false;
        }

        // In der Datei beginnt die Nummerierung bei 1, im Code bei 0.
        --u;
        --v;

        instance.edges.push_back({u, v});
        // Der Graph ist ungerichtet, deshalb beide Richtungen speichern.
        instance.adjacency[u].push_back(v);
        instance.adjacency[v].push_back(u);
    }

    // Nur bei -eval die zusätzliche Lösungszeile lesen.
    if (read_solution) {
        for (int v = 0; v < instance.n; v++) {
            if (!(input >> instance.solution[v]) ||
                (instance.solution[v] != 0 && instance.solution[v] != 1)) {
                std::cerr << "ERROR: Solution must contain exactly n binary values.\n";
                return false;
            }
        }

        // Nach der Lösung darf nichts mehr stehen.
        std::string extra;
        if (input >> extra) {
            std::cerr << "ERROR: Unexpected data after the solution.\n";
            return false;
        }
    }

    return true;
}

bool Instance::write_solution(const std::string &path, const Instance &instance) {
    // Vor dem Schreiben prüfen, ob die Daten passen.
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

    // Die Instanz im gleichen Format wieder ausgeben.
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
        // Für die Datei wieder ab 1 nummerieren.
        output << edge.first + 1 << ' ' << edge.second + 1 << '\n';
    }

    // Die Lösung als letzte Zeile anhängen.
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
