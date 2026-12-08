# commando

## Grow, ILS und GRASP-ILS auf allen Advanced-Instanzen vergleichen

```bash
.venv/bin/python benchmark_advanced.py
```

Auf einem frischen Checkout zuerst `uv sync --locked` ausführen; damit werden auch
die Bibliotheken für Benchmark und Visualisierung installiert.

Das Skript baut `commando` mit `make` und bearbeitet rekursiv alle TXT-Instanzen
unter `project/instances/advanced`. Alle drei Algorithmen erhalten standardmäßig
jeweils 5 Sekunden Berechnungsbudget einschließlich Vorberechnung. Grow probiert
im Zeitmodus weitere Startknoten aus; ILS und GRASP-ILS verwenden Seed 42. Der
Algorithmus aus `lukas-testing` ist mit `-algo grasp` einzeln auswählbar. Die Löser laufen
nacheinander. Beendete Verfahren (etwa bei vollständiger Abdeckung) dürfen früher
zurückkehren. An sicheren Unterbrechungspunkten wird die beste bisherige Lösung
zurückgegeben; kleine Budgetüberschreitungen werden ausdrücklich gespeichert.

Unter `project/results/advanced_comparison/` entstehen:

- `ergebnisse.csv`: Instanzgröße, Budget, Abdeckung absolut und in Prozent,
  nicht abgedeckte Knoten, gewählte Stationen, Berechnungszeit, Prozesszeit mit
  Datei-I/O, Prüfzeit, Budgetüberschreitung und Fehlerstatus.
- `vergleich.csv`: Alle drei Verfahren nebeneinander, paarweise
  Abdeckungsdifferenzen und Gewinner; Gleichstände mehrerer Verfahren bleiben sichtbar.
- `solutions/`: Lösungen einschließlich Instanzdaten, geprüft mit `commando -eval`.
- `visualizations/`: PDF pro Lösung mit Stationen und abgedeckten Knoten.
- `records/` und `logs/`: fortsetzbare Messdatensätze und genaue Programmausgaben.

Der gleiche Aufruf setzt den Lauf fort. Passende Ergebnisse werden nur übernommen,
wenn Programm, Eingabe, Budget, Seed und Lösungsdatei unverändert sind. Fehlende
Bilder werden nachgeholt. `--rerun` berechnet die gewählte Auswahl neu.

```bash
# Kurzer Probelauf in einem eigenen Ergebnisordner:
.venv/bin/python benchmark_advanced.py --time-limit 1 --limit 2 --output /tmp/commando-probelauf

# Nur eine bestimmte Instanz:
.venv/bin/python benchmark_advanced.py --pattern 'maze_n20000_s11_k660.txt'

# PNG statt PDF:
.venv/bin/python benchmark_advanced.py --format png
```

Prüfungen und Bilderstellung liegen außerhalb des Suchbudgets. Ein zusätzlicher
Prozesswächter bricht nach Budget plus 30 Sekunden ab (mit `--grace-seconds`
änderbar); fehlgeschlagene Läufe erhalten keinen erfundenen Abdeckungswert.
Bei 512 Instanzen beträgt die Summe der Suchbudgets mit drei Verfahren 2 Stunden 8 Minuten, zuzüglich
Datei-I/O, Prüfungen und Visualisierung. Der Anteil abgedeckter Knoten ist kein
Abstand zum unbekannten Optimum.

## Genetischer Algorithmus aus lukas-testing

Der neuere Stand enthält außerdem einen genetischen Algorithmus. Er ist mit
`-algo genetic` oder dem ursprünglichen Schalter `-ga` auswählbar und unterstützt
ebenfalls `-time`, `-seed` und `-iterations` (Anzahl der Generationen).

Zum Benchmark mit allen vier Verfahren einschließlich Lösungsbildern:

```bash
.venv/bin/python benchmark_advanced.py --algorithms grow ils grasp genetic
```

Der Standardaufruf vergleicht weiterhin Grow, ILS und GRASP-ILS. Mit vier Verfahren
beträgt die Budgetsumme für 512 Instanzen 2 Stunden 50 Minuten 40 Sekunden,
zuzüglich Prüfungen und Visualisierung.
