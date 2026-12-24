# Messwerte zu Prisma 2.0, Paket 9

Vorher ist der Stand nach Paket 8 (`6dd3f49`), nachher der Stand dieses Pakets. Zeiten
und Größen sind Ziele, keine Sperren. Alle Daten sind erfunden. Die Läufe startest du
mit `python -m tests.load`, siehe [operations.md](operations.md#messläufe-und-störfälle).

Ein GitHub-Runner und ein Windows-Rechner sind nicht dein Gerät. Vergleiche deshalb
nur Werte aus derselben Tabelle.

## Haushalte bis zum Zehnfachen und darüber

Fassungen/Verträge, ein Windows-Rechner mit PostgreSQL, 95 von 100 Änderungen (vorher
je 100, nachher je 40). Dieselben Läufe sind auch in der CI bestanden:
[klein und mittel](https://github.com/levtos/prisma/actions/runs/51679415738),
[groß](https://github.com/levtos/prisma/actions/runs/51679418917).

| | 20/12 vorher | nachher | 1000/500 vorher | nachher | 2000/1000 vorher | nachher | Ziel |
|---|---|---|---|---|---|---|---|
| Liste | 71 ms | 65 ms | 71 ms | 70 ms | 80 ms | 78 ms | 2 s |
| Speicherquittung | 9 ms | 9 ms | 9 ms | 9 ms | 9 ms | 10 ms | 1 s |
| Vorschau | 59 ms | 29 ms | 1,1 s | 0,22 s | 2,0 s | 0,40 s | 5 s |
| Umschalten | 93 ms | 39 ms | **2,4 s** | 0,35 s | **4,5 s** | 0,67 s | 2 s |
| Alle Nutzer, Vorschau | 0,2 s | 0,08 s | **8,6 s** | 1,2 s | **16,3 s** | 2,5 s | 5 s |
| Alle Nutzer, Umschalten | 0,07 s | 0,03 s | **2,4 s** | 0,83 s | **4,5 s** | 1,5 s | 2 s |
| Erste Liste nach dem Start | 0,3 s | 0,07 s | **3,4 s** | 0,07 s | **3,5 s** | 0,08 s | 2 s |
| Schreiber je Commit | 7 ms | 6 ms | 169 ms | 10 ms | 313 ms | 21 ms | wächst nicht mit |
| Geschriebene Zeilen je Änderung | 48 | 30 | 1512 | 30 | 3012 | 30 | wächst nicht mit |
| App-Start | 0,4 s | 0,16 s | 0,6 s | 0,7 s | 1,3 s | 1,0 s | höchstens +5 s |

Fett: Ziel verfehlt. Die erste Liste ist schnell, weil Prisma die Dateien nach dem
Start im Hintergrund liest. Das dauert bei 1000 Fassungen 3,4 s. Öffnest du die Liste
in dieser Zeit, wartest du den Rest ab.

Bei der Live-Verbindung schrumpft eine Änderung mit 500 Verträgen von 366 984 auf
4623 Bytes und von 12,2 auf 0,1 ms.

## Verlauf mit 3 Millionen Zeilen

| | vorher | nachher |
|---|---|---|
| Erste Seite | 3,2 s | 2,8 ms |
| Ein Vertrag | 1,4 s | 2,4 ms |
| Ein Vertrag, ältere Zeilen | 1,4 s | 2,4 ms |
| Messwerte | 1,8 ms | 1,0 ms |
| Unveränderte Antwort | 1383 Bytes | 421 Bytes |

**Update:** Der Start dauert 0,1 s länger. Der Rest läuft im Hintergrund, 7 Minuten
mit Pausen. Der Schreiber wartet dabei höchstens 202 ms, 99 von 100 Mal unter 18 ms.
Bis dahin liest der Verlauf wie vorher, im schlechtesten Fall in 3,8 s.

**Aufräumen**, nur auf deinen Klick:

| | Vorschau | Lauf | längste Schreibpause | frei geworden |
|---|---|---|---|---|
| Alte Sicherungskopien (3,0 Mio. Zeilen) | 101 s | 102 s | 7 ms, in der Vorschau 66 ms | 6,8 GB |
| Doppelte Zeilen (2,4 von 3,0 Mio.) | 369 s | 437 s | 33 ms | 5,8 GB |

Der Verlauf braucht danach mit Indizes 1,4 statt 6,7 GB. Seiten lesen sich weiter in unter 3 ms.
Wie viel bei dir frei wird, hängt davon ab, wie oft sich Antworten wiederholen. Das
sagt dir die Vorschau.

## Frühere Fassungen

100 alte Gesamtdokumente mit je 1,8 MB, 1000 Quellen.

| Frage | vorher | nachher |
|---|---|---|
| Verlauf einer Quelle | 230 ms | 0,4 ms |
| Neue Quelle prüfen | 152 ms | 0,3 ms |
| Sensorprofil | 166 ms | 0,2 ms |
| Definition | 105 ms | 1,1 ms |
| Katalog | 107 ms | 0,6 ms |

Das Sammeln dauert einmal 2,4 s im Hintergrund, 1,3 MB kommen dazu.

## Stockende Oberfläche bei großen Übernahmen (#258)

Längste Verzögerung der App, während sie 12 000 Katalogeinträge übernimmt, in der CI.
Die Spalte vorher nennt zwei Läufe, weil die Werte stark schwanken.

| Weg | vorher | nachher | Ursache |
|---|---|---|---|
| Klassen | 102 bis 210 ms | 127 ms | Speicherbereinigung |
| Dateiimport | 75 bis 240 ms | 98 ms | Speicherbereinigung |
| Titel | 251 bis 537 ms | 231 ms | Speicherbereinigung, Entpacken des Plans |
| Entwurf | 684 bis 913 ms | 123 ms | Katalogvergleich direkt in der Ereignisschleife |

Der Vergleich läuft jetzt neben der Schleife und ist selbst ein Viertel schneller. Was
seit dem Start geladen ist, durchsucht die Speicherbereinigung nicht mehr. Das Ziel von
100 ms erreicht nur der Dateiimport. Der Rest entsteht, wenn 12 000 Einträge auf einmal
entpackt werden. Das Profil liefert der Workflow "Load probes" mit `activation`
([vorher](https://github.com/levtos/prisma/actions/runs/51678312734),
[nachher](https://github.com/levtos/prisma/actions/runs/51679145980)).

## Image und Start

| | vorher | nachher |
|---|---|---|
| Image entpackt | 1277 MiB | 884 MiB |
| Download | 421 MiB | 333 MiB |
| Rechenprozess, Kaltstart | 248 ms | 58 ms |
| Mittlere Bibliothek, Kaltstart | 300 ms | 95 ms |
| Gesundheitsprüfung (lokal) | 320 ms | 128 ms |

Einzelheiten stehen in [python-worker.md](architecture/python-worker.md#platz).

## Störfälle und Kalenderjahr

[Störfälle](https://github.com/levtos/prisma/actions/runs/51679422292), kleiner
Haushalt, mit und ohne gleichzeitige Probe: alle bestanden. 2000 Meldungen auf einmal:
die jüngste bleibt, die Lücke ist vermerkt. Wiederkehr nach Verbindungsverlust und
vollem Laufwerk in 0,04 s. Ein klemmendes Werkzeug hält den Schreiber höchstens 16 ms
auf. Bei 50 ms Verzögerung je Datenbankpaket braucht ein Wechsel 4,8 s (vorher 5,5 s).

[Kalenderjahr](https://github.com/levtos/prisma/actions/runs/51679425909): 366 Tage,
16 768 Prüfungen, 32 Neustarts, 8 Stillstände, 6 Datenbankstörungen, 48 sichtbare
Lücken, dieselben Zahlen wie vorher. Die Datenbank wächst auf 70 statt 76 MB.
