# Python-Ausführer

[Design §5](../design-prisma-2.0.md) · [Austauschvertrag](extensions-v1.md) · [Entscheidung 0037](../adr/0037-gespeicherte-erweiterungen.md)

Dieses Dokument beschreibt, wie Prisma Python-Werkzeuge ausführt, was die beiden Schutzstufen leisten und woher Grenzen und Bibliotheken kommen. Verträge und CLI für Werkzeuge beschreibt [tools-v1.md](tools-v1.md) (Paket 5), die Oberfläche folgt in Paket 6.

## Aufbau

| Teil | Identität | Aufgabe |
|---|---|---|
| App (`adapters/python_worker.py`) | 10001 | Prüft Vorspann, Bedarf und Antwort. Kennt weder Prozesse noch Schutzmechanismen |
| Wächter (`prisma_worker.guard`) | 10002, ohne Capabilities, leere Umgebung | Prüft den Schutz, führt einen Auftrag nach dem anderen, misst und bricht ab |
| Warme Basis je Bibliotheksprofil | 10002, selbst gesperrt | Lädt die Bibliotheken einmal vor. Sieht nie einen Werkzeugtext oder Haushaltsdaten |
| Kind | 10002, endgültig gesperrt | Rechnet genau einmal und endet |

Die App spricht über einen lokalen Socket mit dem Wächter: vier Byte Länge, dann ein JSON-Objekt. Der Kernel nennt dem Wächter die Identität des Anrufers. Der Aufrufer wählt nur eine Budgetklasse beim Namen. Grenzen, Lockerungen und interne Module sind über den Socket nicht erreichbar.

Fällt der Wächter aus, sind nur Python-Werte nicht verfügbar. Die App wartet nie auf ihn, und die Startschleife bringt ihn nach fünf Sekunden zurück.

**Austausch.** `prisma_worker` nutzt nur die Standardbibliothek und kennt Prisma nicht, bis auf die Selbstprüfung aus Paket 0. Die Importregeln in `pyproject.toml` erzwingen das. Sobald das gemeinsame Paket aus Kaleido #33 vorliegt, ersetzt es `Supervisor.run` oder den ganzen Prozess hinter dem Socket. `python_tool.py` und der Adapter bleiben.

## Schutzstufen

Die Selbstprüfung nennt nur Kandidaten. Freigegeben wird die höchste Stufe, deren Gegenproben alle scheitern lassen, was scheitern muss.

| Mechanismus | Grundschutz | Voll |
|---|---|---|
| Frisches Kind in eigener Prozessgruppe je Rechnung | ja | ja |
| rlimits: CPU, Prozesse, Dateigröße, Speicherabbild, Daten, Adressraum | ja | ja |
| seccomp, alles verboten außer einer kurzen Liste | ja | ja |
| Landlock, nur Laufzeit und Bibliotheken lesbar | ja | ja |
| RSS der Gruppe alle 20 ms, Abbruch der Gruppe | ja | ja |
| cgroup v2: Speicher, kein Swap, Prozesszahl, CPU-Kontingent, `cgroup.kill` | nein | ja |

Geteilte Speicherseiten sind verboten, mit einer Ausnahme: Eine ohnehin lesbare Datei darf nur lesend eingeblendet werden. `timezonefinder` braucht das für seine Kartendaten. Die warme Basis darf beim Laden ihre eigenen Prozessangaben unter `/proc` lesen, das Kind nicht mehr.

Der Wächter bestätigt die Sperre des Kindes von außen über `/proc`, bevor er den Werkzeugtext sendet. Nach jeder Rechnung weist er nach, dass die Gruppe leer ist. Gelingt das nicht, sperrt er Python.

Fehlt einer der beiden Filter, müssen die übrigen Mechanismen dieselben Gegenproben bestehen. seccomp allein genügt dafür. Landlock allein genügt nicht, weil es Prozesse und UDP nicht begrenzt. Fehlen beide, bleibt Python ohne Versuch gesperrt.

