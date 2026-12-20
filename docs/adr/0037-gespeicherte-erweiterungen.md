# ADR 0037 · Gespeicherte Erweiterungen und getrennte Ausführung

Status **Entwurf**, Prisma #303, nur für 2.0. [Design und Prüfkriterien](../design-prisma-2.0.md).

## Anlass und Reichweite

Neue Berechnungen sollen ohne neuen Kern ausgeliefert werden können. Wir heben in [0003](0003-declarative-platform.md) ausschließlich das Verbot gespeicherten Codes für geprüfte, versionierte Erweiterungstexte in PostgreSQL auf. Die Registry lebt dort. Die bisherige deklarative Sprache bleibt lesbar. Keine ausführbaren Freitexte in Quellen, Feldern, Parametern oder Ansichten. Der Hauptprozess führt keinen fremden Code aus.

## Entscheidung

Der Kern bindet feste Eingaben, Zeit, Budget und Fassung. Python läuft abschaltbar mit festen Bibliotheken in einem getrennten Prozess. Fehlt der Schutz, sperrt Prisma diesen Weg. Der Kern prüft jeden Vorschlag und entscheidet allein über Wahrheit, Reihenfolge und Zustand. [0006](0006-instance-parameters.md) trennt Einstellungen von Beobachtungen. [0030](0030-freshness-templates-evidence.md) und [0034](0034-wahrheit-hat-vorfahrt.md) gelten auch unter Last.

[0026](0026-import-export.md) erhält eine eigene Paketart für zunächst inaktiven Quelltext. Das alte Format bleibt frei von ausführbaren Inhalten. [0036](0036-mcp-lesezugang.md) und die Entwurfsrechte aus #106 erhalten keine zusätzlichen Befugnisse. Für control#83 ergänzen wir getrennte, abschaltbare Schreibschlüssel bis zur Aktivierung mit obligatorischer Probe, Schutzprüfung und Beleg.

## Folgen und Rückweg

Formeln reichen für neue Algorithmen nicht aus. Geladene Module könnten den Hauptprozess beschädigen. Eine zweite App würde die Entscheidung über Antworten aufteilen. Wir tragen dafür Imagegröße, Startzeit, Pflege und zusätzliche Grenztests.

Du kannst jeden Ausführer sperren. Verweise und Diagnose bleiben, betroffene Antworten werden unbekannt. Du wechselst geprüft auf kompatible Fassungen oder geprüfte Bestandsdefinitionen zurück. Vor einem Programmwechsel prüft der Start die Speicherrevision. Altsoftware darf unbekannte Daten weder ausführen noch überschreiben. Nur getestete Rückmigration oder passende Sicherung vor dem Datenbankwechsel erlauben den Rückweg auf alte Software.
