# Unabhängige öffentliche OpenFlights Daten

Contains information from OpenFlights / Airline Route Mapper, available under
the [Open Database License ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
Individual contents are available under [DbCL 1.0](https://opendatacommons.org/licenses/dbcl/1-0/).
Die mitgelieferte originale Datenlizenz steht in [LICENSE](LICENSE).

## Direkte Herkunft

Die Dateien wurden am 26. November 2026 **direkt aus dem öffentlichen
OpenFlights-Projekt** heruntergeladen. Sie stammen nicht aus dem Downloads-Ordner
und nicht aus Instanzen anderer Gruppen.

- Projekt: [OpenFlights auf GitHub](https://github.com/jpatokal/openflights)
- Dokumentation: [Airport, airline and route data](https://openflights.org/data.php)
- Festgeschriebene Version: `a438edcb869bd882506add5abdb9ff1f4aae1ae7`
- [airports.dat](https://raw.githubusercontent.com/jpatokal/openflights/a438edcb869bd882506add5abdb9ff1f4aae1ae7/data/airports.dat)
- [routes.dat](https://raw.githubusercontent.com/jpatokal/openflights/a438edcb869bd882506add5abdb9ff1f4aae1ae7/data/routes.dat)

[sources.json](sources.json) enthält URLs, Version, SHA256, Filterstatistiken und
die resultierenden Graphgrößen. `import_openflights.py` prüft die archivierten
Dateien gegen festgehaltene SHA256-Werte, bevor es Instanzen erzeugt.

Laut Projektdokumentation ist der Routendatensatz ein **historischer Stand aus
Juni 2014**, der seitdem nicht fortlaufend aktualisiert wurde. Die Flughafentabelle
ist ein separat gepflegter Snapshot. Es handelt sich um reale historische
Netztopologie, nicht um einen aktuellen Flugplan. Nicht mehr zuordenbare
Flughafen-IDs werden ausgeschlossen.

## Transformation

1. Flughafen- und Routentabellen anhand der OpenFlights-Flughafen-IDs verbinden.
2. Nur Nonstop-Verbindungen mit bekannten Flughafen-IDs verwenden; Selbstschleifen
   entfernen. Fehlende IDs und ausgeschlossene Datensätze werden gezählt.
3. Airlines, mehrfache Verbindungen und Richtungen zu einem einfachen
   **ungerichteten** Graphen zusammenfassen. Eine Kante bedeutet somit eine im
   Snapshot belegte Verbindung, nicht einen aktuell beidseitig buchbaren Flug.
4. Je Auswahl die größte Zusammenhangskomponente verwenden. Zusätzlich werden
   zusammenhängende, vollständig induzierte Teilnetze des Weltgraphen gebildet.
   Es werden keine künstlichen Kanten hinzugefügt.
5. Neu von 1 bis n nummerieren. `openflights_airport_ids` in den Graphmetadaten
   ordnet jede neue Nummer der originalen Flughafen-ID zu.
6. Reichweiten und k neu für COMMANDO modellieren. Diese Größen sind keine
   erhobenen Eigenschaften eines realen Servicebetriebs.

Nach diesen Filtern hat das Grundnetz 3.214 Flughäfen und 18.858 ungerichtete
Kanten. Seine größte Komponente umfasst 3.188 Flughäfen und 18.833 Kanten.
Die größte US-Komponente hat 541 Flughäfen und 2.780 Kanten; die dokumentierte
europäische Länderauswahl hat 422 Flughäfen und 3.914 Kanten.

Die europäische Auswahl besteht aus Deutschland, Frankreich, Großbritannien,
Spanien, Italien, Niederlande, Belgien, Schweiz, Österreich, Polen, Portugal,
Dänemark, Schweden, Norwegen, Finnland, Irland, Griechenland und Tschechien.
Sie ist keine vollständige Definition Europas.

Die 17 Graph-Reichweiten-Konfigurationen verwenden diese drei Komponenten sowie
Weltausschnitte mit 1.000 und 2.000 Flughäfen. Mehrere Konfigurationen teilen
dieselbe Topologie und unterscheiden sich in den Reichweiten; sie sind keine
17 unabhängig erhobenen Verkehrsnetze.

## Reales Planungsproblem und Grenzen

Gesucht werden wenige Servicestützpunkte, von denen aus möglichst viele Flughäfen
mit einer begrenzten Zahl von Verbindungen betreut werden können. Das betreute
Teilnetz soll zusammenhängen. Alle Flughäfen und Standorte sind im Modell gleich
gewichtet. Flugzeiten, Frequenzen, Airlines, Einreisebedingungen und Kapazitäten
werden nicht modelliert. Die Fälle dienen dem Algorithmenvergleich und nicht
einer operativen Reise- oder Einsatzplanung.

Quell- und abgeleitete Flugnetzdaten werden unter ODbL 1.0 bereitgestellt; die
Datenlizenz ist von den selbst geschriebenen Generatorprogrammen zu unterscheiden.