| Grund | Bedeutung |
|---|---|
| `proven` | Alle Gegenproben bestanden |
| `no_filter` | seccomp und Landlock fehlen |
| `probe_failed` | Eine Gegenprobe ist gescheitert. `attempts` nennt sie samt Befund |
| `unsupported_target` | Kein geprüftes Ziel. Geprüft ist nur Linux auf x86_64 |
| `privileged_identity` | Der Wächter läuft als root |
| `cleanup_not_confirmed` | Eine beendete Gruppe war nicht nachweislich leer |
| `checking`, `not_checked`, `not_running` | Prüfung läuft, steht aus oder der Wächter antwortet nicht |

**In Home Assistant** hängt der Supervisor cgroups nur lesbar ein. Erwarte dort Grundschutz. Welche Stufe dein System erreicht, siehst du unter Einstellungen im Systemzustand.

## Grenzen

| Klasse | CPU | Gesamtfrist | Speicher | Antwort |
|---|---|---|---|---|
| klein | 1 s | 3 s | 128 MiB | 256 KiB |
| groß | 8 s | 10 s | 512 MiB | 256 KiB |

Die Gesamtfrist beginnt mit dem Einreihen und schließt den Kaltstart ein. Gleichzeitig läuft eine Rechnung. Höchstens zwei Profile bleiben warm, eine Basis wird nach 500 Aufträgen, bei wachsendem Speicher und nach jedem Grenzverstoß ersetzt. Drei gleiche Fehler eines Einsatzes in fünf Minuten pausieren ihn für eine Minute. Danach verdoppelt sich die Pause bis höchstens 30 Minuten.

Im Kind sind Zufall und Hash-Startwert fest. Echter Zufall des Kernels bleibt erreichbar, weil Bibliotheken ihn beim Laden brauchen. Deshalb führt Prisma jedes Beispiel zweimal aus und lehnt abweichende Ergebnisse ab.

## Gegenproben

`src/prisma_worker/probes.py` enthält echte Ausbruchsversuche mit rohen Systemaufrufen. Der Wächter führt sie bei jedem Start aus. `tests/isolation/test_worker_escape.py` führt dieselben Texte zusätzlich ohne Sperre aus und verlangt dort Erfolg. So zählt kein Versuch als Beleg, der ohnehin gescheitert wäre.

| Ziel | Versuche |
|---|---|
| Dateien | lesen, auflisten, schreiben, anlegen, kürzen, umbenennen, Rechte ändern, löschen, Laufzeit ändern, fremder Prozessspeicher und fremde Umgebung, Gerät |
| Netz | TCP, UDP, Unix-Socket, Raw, Netlink, io_uring |
| Prozesse | fork, clone, Thread, exec, Signal, ptrace, neue Sitzung, Grenze anheben |
| Maschinencode | ausführbare und geteilte Seiten, Schutz ändern, memfd |
| Ressourcen | Endlosschleife, Warten, Speicher mit jeweils nur einer Grenze, zu große und endlose Ausgabe |
| Trennung | veränderte Modulvariablen, sauberer Folgeauftrag |

Der Workflow [Python isolation](../../.github/workflows/python-isolation.yml) prüft beide Stufen auf echtem Linux und danach das fertige Image mit seinem echten Startskript.

## Bibliotheken

`src/prisma_worker/libraries.json` ist der ausgelieferte Katalog. Prisma prüft den Bedarf eines Werkzeugs dagegen, bevor es rechnet. Aufgenommen ist eine Bibliothek nur, wenn ihre Beispielrechnung **im fertigen Image, abgeschottet und ohne Netz** das richtige Ergebnis liefert, bei jeder Wiederholung dasselbe. `python -m prisma_worker.admission` führt diese Prüfung aus. Ihr Ergebnis gilt nur für dieses Image auf dieser Architektur.

Von 78 Entscheidungen sind 74 aufgenommen, 2 gesperrt und 2 unverträglich. Alle Messwerte samt Stückliste mit 116 Paketen, Lizenzen und Größen stehen in [python-libraries-amd64.json](python-libraries-amd64.json).

