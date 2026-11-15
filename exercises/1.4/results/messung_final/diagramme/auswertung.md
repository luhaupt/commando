# Auswertung: messung_final

532 externe Konfigurationen; 28 Vergleiche mit klassischem Mergesort. Status laut Metadaten: complete.

Alle Laufzeiten sind Mediane. Bänder zeigen Min/Max der Wiederholungen, keine Konfidenzintervalle. Fehlende Konfigurationen werden nicht interpoliert. M und B sind Algorithmusparameter, keine veränderten Hardware-Eigenschaften.

## Vergleich auf der jeweils größten gemeinsamen Eingabe

Extern: B = 4 KiB. Das beste M mit mindestens einem Merge-Durchlauf wird nachträglich je Eingabegröße gewählt; dies ist kein Vergleich mit einer einzigen festen Konfiguration.

| Elementgröße | n | Klassisch [s] | Extern fest [s] | Bestes M mit Merge | Extern best [s] | Faktor Klassisch/Extern best |
| --- | --- | --- | --- | --- | --- | --- |
| 4 B | 2^25 | 1.4065 | 2.0254 | 64 MiB | 1.7680 | 0.796 |
| 64 B | 2^25 | 2.3673 | 2.6438 | 2 GiB | 2.1181 | 1.118 |

Extern fest bedeutet M = 256 KiB, B = 4 KiB. Faktor > 1 bedeutet: externe Variante schneller. Faktor < 1 bedeutet: klassischer Mergesort schneller.

## Große M-Werte

Die Implementierung sortiert Anfangsruns mit std::sort. Ab M >= 2D passt die gesamte Eingabe in einen Run: keine Merge-Durchläufe mehr, aber weiterhin Hilfsarray-Allokation. Das ist ein eigener Vergleichsfall und kein klassischer Mergesort. Offene Punkte markieren solche Fälle in den Laufzeitdiagrammen.

| Elementgröße | Größtes n | M | ns/Schlüssel | Merge-Durchläufe |
| --- | --- | --- | --- | --- |
| 4 B | 2^25 | 16 KiB | 112.18 | 14 |
| 4 B | 2^25 | 64 KiB | 71.26 | 4 |
| 4 B | 2^25 | 256 KiB | 60.36 | 2 |
| 4 B | 2^25 | 1 MiB | 57.03 | 2 |
| 4 B | 2^25 | 4 MiB | 53.66 | 1 |
| 4 B | 2^25 | 16 MiB | 54.66 | 1 |
| 4 B | 2^25 | 64 MiB | 52.69 | 1 |
| 4 B | 2^25 | 128 MiB | 53.05 | 1 |
| 4 B | 2^25 | 256 MiB | 48.66 | 0 |
| 4 B | 2^25 | 512 MiB | 48.68 | 0 |
| 4 B | 2^25 | 1 GiB | 48.67 | 0 |
| 4 B | 2^25 | 2 GiB | 48.68 | 0 |
| 4 B | 2^25 | 4 GiB | 48.66 | 0 |
| 4 B | 2^25 | 8 GiB | 48.66 | 0 |
| 64 B | 2^25 | 16 KiB | 143.19 | 18 |
| 64 B | 2^25 | 64 KiB | 97.82 | 6 |
| 64 B | 2^25 | 256 KiB | 78.79 | 3 |
| 64 B | 2^25 | 1 MiB | 71.66 | 2 |
| 64 B | 2^25 | 4 MiB | 70.57 | 2 |
| 64 B | 2^25 | 16 MiB | 63.15 | 1 |
| 64 B | 2^25 | 64 MiB | 63.53 | 1 |
| 64 B | 2^25 | 128 MiB | 64.69 | 1 |
| 64 B | 2^25 | 256 MiB | 65.09 | 1 |
| 64 B | 2^25 | 512 MiB | 64.75 | 1 |
| 64 B | 2^25 | 1 GiB | 63.72 | 1 |
| 64 B | 2^25 | 2 GiB | 63.12 | 1 |
| 64 B | 2^25 | 4 GiB | 58.83 | 0 |
| 64 B | 2^25 | 8 GiB | 58.85 | 0 |

## Diagramme lesen

- `laufzeit`: absolute Zeit bei ausgewählten festen M-Werten und klassischem Mergesort.
- `zeit_pro_schluessel`: dieselben Konfigurationen in ns pro Schlüssel.
- `einfluss_M` / `einfluss_B`: Zeit pro Schlüssel; gestrichelte horizontale Referenzen sind Zeiten des klassischen Mergesorts.
- `cache_vergleich`: Eingabegröße mit gemeldeten Cache-Kapazitäten. Eine Grenzüberschreitung beweist keine Ursache.

Die Vergleiche zeigen die Gesamtkosten der Implementierungen: unter anderem std::sort-Anfangsruns, Heap-Verwaltung, Kopieren und Allokation. Sie isolieren keine einzelnen Cache-Effekte. Es liegen keine Hardware-Zähler oder Messungen der tatsächlich ausgeführten CPU-Kerne vor.

[Gesamtes Diagramm-PDF](diagramme.pdf). Einzelne Grafiken liegen als PNG und PDF daneben.
