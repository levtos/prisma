# Objektweises Speichern in Wuschel b38

Technischer Entwurf zur Durchsicht für [Wuschel #208](https://github.com/Levtos/wuschel/issues/208)
und die [Ergänzung vom 29.11.2026](https://github.com/Levtos/wuschel/issues/208#issuecomment-7262925188).
Maßgeblich sind [ADR 0035](../adr/0035-objektweises-speichern.md) und der
serielle Wahrheitsschreiber aus [ADR 0034](../adr/0034-wahrheit-hat-vorfahrt.md).
Die PRs bauen aufeinander auf und münden in eine gemeinsame Wuschel-Beta.
Die [Präzisierung zur Skalierung](https://github.com/Levtos/wuschel/issues/208#issuecomment-7262973100)
legt die Lese- und Schreibnachweise für alle Schritte fest.

## 1. Zeilen und Startmigration

In [PostgresStore und MemoryStore](../../src/core_contracts/persistence.py)
bekommt jede Objektart einen stabilen Schlüssel und eine explizite
`row_version`. Das betrifft Verträge, Quellen, Verknüpfungen, Abhängigkeiten,
Katalogdefinitionen samt Klassenzuordnungen, Klassen, Katalogeinträge,
Sensorarten, Aktualitätsvorlagen und eine einzelne Einstellungszeile. Für
Einträge ist der Schlüssel der Katalog zusammen mit der vorhandenen
Eintragsidentität. Die Benutzerfelder kommen aus dem bisherigen Katalogkopf.
Wiedergaben, zuletzt gesehen und Zähler bleiben in ihren systemgepflegten
Sichtungen. Die Sicht für die Anzeige führt die Daten erst beim Lesen zusammen.
Vorlagen erhalten eigene Zeilen je Vorlage und Version sowie vorlagenspezifische
Entwürfe. Vertragsreferenzen behalten ihre explizite Vorlagenversion.

Das additive Schema folgt auf die bestehenden PostgreSQL-Migrationen. Der
Datenumzug läuft vor dem Einlesen des neuen Laufzeitstands unter der vorhandenen
Schreibersperre. In einer Transaktion liest er den aktiven Zeiger, die zugehörige
Revision und die Katalogköpfe, zerlegt sie in Zeilen und vergleicht die
kanonischen Nutzdaten pro Objekt und Katalog. Nach erfolgreichem Vergleich
schreibt er die Migrationsmarke im selben Commit. Ein Fehler hinterlässt
die bisherige Datenbasis und beim nächsten Start kann der Datenumzug erneut
laufen. Eine leere Neuinstallation und Starts nach erfolgreichem Umzug
verwenden dieselbe Zeilenschnittstelle. Den Stand 13 prüfen wir als
Ausgangsstand der Live-Umstellung. Die Migration liest den aktiven Zeiger
auch bei lokalen und synthetischen Beständen.

Die neun offenen Altentwürfe des beschriebenen Bestands bleiben mit Inhalt
und Versionshistorie in der alten Tabelle. Die Migration markiert offene
Altentwürfe zusätzlich als archiviert und belegt die Archivierung anhand
von Kennungen und Basisständen. Die neue Oberfläche und die Entwurfsgrenze
berücksichtigen nur wirkliche Vorlagenentwürfe. Alte Revisions- und
Katalogkopfdokumente werden nach der Umstellung unverändert aufbewahrt.

Der Rückweg braucht einen eigenen Startnachweis. b37 lehnt eine neuere
Migrationsnummer als `newer_database_schema` ab. Die Migration kopiert
deshalb die Wuschel-Tabellen einschließlich der Migrationshistorie in
derselben Datenbank, bevor sie diese verändert. Die Aufteilung und
Archivierung folgen auf diese Sicherung. Der Betreiber verwendet den
[Rückweg-Befehl](objektweises-speichern-rueckweg.md). Der Test führt
denselben Befehl an einem synthetischen Bestand aus und prüft den Start
mit b37 samt Vertragswert. Die Rückkehr setzt den aktiven Datenstand auf
den Sicherungszeitpunkt. Der Befehl bewahrt spätere Eingaben und Zustände
als Datenbankarchiv.

Jede erfolgreiche fachliche Speicherung erhöht den bestehenden globalen
Konfigurationsstand einmal. Die Nummer bleibt in Beobachtungen, Plänen und
HA verfügbar. Zusammen mit den Objektänderungen schreibt der Store je
geänderter Zeile einen unveränderlichen Protokolleintrag mit Objektkennung,
Zeit der Serveruhr, authentifiziertem Akteur sowie Alt- und Neuwert. Eine
Mehrfachänderung ist anhand ihres gemeinsamen Stands nachvollziehbar.
Die Einstellung für die Aufbewahrung startet bei 30 Tagen. Die vorhandene
Aufbewahrungsmechanik entfernt abgelaufene Zeilen. Diagnose und Konfliktantworten
enthalten nur Fundstellen und Versionen.

## 2. Vorschau, Prüfung und atomare Übernahme

1. Die Einzelansicht liest Benutzerfelder und Version per Primärschlüssel.
   Die Oberfläche hält den Eingabestand lokal und sendet den Schlüssel, die
   geöffnete Version und die gewünschte Änderung an die Vorschau.
2. Der Verarbeiter liest eine konsistente Sicht der beteiligten Zeilen. Er
   erstellt einen serverseitigen Plan mit Schreibmenge, erwarteten Versionen
   und fachlichen Befunden. Die Antwort nennt die betroffenen Verträge,
   Kataloge, Quellen und Eintragszahlen. Der Plan bleibt dem aufrufenden
   Akteur zugeordnet. Das bestehende Auftragsjournal und seine vorbereiteten
   Artefakte liefern die Grundlage für lange Vorschauen.
3. Speichern referenziert genau den geprüften Plan. Der serielle Schreiber
   prüft dessen Akteur und Vorbedingungen und wendet den vorbereiteten
   Zeilensatz an. Versionsabgleich und die Eindeutigkeitsprüfung für neue
   Schlüssel finden in derselben Transaktion statt. Der Commit verbindet
   Zeilen, Prüfindex, Konfigurationsstand, Protokoll und Auftragsbeleg.
   Die Wiederholung nach verlorenem ACK liefert denselben Beleg. Eine
   fehlgeschlagene Prüfung speichert nichts und nennt den betroffenen
   Schlüssel und die erwartete sowie aktuelle Version bzw. den fehlenden
   Schlüssel. Es gibt keine Sperre über die Dauer der Bearbeitung.

Die Vorbedingungen enthalten die Ziel- und gelesenen Konfigurationszeilen
einschließlich erwarteter Nichtexistenz und maßgeblicher Vorlagenversionen.
Der Konfigurationsstand gehört zum Beleg der Berechnungsbasis. Bei einer
bestandweiten Auswahl mit möglichen neuen Treffern sichert er zusätzlich
die Vollständigkeit der Treffermenge. Bei Einzeländerungen mit vollständig
erfassten Vorbedingungen führt ein fremder Standwechsel erst bei einer
betroffenen Zeile oder Invariante zum Konflikt. Prüfindizes und
Eindeutigkeitsregeln sichern auch Abfragen, die zuvor keinen Treffer hatten.
Zu keiner Vorbedingung gehören Latches, `node_state`, Sichtungen, Fristen
oder Zähler. Die Übernahme berechnet keine zweite Vorschau.

Der Prüfindex führt Vorwärts- und Rückwärtsabhängigkeiten, Produzenten,
eindeutige Schlüssel, Nutzung der Vorlagen und Kataloge sowie Beiträge zu
`registry_evaluation_limit` und `ha_projection_limit`. Die Vorschau prüft
geänderte Endpunkte, Nachbarn und die erreichbaren Teilgraphen, deren
Zyklizität, Tiefe oder Vertragsauswirkungen sich ändern können. Sie erfasst
Referenz- und Budgetänderungen zusammen mit dem Zeilenplan. Die vorhandene
Vollvalidierung bleibt eine Referenz beim Start und im Vergleichstest.

## 3. Wahrheit, Verwaltung und Oberfläche

Der bestehende Wahrheitsweg übernimmt den vorbereiteten Strukturdelta und
wertet die betroffenen Verträge und ihre abhängigen Verträge mit dem
aktuellen Laufzeitkontext aus. Fristen und Beobachtungen behalten ihre
Reihenfolge. Belege und sichtbare Projektion folgen dem dauerhaften Commit.
Auch im Arbeitsspeicher übernimmt der Schreiber nur die geänderten Objekte
und Indexeinträge. Pro Speicherung messen die Tests neu validierte Objekte,
neu berechnete Fingerabdrücke sowie neue Einträge im Struktur-, Fristen- und
Katalogindex. Bei 300 Verträgen darf eine Einzeländerung diese Arbeit nur
für die bearbeitete Zeile und ihre tatsächlich betroffenen Abhängigkeiten
auslösen. Die vollständige Validierung bleibt beim Start und im Vergleichstest.
Für Traber werden betroffene Ausgabezeilen neu aufgebaut. Ein geänderter
globaler Stand allein löst keinen HA-Neuaufbau aus. Die Menge der referenzierten
HA-Entitäten bestimmt, ob das Abo angepasst wird. Wiederanlauf und
Verbindungsausfall behalten ihre bisherigen Abgleichregeln.

Die Implementierungs-PRs schalten zuerst den Zeilenspeicher mit Migration
und Nachweisen unter synthetischen Beständen frei. Anschließend folgen die
Register-, Vorlagen- und Laufzeitpfade und dann die Katalog-, Transfer- und
Oberflächenpfade. Der Start in Produktion und der Versionswechsel gehören
zum vollständigen b38-Stand. Jeder Bau-PR ergänzt die beiden Changelogs
passend zur Änderung.

| Pfad | Einlesen und Speichern |
| --- | --- |
| Register, Vorlagen | Die Einzelroute nutzt Zeilen und Prüfindex. Die Vorlagen-Aktivierung verwendet denselben Planvertrag und behält eigene Entwürfe sowie die Auswahl einer älteren Vorlagenversion. |
| Eintrag, Katalogpflege und Listen | Pro Seite eine SQL-Abfrage mit Suche, Filtern, stabiler Sortierung und Zählung in SQL oder über Indizes. Die Abfrage gibt nur die Seite und ihre Metadaten zurück. Einzelbearbeitung schreibt die Eintragszeile sowie bei einer Familienänderung ausschließlich tatsächlich betroffene Varianten. |
| Klassen, Zuordnung und Umzug | Klasse oder Wert anlegen und ändern schreibt die Klassenzeile. Die Zuordnung am Eintrag schreibt die Eintragszeile. Beim Umbenennen oder Löschen eines Werts findet der Wertindex die betroffenen Einträge. Ein Umzug wendet alle betroffenen Eintrags- und Zuordnungsänderungen in einer Transaktion an. |
| Aufräumen und Bereichs-Reparatur | Die Auftragsauswahl ermittelt die Treffermenge anhand von Schlüsseln und Indizes. Falls eine Reparatur eine Sichtung umhängen muss, geschieht das für die betroffenen Schlüssel mit den aktuell gespeicherten Systemfeldern. Nachträgliche Sichtungen bleiben erhalten. |
| Titelabgleich | Die übermittelten Titelkennungen bestimmen die gezielten Bestandsabfragen. Der Plan enthält nur fachlich geänderte Einträge. Der Abgleich verwendet das Auftragsjournal für seine Laufzeit und den Abschluss. |
| Import und Export | Der Import führt die geplanten Objektänderungen in einer Transaktion aus. Der Export setzt das vorhandene Austauschformat aus den ausgewählten Zeilen zusammen. |

Für Übersichten und Änderungen bleiben Katalogdatensätze in PostgreSQL.
Die Katalogsuche verwendet normalisierte Suchtexte aus Titel, Anzeigename und
Suchmetadaten. Ein GIN-Index mit Trigrammen grenzt Teilstrings ab drei Zeichen
ein. Ein anschließender exakter Teilstringvergleich prüft die Kandidaten. Bei
kürzeren Suchbegriffen verwendet PostgreSQL den Katalogschlüssel und bestehende
Filter. Der Test mit mindestens 10.000 Einträgen pro Katalog erfasst die
SQL-Abfragezeit, die Anzahl der Abfragen und die tatsächlich gelieferten Zeilen.
Die Ergebniszeilen, konkrete Nachbarschaften und die vorbereitete Schreibmenge
sind die Obergrenze der Übertragung an UI und Verarbeiter. Die Vorschau
verwendet Zeilenversionen und bei Bedarf den Konfigurationsstand. Die
Prüfsummen für die Startmigration werden pro Objekt erzeugt.

Im Backend betrifft das insbesondere die bisherigen Pfade in
[`authoring.py`](../../src/core_contracts/authoring.py),
[`portable.py`](../../src/core_contracts/portable.py),
[`catalog_scope.py`](../../src/core_contracts/extensions/catalog/catalog_scope.py),
[`catalog_cleanup.py`](../../src/core_contracts/extensions/catalog/catalog_cleanup.py)
und die Katalog- und Abgleichoperationen. Alte Gesamtentwurfs- und
Rollback-Aktionen müssen an der API-Grenze überprüft werden, damit neue
Aufrufer die Zeilenprüfung nicht umgehen können.

Die bestehenden Formulare und Dialoge erhalten den Ablauf Bearbeiten,
Vorschau, Speichern. Vorlagen behalten die Entwurfsaktionen. Auftragsstatus
und vergangene Zeit erscheinen in der bestehenden Auftragsansicht und in
der laufenden Aktion. Die Oberfläche hängt sich bei erneuter Navigation
wieder an den Auftrag. Der Lesevorgang der UI und der serverseitige Auftrag
haben voneinander unabhängige Lebensdauern. Der Server bricht einen Abgleich
auf ausdrücklichen Klick im dafür vorgesehenen Auftragszustand ab.

## 4. Nachweise für b38

- **Migration und Rückweg.** PostgreSQL-Tests mit dem b37-Schema und
  synthetischen Datensätzen prüfen alle Objektarten und Katalogeinträge
  anhand von Schlüsseln, Zählungen und Prüfsummen. Sie prüfen auch neun
  archivierte Entwürfe, deren erhaltene Inhalte, eine fehlgeschlagene
  Transaktion, Wiederanlauf, Neuinstallation und den b37-Rückweg.
- **Fachliche Gleichheit.** Den vorhandenen
  [b33-Schattenvergleich](../../tests/test_truth_shadow.py) mit seinen
  27 Prüfpunkten, verlorenem ACK und Neustarts erhalten. Einen b37-Stand
  derselben synthetischen Ereignisfolge vor und nach dem Umzug vergleichen.
  Die Prüfung umfasst Vertragswerte und HA-Projektion entlang des Verlaufs.
- **Nebenläufigkeit.** Für Eintrag, Vertrag, Klassen-Umzug, Bereichs-Reparatur,
  Aufräumen und Import zwischen Vorschau und Speichern Latches,
  `node_state`, Sichtungen und Fristen fortschreiben. Zusätzlich Vorlagen-
  Aktivierung und Abgleich am gleichen Planvertrag prüfen. Echte
  Konkurrenz an derselben Zeile muss einen wertfreien Versionskonflikt
  ergeben. Wiedergabezähler müssen eine gleichzeitige Bearbeitung überleben.
- **Zugriffe als Gate.** Einzelspeicherpfade statisch gegen Ganzstandsabfragen
  und Ganzstandsschreibzugriffe absichern. Tests geben je Aktion gelesene
  und geschriebene Zeilen aus. Für eine Übersicht die Anzahl SQL-Abfragen
  und die Seitengröße prüfen. Bei 10.000 Katalogeinträgen und drei Änderungen
  schreibt der Titelabgleich genau drei Eintragszeilen sowie deren Protokoll.
  Einzeländerungen am Eintrag, Klassenwert und Zuordnungen sowie deren
  Varianten- und Wertkaskaden erhalten eigene Zeilenzähler. Bei 300
  Verträgen schreibt eine Vertragsänderung genau eine Vertragszeile sowie
  ihr Protokoll. Die analogen Tests für Quellen und Verknüpfungen zählen
  deren Objektzeilen und die tatsächlich neu bewerteten Verträge. Metadaten
  und Protokollzeilen werden getrennt von fachlichen Zeilen erfasst.
- **Zeitziele.** Bei 300 Verträgen, 300 Quellen und 10.000 Einträgen je
  Katalog messen. Ziele sind unter 100 ms beim Öffnen, unter 1 s für
  Vorschau plus Einzeländerung sowie unter 5 s für einen Wechsel über
  5.000 Einträge.
  Den Wiederanlauf mit 10.000 oder mehr Einträgen getrennt von der einmaligen
  Migration messen. Referenz für das Startziel ist die b37-Live-Messung
  mit 7,0 s gesamt und 1,6 s Startstall.
- **Veröffentlichung.** Volle CI und Claude-Durchsicht des Endstands vor
  Image-Publikation und Store-Promotion. Der Versions-PR enthält den
  vollständigen b38-Changelog. Nach der veröffentlichten Beta prüft Benni
  die Umstellung und den laufenden Betrieb. [Prisma RC1](https://github.com/Levtos/wuschel/issues/181)
  folgt auf dem live geprüften Wuschel-Stand.
