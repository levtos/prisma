# ADR 0037 · Gespeicherte Erweiterungen und getrennte Ausführung

Status **Angenommen** ([Go vom 21.12.2026](https://github.com/levtos/prisma/issues/303#issuecomment-7906440767)), Prisma #303, nur für 2.0. [Design und Prüfkriterien](../design-prisma-2.0.md).

## Anlass und Reichweite

Neue Berechnungen sollen ohne neuen Kern ausgeliefert werden können. Wir heben in [0003](0003-declarative-platform.md) ausschließlich das Verbot gespeicherten Codes für geprüfte, versionierte Erweiterungstexte in PostgreSQL auf. Die Registry lebt dort. Die bisherige deklarative Sprache bleibt lesbar. Keine ausführbaren Freitexte in Quellen, Feldern, Parametern oder Ansichten. Der Hauptprozess führt keinen fremden Code aus.

## Entscheidung

Der Kern bindet feste Eingaben, Zeit, Budget und Fassung. Python läuft abschaltbar mit festen Bibliotheken in einem getrennten Prozess. Der Kern prüft jeden Vorschlag und entscheidet allein über Wahrheit, Reihenfolge und Zustand. [0006](0006-instance-parameters.md) trennt Einstellungen von Beobachtungen. [0030](0030-freshness-templates-evidence.md) und [0034](0034-wahrheit-hat-vorfahrt.md) gelten auch unter Last.

[0026](0026-import-export.md) erhält eine eigene Paketart für zunächst inaktiven Quelltext. Das alte Format bleibt frei von ausführbaren Inhalten. [0036](0036-mcp-lesezugang.md) und die Entwurfsrechte aus #106 erhalten keine zusätzlichen Befugnisse. Für control#83 ergänzen wir getrennte, abschaltbare Schreibschlüssel bis zur Aktivierung mit obligatorischer Probe, Schutzprüfung und Beleg.

### Zwei Schutzstufen für Python

Die reine Selbstprüfung aus Paket 0 berichtet im ersten 2.0-Beta-Image auf deinem HA über die verfügbaren Mechanismen. Sie führt keinen fremden Text aus und erteilt keine Freigabe. Der Bericht bestimmt den Umfang der Zielprüfungen in Paket 4. Die Diagnose zeigt die höchste nachgewiesene Stufe, das Profil und den Grund für die Auswahl.

- **Grundschutz** benötigt keine cgroups. Jede Rechnung läuft in einem frischen Kind in eigener Prozessgruppe. `RLIMIT_CPU`, `RLIMIT_NPROC`, `RLIMIT_FSIZE` und `RLIMIT_CORE` begrenzen die Ressourcen. Für das Bibliotheksprofil wird `RLIMIT_DATA` oder `RLIMIT_AS` anhand von Messungen festgelegt. Ein externer Wächter überwacht die RSS der Gruppe und bricht bei Überschreitung die ganze Gruppe ab.
- **Voll** ergänzt den Grundschutz um eine delegierte cgroup v2 mit überprüften Speicher-, CPU- und Prozessgrenzen sowie Gruppenabbruch. Fehlt die Delegation, prüft Prisma den Grundschutz.

Beide Stufen nutzen seccomp und Landlock nach [Design §5](../design-prisma-2.0.md#5-nachweis-der-isolation-auf-dem-ha-ziel). Fehlt nur ein Mechanismus, gelten sämtliche Gegenproben unverändert. Fehlen beide oder scheitert eine erforderliche Gegenprobe, zeigt die Diagnose **Python gesperrt**. Solange der Zielnachweis fehlt, bleibt nur Python gesperrt. YAML und unabhängige Verträge laufen weiter. Prisma 2.0 kann mit dieser Sperre freigegeben werden. Eine Ausführung trotz Sperre verletzt die Isolation und verhindert die Freigabe.

## Folgen und Rückweg

Formeln reichen für neue Algorithmen nicht aus. Geladene Module könnten den Hauptprozess beschädigen. Eine zweite App würde die Entscheidung über Antworten aufteilen. Wir tragen dafür Imagegröße, Startzeit, Pflege und zusätzliche Grenztests.

Du kannst jeden Ausführer sperren. Verweise und Diagnose bleiben, betroffene Antworten werden unbekannt. Du wechselst geprüft auf kompatible Fassungen oder geprüfte Bestandsdefinitionen zurück. Vor einem Programmwechsel prüft der Start die Speicherrevision. Altsoftware darf unbekannte Daten weder ausführen noch überschreiben. Nur getestete Rückmigration oder passende Sicherung vor dem Datenbankwechsel erlauben den Rückweg auf alte Software.
