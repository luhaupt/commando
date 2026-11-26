# Reales Flugnetz aus unabhängigen öffentlichen Daten

51 COMMANDO-Dateien auf Basis direkt vom OpenFlights-Projekt bezogener Daten.
Es wurden keine Instanzen oder Quelldaten anderer Gruppen verwendet.

Contains information from OpenFlights / Airline Route Mapper, available under
the [Open Database License ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
Die originale Datenlizenz ist in `LICENSE` beigefügt; einzelne Inhalte stehen
unter [DbCL 1.0](https://opendatacommons.org/licenses/dbcl/1-0/).

Knoten sind Flughäfen, Kanten aus belegten Nonstop-Routen abgeleitete ungerichtete
Verbindungen. Gesucht werden höchstens k Servicestützpunkte, die möglichst viele
Flughäfen einer zusammenhängenden Servicezone betreuen. Radien zählen eine oder
zwei Netzverbindungen; sie sind synthetische Einsatzgrenzen. Richtungen, Airlines,
Frequenzen, Zeiten und Standortverbote werden abstrahiert.

Die OpenFlights-Routendaten sind historisch, laut Anbieter Stand Juni 2014.
Sie sind keine aktuellen Flugpläne. Beispiele umfassen das größte zusammenhängende
Weltnetz, die USA, eine dokumentierte europäische Auswahl und induzierte
Weltausschnitte. Es werden keine künstlichen Kanten hinzugefügt.

k liegt wie bei den anderen Kategorien unter einer exakt zertifizierten
Vollabdeckungsuntergrenze. Die konkreten Werte stehen im Manifest eine Ebene höher.

Version, SHA256, Transformationen, Länderauswahl und Grenzen sind im
[unabhängigen Quellennachweis](../../../data/openflights/README.md) dokumentiert.
Die jeweilige Zuordnung von Knotennummern zu echten OpenFlights-Flughafen-IDs
steht in den Graphmetadaten unter `openflights_airport_ids`.