### Wie die Startwerte entstanden sind

Gemessen mit 30 kalten und je 30 ersten und warmen Rechnungen pro Bibliothek im Grundschutz, CPython 3.14.5, glibc 2.36, [Lauf in CI](https://github.com/Levtos/prisma/actions/runs/51678316010). Ein GitHub-Runner ist nicht dein Gerät. Die Werte sind Ziele und keine Gates.

Die kleine Klasse passt, wenn über der warmen Basis noch 64 MiB für die Rechnung bleiben und ein Kaltstart höchstens zwei Drittel der Gesamtfrist braucht. Das gilt für 62 Bibliotheken: höchstens 62 MiB Basis und 383 ms Kaltstart. Die übrigen 12 brauchen die große Klasse: höchstens 174 MiB Basis, 133 MiB Spitze und 2486 ms Kaltstart. Der Katalog führt weiter 61 in der kleinen Klasse, denn eine Bibliothek liegt genau an der Grenze. Damit bleibt in beiden Klassen Reserve, und die Startwerte aus dem Design gelten unverändert.

`RLIMIT_DATA` und `RLIMIT_AS` setzt der Wächter je Rechnung aus der tatsächlich gemessenen Basis. Die native Reservierung einer Bibliothek zählt so nicht gegen dein Werkzeug.

| Profil | Bibliotheken | Basis MiB | Kaltstart ms | Beispiele |
|---|---|---|---|---|
| Zeit und Kalender | 9 | 34 | 168 | alle richtig |
| Astronomie und Kalenderrechnung | 10 | 66 | 421 | alle richtig |
| Mathematik und Statistik | 10 | 238 | 1768 | alle richtig |
| Signale, Farben und Bilder | 9 | 190 | 1590 | alle richtig |
| Einheiten und Geodaten | 9 | 72 | 395 | alle richtig |
| Wetter, Energie und Stoffwerte | 8 | 236 | 3779 | alle richtig |
| Formate und Prüfung | 9 | 35 | 175 | alle richtig |
| Abfragen, Vergleiche und Hilfen | 10 | 91 | 415 | alle richtig |
| Vergleich: 1 Bibliothek | 1 | 21 | 61 | alle richtig |
| Vergleich: 13 Bibliotheken | 13 | 50 | 237 | alle richtig |
| Vergleich: 30 Bibliotheken | 30 | 269 | 2057 | alle richtig |

### Platz

Vor dem Vorübersetzen entfernt `wuschel/libraries/slim.py`, was keine Rechnung erreicht: Tests, Beispiele, Anleitungen, Testberichte, Kopfdateien, Quelltexte und Typhinweise. Was ein bleibendes Modul einbindet, bleibt, auch wenn es in einem Testordner liegt. Lizenzen, Paketangaben und Daten bleiben ebenfalls. Native Bibliotheken verlieren ihre Symboltabellen. Lädt eine danach nicht mehr, kommt ihr Original zurück, das traf auf zwei zu. Alle 74 Bibliotheken bestehen die Aufnahmeprüfung im fertigen Image wie vorher.

| in MiB | ohne Bibliotheken | vorher | nachher |
|---|---|---|---|
| Image entpackt | 177 | 1277 | 884 |
| Download mit gzip | 66 | 421 | 333 |
| Bibliotheken entpackt | - | 1120 | 754 |

Gemessen im [Lauf in CI](https://github.com/Levtos/prisma/actions/runs/51678316010). Die Werte ohne Bibliotheken sind durch Abzug berechnet, die Kompression mit gzip nachgestellt. Das Entfernen allein änderte die Kaltstarts kaum (zwischen 71 ms schneller und 44 ms langsamer, [Lauf davor](https://github.com/Levtos/prisma/actions/runs/51611053786)).

### Start

Das Python-Image liefert seine Standardbibliothek ohne vorübersetzten Bytecode, und im Betrieb schreibt niemand welchen. Jeder Start übersetzte sie deshalb neu: die App, jeder Rechenprozess und jede Gesundheitsprüfung. Das Image enthält den Bytecode jetzt, auch für Prisma selbst. Das kostet 15 MiB entpackt und 5 MiB Download.

| in ms | vorher | nachher |
|---|---|---|
| Rechenprozess ohne Bibliothek, Kaltstart | 248 | 58 |
| Mittlere Bibliothek, Kaltstart | 300 | 95 |
| Gesundheitsprüfung (lokal gemessen) | 320 | 128 |
| Module der App laden (lokal gemessen, vorher ganz ohne Bytecode) | 3666 | 1751 |

73 der 74 Bibliotheken starten 177 bis 431 ms schneller. Nur `coolprop` brauchte in diesem Lauf 0,5 s länger; schon zwischen früheren Läufen schwankte der Wert um 70 ms, der Rest ist nicht erklärt. Eine Basis braucht außerdem etwa 6 MiB weniger Speicher. Im Image lädt die App ihre Module in 1,0 s und belegt danach 108 MiB.

Geprüft und nicht übernommen:

- **Vorübersetzten Bytecode weglassen:** spart 160 MiB entpackt, verlängert aber die Kaltstarts der großen Bibliotheken auf das Zwei- bis Dreifache (`statsmodels` 1,6 auf 4,5 s, `metpy` 1,5 auf 4,1 s).
- **Gleiche Dateien zusammenlegen:** Nur 0,3 MiB sind doppelt. Die beiden Rechenkerne von `numpy` und `scipy` sind verschieden gebaut.
- **Schichten mit zstd:** Der Download sänke um etwa 28 MiB (gemessen 328 auf 300). Ob jede unterstützte Fassung von Home Assistant solche Schichten sicher lädt, ist nicht belegt.

Die Bibliotheken liegen in einer eigenen Schicht vor dem Programm. Eine Aktualisierung kann sie wiederverwenden, solange ihre Liste gleich bleibt und der Build-Zwischenspeicher sie noch hält. Nachgemessen ist das nicht. Verbrauch und Download auf deinem Gerät sowie die Reserve von Home Assistant sind nicht gemessen und bleiben unbekannt.

### Alle 78 Entscheidungen

Basis und Spitze in MiB, Zeiten als 95-%-Wert in ms, Platz in MiB mit allen Abhängigkeiten. Geteilte Pakete zählen in jeder Zeile mit.

| Bibliothek | Klasse oder Grund | Basis | Spitze | Kaltstart | Rechnung | Platz |
|---|---|---|---|---|---|---|
| python-dateutil 4.0.0 | klein, groß | 21 | 15 | 63 | 26 | 0.9 |
| tzdata 2026.6 | klein, groß | 22 | 17 | 74 | 31 | 0.6 |
| holidays 0.111 | klein, groß | 24 | 18 | 84 | 32 | 6.3 |
| workalendar 17.0.0 | klein, groß. Mondkalender nur von 1900 bis 2099 | 27 | 20 | 107 | 26 | 3.8 |
| convertdate 2.4.1 | klein, groß | 22 | 17 | 70 | 26 | 2.4 |
| lunardate 0.3.0 | Gesperrt: rechnet außerhalb von 1900 bis 2099 ohne Fehler falsch. Ersatz: Eigene Rechnung mit geprüftem Jahresbereich | – | – | – | – | – |
| isodate 0.7.2 | klein, groß | 21 | 15 | 63 | 27 | 0.1 |
| icalendar 7.3.3 | klein, groß | 27 | 20 | 115 | 29 | 1.9 |
| recurring-ical-events 3.10.3 | klein, groß | 28 | 21 | 120 | 30 | 2.1 |
| croniter 8.0.0 | klein, groß | 24 | 17 | 88 | 27 | 1.0 |
| astral 3.2 | klein, groß | 21 | 16 | 65 | 26 | 0.7 |
| ephem 4.2.1 | klein, groß | 21 | 16 | 63 | 26 | 2.1 |
| skyfield 1.55 | klein, groß | 40 | 31 | 151 | 31 | 41.3 |
| sgp4 2.27 | klein, groß | 22 | 16 | 62 | 25 | 0.4 |
| jplephem 2.24 | klein, groß | 32 | 21 | 111 | 26 | 40.2 |
| pymeeus 0.5.12 | klein, groß | 22 | 17 | 66 | 29 | 2.3 |
| suntime 1.3.2 | klein, groß | 21 | 15 | 61 | 26 | 0.9 |
| astropy 8.0.3 | nur groß | 62 | 50 | 383 | 31 | 62.8 |
| pyerfa 2.0.1.5 | klein, groß | 34 | 24 | 109 | 26 | 41.3 |
| pyluach 2.3.0 | klein, groß | 21 | 15 | 63 | 27 | 0.1 |
| numpy 2.5.5 | klein, groß | 35 | 25 | 111 | 27 | 40.0 |
| scipy 1.18.1 | nur groß | 103 | 76 | 769 | 37 | 123.3 |
| pandas 3.1.2 | nur groß | 74 | 62 | 308 | 37 | 68.0 |
| sympy 1.14.0 | klein, groß | 54 | 51 | 310 | 66 | 17.5 |
| mpmath 1.3.0 | klein, groß | 24 | 19 | 85 | 26 | 1.4 |
| statsmodels 0.15.0 | nur groß | 174 | 133 | 1258 | 40 | 179.2 |
| scikit-learn 1.10.0 | nur groß | 128 | 95 | 896 | 50 | 150.1 |
| sortedcontainers 2.4.0 | klein, groß | 22 | 16 | 72 | 26 | 0.1 |
| uncertainties 3.2.3 | klein, groß | 32 | 22 | 113 | 26 | 0.2 |
| networkx 3.7 | klein, groß | 36 | 29 | 199 | 29 | 4.0 |
| PyWavelets 1.9.0 | klein, groß | 36 | 26 | 125 | 27 | 42.6 |
| filterpy 2.0.0 | nur groß | 101 | 71 | 700 | 34 | 170.8 |
| bottleneck 1.6.0 | klein, groß | 33 | 22 | 108 | 26 | 40.4 |
| ruptures 1.1.10 | Unverträglich: verlangt Python unter 3.14. Ersatz: Gleitende Fenster aus numpy und scipy.signal | – | – | – | – | – |
| rapidfuzz 4.0.1 | klein, groß | 25 | 18 | 74 | 26 | 10.3 |
| colorspacious 1.1.2 | klein, groß | 34 | 25 | 112 | 27 | 40.1 |
| webcolors 25.10.0 | klein, groß | 21 | 15 | 62 | 25 | 0.0 |
| colour-science 0.4.7 | nur groß | 164 | 125 | 1300 | 37 | 46.1 |
| pillow 13.0.0 | klein, groß | 25 | 24 | 88 | 56 | 15.9 |
| imageio 2.38.2 | klein, groß | 41 | 32 | 166 | 50 | 57.1 |
| pint 0.26.2 | klein, groß | 44 | 34 | 237 | 218 | 2.2 |
| babel 2.18.0 | klein, groß | 22 | 21 | 67 | 38 | 30.4 |
| geographiclib 2.1 | klein, groß | 21 | 15 | 63 | 25 | 0.1 |
| geopy 2.5.0 | klein, groß | 36 | 28 | 176 | 27 | 0.5 |
| shapely 2.2.0 | klein, groß | 36 | 25 | 120 | 27 | 45.7 |
| pyproj 3.8.0 | klein, groß | 39 | 31 | 131 | 43 | 24.0 |
| haversine 2.9.0 | klein, groß | 32 | 21 | 105 | 26 | 0.0 |
| pycountry 26.2.16 | klein, groß | 25 | 19 | 99 | 28 | 20.1 |
| timezonefinder 8.2.5 | klein, groß | 41 | 37 | 172 | 704 | 107.5 |
| psychrolib 2.5.0 | klein, groß | 21 | 15 | 62 | 26 | 0.1 |
| metpy 1.7.1 | nur groß | 165 | 122 | 1193 | 39 | 231.5 |
| pvlib 0.16.2 | nur groß | 135 | 97 | 697 | 41 | 195.2 |
| windpowerlib 0.2.2 | nur groß | 83 | 63 | 368 | 31 | 70.1 |
| pythermalcomfort 4.9.1 | nur groß. Rechnet als reines Python ohne `numba` | 79 | 54 | 477 | 62 | 124.2 |
| psychrochart 0.11.1 | Unverträglich: verlangt Python unter 3.14. Ersatz: Stoffwerte aus psychrolib oder coolprop | – | – | – | – | – |
| rainflow 3.3.0 | klein, groß | 21 | 15 | 60 | 25 | 0.0 |
| fluids 1.3.1 | klein, groß | 37 | 26 | 126 | 26 | 125.7 |
| CoolProp 8.1.0 | nur groß | 95 | 82 | 2486 | 34 | 50.1 |
| pyyaml 6.0.5 | klein, groß | 22 | 15 | 77 | 26 | 0.6 |
| ruamel.yaml 0.19.1 | klein, groß | 23 | 17 | 75 | 28 | 0.5 |
| orjson 3.13.0 | Gesperrt: bekannte Sicherheitslücken ohne Korrektur, darunter vertauschte Felder. Ersatz: json aus der Standardbibliothek | – | – | – | – | – |
| msgpack 1.2.4 | klein, groß | 21 | 15 | 64 | 26 | 0.2 |
| cbor2 6.3.0 | klein, groß | 22 | 15 | 66 | 26 | 0.9 |
| defusedxml 0.7.1 | klein, groß | 21 | 16 | 64 | 30 | 0.1 |
| tomli-w 1.2.0 | klein, groß | 21 | 15 | 61 | 25 | 0.0 |
| jsonschema 4.26.0 | klein, groß | 27 | 20 | 125 | 27 | 1.3 |
| pydantic 2.14.4 | klein, groß | 25 | 25 | 91 | 96 | 7.3 |
| attrs 26.1.0 | klein, groß | 22 | 16 | 78 | 27 | 0.2 |
| jmespath 1.1.0 | klein, groß | 21 | 15 | 63 | 26 | 0.1 |
| jsonpointer 3.12 | klein, groß | 21 | 15 | 63 | 26 | 0.0 |
| jsonpatch 1.49 | klein, groß | 21 | 15 | 62 | 26 | 0.1 |
| deepdiff 9.3.0 | nur groß | 83 | 61 | 383 | 32 | 0.7 |
| more-itertools 11.2.1 | klein, groß | 21 | 15 | 67 | 25 | 0.3 |
| cachetools 8.0.5 | klein, groß | 21 | 15 | 62 | 25 | 0.1 |
| intervaltree 3.2.1 | klein, groß | 22 | 16 | 73 | 26 | 0.2 |
| python-slugify 8.0.4 | klein, groß | 25 | 19 | 76 | 26 | 0.3 |
| packaging 26.4 | klein, groß | 21 | 15 | 66 | 26 | 0.5 |
| referencing 0.37.0 | klein, groß | 24 | 18 | 99 | 27 | 1.1 |

### Bewusste Grenzen

- `numba` und `llvmlite` fehlen im Image. Sie erzeugen Maschinencode zur Laufzeit, und genau das verbietet die Sperre. `pythermalcomfort` erhält einen Ersatz, der dieselben Funktionen als normales Python ausführt.
- `mpmath` steht auf 1.3.0, weil `sympy` 1.14.0 keine neuere Fassung zulässt.
- `lunardate` kommt als Abhängigkeit von `workalendar` mit. Einzeln anbieten lässt es sich nicht. Es steht unter GPL-3.0 oder neuer.
- Zeitzonen kommen aus dem mitgelieferten `tzdata`. Der Image-Test vergleicht alle Zonen von 2020 bis 2039 mit der Uhr der App.
- Nativen Code laden Bibliotheken nur beim Aufwärmen. Neue Module gehören deshalb mit Beispiel in den Katalog.
