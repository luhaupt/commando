# commando

## Grow und ILS auf allen Advanced-Instanzen vergleichen

```bash
.venv/bin/python benchmark_advanced.py
```

Das Skript baut `commando` mit `make` und bearbeitet rekursiv alle TXT-Instanzen
unter `project/instances/advanced`. Beide Algorithmen erhalten standardmäßig
jeweils 5 Sekunden Berechnungsbudget einschließlich Vorberechnung. Grow probiert
im Zeitmodus weitere Startknoten aus; ILS verwendet Seed 42. Die Löser laufen
nacheinander. Beendete Verfahren (etwa bei vollständiger Abdeckung) dürfen früher
zurückkehren. An sicheren Unterbrechungspunkten wird die beste bisherige Lösung
zurückgegeben; kleine Budgetüberschreitungen werden ausdrücklich gespeichert.

Unter `project/results/advanced_comparison/` entstehen:

- `ergebnisse.csv`: Instanzgröße, Budget, Abdeckung absolut und in Prozent,
  nicht abgedeckte Knoten, gewählte Stationen, Berechnungszeit, Prozesszeit mit
  Datei-I/O, Prüfzeit, Budgetüberschreitung und Fehlerstatus.
- `vergleich.csv`: Grow und ILS nebeneinander mit Abdeckungsdifferenz und Gewinner.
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
Bei 512 Instanzen beträgt die Summe der Suchbudgets 1 Stunde 25 Minuten 20 Sekunden, zuzüglich
Datei-I/O, Prüfungen und Visualisierung. Der Anteil abgedeckter Knoten ist kein
Abstand zum unbekannten Optimum.
