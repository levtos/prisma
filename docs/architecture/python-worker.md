# Python-Ausführer

[Design §5](../design-prisma-2.0.md) · [Austauschvertrag](extensions-v1.md) · [Entscheidung 0037](../adr/0037-gespeicherte-erweiterungen.md)

Dieses Dokument beschreibt, wie Prisma Python-Werkzeuge ausführt, was die beiden Schutzstufen leisten und woher Grenzen und Bibliotheken kommen. Verträge, Oberfläche und CLI für Werkzeuge folgen in Paket 5 und 6.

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
