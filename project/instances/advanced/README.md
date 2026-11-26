# COMMANDO Instanzen
| Kategorie | Insgesamt | Größte Knotenzahl | Ergänzung |
|---|---:|---:|---|
| lager_labyrinth | 119 | 1.000.000 | Wenige/viele Zyklen, größere Reichweiten, große Skalierungsfälle |
| verteilnetz_hubs | 114 | 500.000 | Höhere Dichte, acht getrennte Bezirke mit Verbindungspfaden, weitere Reichweiten |
| campus_ringnetz | 115 | 500.000 | Wenige/viele Fernlinks und weitere Reichweiten bei erhaltenem Ring |
| industriehallen | 113 | 500.000 | Lange Gänge, zusätzliche Routen, größere Hallen und weitere Reichweiten |
| reales_flugnetz | 51 | 3.188 | Öffentliche OpenFlights-Daten: Welt, USA, europäische Auswahl und Weltausschnitte |

## Wie k gewählt wurde

k ist bewusst **kleiner als die zur Vollabdeckung nötige Stationszahl**. Ein
Verfahren muss also entscheiden, welche Gebiete sich mit knappen Stationen lohnen.
Der genaue Vollabdeckungsbedarf muss dafür nicht bekannt sein.

Für jeden Ursprung v berechnet der Generator sein Reichweitengebiet
`D(v) = {u : dist(u,v) <= r(v)}`. Daraus wird eine Fractional-Set-Cover-Relaxierung
gebildet:

```text
minimiere sum_v x(v)
unter sum_{v: u in D(v)} x(v) >= 1   für jeden Knoten u
      x(v) >= 0.
```

Bei einheitlicher Reichweite eins entspricht dies Fractional Dominating Set.
Die Relaxierung lässt Ganzzahligkeit und Zusammenhang weg. Ihr Optimum ist daher
eine **untere Schranke L** für die Stationszahl zur vollständigen Abdeckung.
Ein gewöhnliches oder fraktionales Vertex Cover überdeckt Kanten und liefert
auf diesen allgemeinen Graphen nicht dieselbe Schranke.

Bei Graphen bis 5.000 Knoten wird das LP mit SciPy/HiGHS und einem Zeitlimit von
drei Sekunden bearbeitet. Die Methode und der Solverstatus stehen für jede
Graph-Reichweiten-Konfiguration in den Metadaten.
Für größere Graphen wird eine schnell berechenbare duale Gewichtung oder Packung
verwendet. Das ist ebenfalls eine gültige untere Schranke, muss aber nicht das
LP-Optimum sein. Die verwendete Methode steht in `bound_method`.

Aus der zertifizierten Schranke entstehen die Budgets

```text
k = max(1, floor(0.25 * L))
k = max(1, floor(0.50 * L))
k = max(1, floor(0.90 * L)).
```

Doppelte Werte werden zusammengelegt. Kleine Graphen können deshalb weniger
als drei Budgets besitzen; Fälle mit k=1 dienen auch als einfache Kontrollen.
Bei allen gespeicherten Instanzen wird zusätzlich **k < L** exakt geprüft.
Damit ist vollständige Abdeckung garantiert unmöglich. Die Faktoren sind
experimentelle Grade der Ressourcenknappheit, keine aus realen Betriebskosten
abgeleiteten Budgets und keine Prozentsätze eines bekannten exakten Optimums.