# Prisma 2.0 – der Werkzeugkasten

## Verständnisprotokoll

### Das baust du

Prisma bekommt einen eigenen Werkzeugkasten, in den du eine neue Rechenregel legen kannst, ohne die App zu erneuern.

### So fühlt es sich für Benni im Alltag an

Du wählst zum Beispiel „Ist es hier dunkel?“, probierst zwei Helligkeiten aus und siehst vor dem Einschalten genau, für welche Räume sich die Antwort ändern würde.

### Das passiert im Hintergrund

Prisma prüft die Regel an Beispielen, merkt sich die alte Fassung und zeigt dir später, aus welchen Zahlen die Antwort entstanden ist.

### Was es NICHT ist

- **Keine zweite App.** Sonst gäbe es zwei Orte, die verschiedene Antworten auf dieselbe Frage geben könnten.
- **Keine Fernbedienung.** Prisma kann sagen, dass es dunkel ist. Ob Licht angehen soll und wer es schaltet, entscheiden andere Teile des Hauses.
- **Kein eigener Wetterdienst.** Daten von draußen kommen über Home Assistant. So bleibt eine Probe auch ohne Internet wiederholbar.
- **Kein automatisches Einschalten beim Ablegen einer Datei.** Ein Tippfehler in einer unfertigen Regel darf im Haus nichts verändern.
- **Kein Laden für beliebige Programme.** Die erlaubten Rechenhilfen kommen zusammen mit Prisma. Eine neue Hilfe von außerhalb braucht eine geprüfte App-Version.
- **Keine Firmenverwaltung.** Ein Haushalt genügt. Die Fernzugänge erhalten eigene Schlüssel, damit du einen verlorenen Schlüssel einzeln sperren kannst.

### Annahmen, die von Bennis Bild abweichen könnten

| So ist es hier vorgesehen | Warum das wichtig ist |
|---|---|
| Die Datei ist ein Weg hinein und wieder hinaus. Nach dem Einlesen zählt die in Prisma gespeicherte Fassung. | Eine später gelöschte oder halb geschriebene Datei kann den Betrieb so nicht verändern. |
| Speichern sichert deine Arbeit. Erst „Aktivieren“ ändert die Antworten. | Du kannst morgen weitermachen. Auch ein Befehl muss beide Schritte auseinanderhalten. |
| Eine neue Fassung kann schon bereitstehen, während andere Räume noch die alte benutzen. | Du kannst sie zuerst in einem Raum erproben. Kein Raum wechselt unbemerkt mit. |
| Fünf bis zehn Minuten gelten für eine vorhandene Datei oder eine passende Vorlage bis zur ersten geprüften Nutzung. | Eine ganz neue Idee entwickeln, Messwerte sammeln oder ein Gerät einrichten kann länger dauern. |
| Zum normalen Wechsel bleibt Prisma an. Ein Neustart wäre laut Auftrag zulässig. | Ein Wechsel im Betrieb vermeidet eine Lücke bei Tasten und laufenden Zeiten. |
| Du kannst fertige Rechenwege ohne Programmieren einsetzen und ändern. Für völlig neue Mathematik kann jemand eine Datei für dich schreiben. | Aus einem beliebigen Programm lässt sich keine verständliche Zeichnung seiner inneren Logik versprechen. Alle Wege zum Benutzen und Prüfen bleiben in der App. |
| „Rückgängig“ stellt die Regel und ihre Zuordnung wieder her. Die Zeit läuft weiter. | Ein schon gedrückter Taster wird kein zweites Mal gedrückt. Eine bereits geschaltete Lampe bleibt, wie sie ist. |
| Eine richtige Zahl kann inhaltlich falsch sein. | Prisma erkennt einen Text anstelle einer Zahl sicher. Ob 18 statt 19 richtig wäre, zeigen nur gute Beispiele und Gegenproben. |
| Ein halbes Jahr fehlerfrei ist das Ziel und braucht einen echten Nachweis. | Ein kurzer Test kann viele Tage nachspielen, aber keinen langen Betrieb beweisen. |

### Die Grundeigenschaften auf einen Blick

Alle Zeiten und Größen für 2.0 sind Entwurfsziele. Es gibt dafür noch keine Messung.

| Deine Frage | Kurze Antwort |
|---|---|
| Wie speichert Prisma heute? | Jeder Vertrag und jede Quelle hat eine eigene Zeile in der Datenbank, mehrere Angaben darin bleiben zusammen. |
| Wie wird eine Regel gespeichert? | Jeder Entwurf und jede freigegebene Fassung bekommt eine eigene Zeile, die Auswahl für einen Vertrag steht getrennt davon. |
| Muss Prisma dafür immer alles lesen? | Beim Start lädt Prisma den aktiven Aufbau, bei einer einzelnen Änderung soll es nur die betroffenen Teile neu prüfen. |
| Was passiert bei „Speichern“? | Prisma merkt sich deinen Entwurf und lässt die laufenden Regeln in Ruhe. |
| Was passiert bei „Aktivieren“? | Prisma prüft die Beispiele, zeigt die Folgen und schaltet nach deiner Bestätigung alle ausgewählten Teile zusammen um. |
| Wie lange dauert es? | Für eine kleine Änderung peilen wir unter einer Sekunde zum Speichern, fünf Sekunden für die Vorschau und zwei Sekunden zum Umschalten an. |
| Wie lange dauert das Laden? | Der Werkzeugkasten soll beim Öffnen nach zwei Sekunden benutzbar sein und den App-Start um höchstens fünf Sekunden verlängern. |
| Was passiert bei einem Fehler? | Vor dem Wechsel bleibt die alte Regel an, bei einem späteren Rechenfehler zeigt der betroffene Wert „Nicht verfügbar“. |
| Was passiert beim Neustart? | Die letzte vollständig bestätigte Auswahl kehrt zurück und abgelaufene Zeiten beginnen nicht von vorn. |
| Was belastet Home Assistant? | Rechnen auf demselben Gerät kostet Kraft und viele geänderte Antworten kosten Arbeit, deshalb bremst Prisma zuerst die Proben. |
| Wie groß darf es werden? | Wir prüfen zunächst 1.000 Fassungen und 500 Verträge und zeigen dir vor einer Erweiterung, wenn der Platz oder die Kraft dafür fehlt. |
| Was bleibt ohne Internet möglich? | Du kannst mit vorhandenen Werten rechnen und Beispiele prüfen, fehlende neue Messungen bleiben als Lücke sichtbar. |

### Kleines Wörterbuch

| Wort | Einfach erklärt |
|---|---|
| Home Assistant (HA), App, Kern, Release | HA verbindet das Haus. Prisma ist eine App darin. Ihr festes Grundprogramm heißt Kern, eine neu ausgelieferte Fassung Release. |
| Wahrheit, Vertrag, Vorlage | Eine Wahrheit ist eine begründete Antwort. Der Vertrag legt die Frage und die Art der Antwort fest. Eine Vorlage hilft dir, ähnliche Verträge anzulegen. |
| Quelle, Bindung, Eingang, Parameter | Eine Quelle liefert eine Beobachtung. Die Bindung verbindet sie mit einem Eingang. Einen Parameter wie die gewünschte Grenze stellst du selbst ein. |
| Erweiterung, Werkzeug, Profil | Eine Erweiterung fügt etwas hinzu. Ein Werkzeug rechnet. Ein Profil merkt sich, wie etwas angeschlossen oder angezeigt wird. |
| Schema, Typ, Einheit | Der Bauplan sagt, welche Felder gebraucht werden und ob etwa eine Zahl in Minuten hineinpasst. |
| YAML, Python, WebAssembly | YAML beschreibt Regeln als Text, Python beschreibt Rechenschritte, WebAssembly wäre später eine weitere Art, diese auszuführen. |
| Bibliothek, Paket, Abhängigkeit | Eine fertige Rechenhilfe steckt in einem Paket. Braucht sie eine zweite Hilfe, gehört diese mit dazu. |
| Registry, Objekt, Revision, Version | Die Registry ist das Verzeichnis. Ein Eintrag ist ein Objekt. Die Revision zählt Änderungen am Aufbau, die Version bezeichnet eine bestimmte Fassung eines Eintrags. |
| Entwurf, Vorschau, Migration, Rückgängig | Du bereitest etwas vor, siehst die Folgen, überträgst alte Einstellungen auf die neue Form und kannst die frühere Wahl wiederherstellen. |
| Diagnose, Qualität, Beleg, Frist | Die Diagnose erklärt die Antwort. Ihre Qualität sagt, wie verlässlich sie ist. Der Beleg zeigt, was wann gesehen wurde. Eine Frist sagt, bis wann es zählt. |
| Ereignis, Zustand, Hysterese | Ein Druck passiert einmal. Ein Zustand bleibt eine Weile. Zwei verschiedene Grenzen fürs Ein- und Ausschalten verhindern Hin und Her. |
| Wiederholung, Momentaufnahme, Betriebstag | Eine Probe spielt frühere Schritte nach. Ein einzelnes Bild zeigt nur einen Zeitpunkt. Der Tag im Haus kann zum Beispiel erst am frühen Morgen wechseln. |
| Schnittstelle, CLI, MCP | Eine Schnittstelle legt fest, was zwei Programme austauschen. Die CLI nimmt getippte Befehle an. MCP ist ein Weg für einen KI-Helfer. |
| Prozess, Abschottung, Zeitlimit | Ein Programmteil arbeitet getrennt, darf nur an seine Aufgabe heran und wird bei zu langer Arbeit gestoppt. |
| Prozessor, RAM, Image, amd64, aarch64 | Der Prozessor rechnet, der Arbeitsspeicher hält die laufende Arbeit, das Image enthält die App. Die letzten beiden Namen bezeichnen verschiedene Prozessorfamilien. |
| Testfall, Referenz, ADR | Ein Testfall nennt Beispiel und erwartete Antwort. Eine Referenz dient zum Vergleichen. Ein ADR hält eine wichtige technische Entscheidung und ihren Grund fest. |

## 1. Auftrag und Entscheidungsstand

Stand 20.12.2026 · Lastenheft zur Gegenprüfung · kein Bauauftrag, keine Freigabe. Maßgeblich sind [control #83](https://github.com/Levtos/control/issues/83), [Zielbild](https://github.com/levtos/control/issues/83#issuecomment-7865923690), [Bibliotheksauftrag](https://github.com/levtos/control/issues/83#issuecomment-7865987418), [Vollständigkeit](https://github.com/levtos/control/issues/83#issuecomment-7886418674) und [Grundhaltung](https://github.com/levtos/control/issues/83#issuecomment-7893278370). Spätere Festlegungen gehen den Varianten im ersten Beitrag vor.

**Entschieden.** Prisma selbst trägt die Erweiterungen. YAML und abgeschottetes Python, sprachneutrale Ein- und Ausgabe, App, CLI und schreibender KI-Zugang gehören zusammen. Jede Rechnung bleibt in Prisma erklärbar. Alle Arten erfüllen dieselben sieben Pflichten. HA hat Vorrang. Ein neues Werkzeug mit vorhandenen Fähigkeiten braucht weder App- noch Oberflächen-Release. Der Kern umfasst auch die fest gelieferten Bibliotheken und ihre Sicherheitsupdates. Neue Transporte, neue Ausführer und eine geänderte HA-Schnittstelle bleiben Releasearbeit. Kein Compiler in 2.0.

**Technische Festlegung dieses Entwurfs.** Die folgenden Soll-Regeln, Zahlen, Namen und Pakete konkretisieren den Auftrag für die Gegenprüfung. Sie sind keine weiteren bereits erteilten Freigaben. Kapitel 2 beschreibt den belegten Bestand, Kapitel 10 den Vergleich mit offenen Aufgaben. Offene Alltagsfragen stehen am Ende. Die Einordnung einer Aufgabe als möglich ersetzt keinen Nachweis im Haus.

**Reihenfolge.** Bestehende Arbeit an 1.3.0, Luma L0/L1-Vorbereitung und Kaleido K-E behält Vorrang. Nach diesem Lastenheft folgen Claude-Gegenprüfung, Klärung und eigener Design-PR mit erneutem Verständnisprotokoll. Erst nach Review und Go beginnt der Bau gemäß [Arbeitsregeln](https://github.com/Levtos/control/blob/main/docs/workflow/working-rules.md). Gemeinsame Nutzung durch Plugins ist eine spätere Option. Dieses Dokument erweitert die Anforderungen an die [neue Oberfläche](ux/lastenheft-prisma-ux.md), ohne eine zweite Bedienwelt einzuführen.
| Erzeuger, Verbraucher, Plugin | Ein Teil liefert eine Antwort, ein anderer benutzt sie. Ein Plugin ergänzt seine eigene App um eine Aufgabe, etwa Licht. |
| Datenbank, Zeile, Transaktion | Die Datenbank bewahrt Einträge auf. Eine Zeile gehört zu einem Eintrag. Eine Transaktion übernimmt alle zusammengehörigen Änderungen oder keine. |
| Schreiber, Quittung, Generation | Eine Stelle ordnet die Änderungen. Die Quittung belegt den Abschluss. Eine laufende Nummer hilft, verspätete Antworten zu erkennen. |
| Eingangsfolge, Flanke, Speicherplatz | Prisma merkt sich die Reihenfolge. Eine Flanke ist ein echter Wechsel. Ein Speicherplatz merkt sich etwa, wann eine Wartezeit angefangen hat. |
| Zeitstempel, UTC, Zeitfenster | Eine Zeitangabe hält den genauen Moment fest. UTC ist eine gemeinsame Uhr ohne Sommerzeit. Ein Zeitfenster hat Anfang und Ende. |
| API, JSON, Prüfsumme | Die API nimmt vereinbarte Anfragen entgegen. JSON ordnet Daten als Text. Die Prüfsumme hilft zu erkennen, ob der Inhalt gleich geblieben ist. |
| Lizenz, Import, Versionskonflikt | Die Lizenz sagt, unter welchen Bedingungen eine Hilfe benutzt und weitergegeben werden darf. Beim Import wird etwas eingelesen. Zwei verlangte Fassungen können sich widersprechen. |
| Betriebssystem, Prozessgrenze, Thread | Das Betriebssystem teilt die Arbeit auf und setzt Grenzen. Ein Thread ist ein einzelner Arbeitsablauf in einem Programm. |
| Testumgebung, Dauerlast, Perzentil | Das ist ein getrennter Ort zum Ausprobieren. Bei Dauerlast gibt es länger viel zu tun. Das 95. Perzentil zeigt, wie lange 95 von 100 Versuchen höchstens brauchen. |

**Direkt zu den Fragen**

[Was gibt es schon?](#2-belegter-bestand-und-nötige-änderungen) · [Welche Werkzeuge gibt es?](#3-was-in-den-kasten-gehört) · [Wie wechsle ich eine Regel?](#4-eine-datei-dieselbe-aufgabe-in-der-app) · [Wie sieht die Bedienung aus?](#5-so-bedienst-du-die-werkzeuge) · [Was gilt bei Lücken?](#6-was-als-wahrheit-zählt) · [Wie bleibt das Haus geschützt?](#7-schutz-des-hauses-und-befehlszugang)

[Wie ziehen die bisherigen Regeln um?](#8-bestehende-sonderfälle-herauslösen) · [Welche Rechenhilfen kommen mit?](#9-python-bibliotheken-für-den-haushalt) · [Welche Aufgaben lösen wir damit?](#10-abgleich-mit-den-offenen-aufgaben) · [Wie prüfen wir das?](#11-kernarbeit-reihenfolge-und-abnahme) · [Was ist noch offen?](#12-offene-alltagsfragen-an-benni)

## 2. Belegter Bestand und nötige Änderungen

Basis [Prisma 1.3.0, 670ace5](https://github.com/Levtos/prisma/tree/670ace5961609bf601b22c100703559e3144123e) mit [Überblick](../README.md), [API](api.md), [Verlauf](../CHANGELOG.md), [1.3.0](prisma-1.3.0.md) und [ADR 0001 bis 0036](adr/).

| Heute | Folgerung für 2.0 |
|---|---|
| Vor der objektweisen Speicherung enthielt eine Revision den gesamten Aufbau. Seit [ADR 0035](adr/0035-objektweises-speichern.md) stehen in PostgreSQL einzelne Objekte in `cc_object_*`. Eine Zeile enthält einen Schlüssel und zusammengehörige Daten, etwa eine ganze Feldliste. Vertragswerte, Beobachtungen und Zustände haben ihren eigenen Speicher. | Die Regeldatei wird ein versioniertes Objekt. Kein Gesamtarchiv pro Klick, keine Zeile pro Buchstabe, Feld oder Rechenschritt. |
| [Laden und Abschluss](../src/core_contracts/persistence.py), [Änderungsauswahl](../src/core_contracts/object_activation.py) und [Zeilenschreiben](../src/core_contracts/object_storage.py) sind verschiedene Arbeiten. Beim Start entsteht der aktuelle Aufbau im Speicher. Ein Vergleich kann trotzdem beide Gesamtstände durchlaufen. | „Eine Zeile geschrieben“ beweist keine schnelle Vorschau. Gelesene, kopierte, geprüfte und geschriebene Objekte sowie Wartezeit des Schreibers getrennt messen. |
| Einfache Objekte haben Vorschau und direktes Speichern mit Versionsschutz. Vorlagen haben Entwürfe mit eigener `draft_version` und Fortsetzung nach [ADR 0029](adr/0029-draft-lifecycle-continuation.md). Bei [Mehrfachänderungen](../src/core_contracts/registry_batch.py) arbeitet die Vorschau heute mit `full`, bindet Akteur und Stand und gilt 15 Minuten. `registry/batch/save` braucht Vorschau und eindeutige Anfrage. | Entwürfe für neue Fassungen folgen dem Vorlagenweg. Bei normalen Quellen bleibt direktes Speichern erhalten. Die gebündelte Aktivierung braucht einen vorbereiteten, begrenzten Änderungsplan. |
| `cc_object_state` zählt den gemeinsamen Stand, `cc_object_change` protokolliert Änderungen mit eigener Aufbewahrung, regulär 30 Tage. Der in API und #83 erwähnte globale Rückweg `registry/rollback` scheitert im Zeilenbetrieb in [authoring](../src/core_contracts/authoring.py) mit `registry_rollback_unavailable`. | **Widerspruch zum alten Bild.** Ein Zähler ist kein gespeichertes Gesamtbild. Rückgängig in 2.0 ist ein neuer, geprüfter Wechsel bestimmter Verweise und Einstellungen. |
| [wiring](../src/core_contracts/wiring.py) verbindet feste Fähigkeiten im Programm. [declarative](../src/core_contracts/declarative.py) wertet bekannte Arten mit Kostenkontrolle und wiederverwendeten Zwischenergebnissen synchron aus. [runtime](../src/core_contracts/runtime.py) verarbeitet betroffene Eingänge, fällige Zeiten und Folgewerte in Reihenfolge, kennt auch Gesamtberechnung und besondere Projektionen. Dauerhaft speichern geht dem Bekanntgeben voraus. | Ein weiterer Dateiname erzeugt heute keine neue Rechenart. Es fehlen eine geladene, geprüfte Beschreibung und ein sicherer Übergang vom geordneten Rechnen zur getrennten Python-Arbeit. |
| [Heutige Modellgrenzen](../src/core_contracts/declarative_models.py) umfassen u. a. 128 Definitionen, 256 Knoten, Tiefe 16, 64 Eingänge und 32 Felder in ihrem jeweiligen Geltungsbereich. | Diese Grenzen schützen heutige Formate. 1.000 gespeicherte Fassungen sind keine 1.000 zugleich geladenen Definitionen. Bestehende Grenzen nie still anheben oder auf alle neuen Objekte übertragen. |

### Neues ADR im Design-PR

**Titelvorschlag „Gespeicherte Erweiterungen und getrennte Ausführung“**. Nächste freie Nummer bei Anlage verwenden. Hier wird kein ADR beschlossen.

- **Anlass und Geltung.** [0003](adr/0003-declarative-platform.md) verbietet gespeicherten Code. Diesen Teil gezielt aufheben. Zulässig sind versionierte, prüfbare Texte im Erweiterungsverzeichnis. Frei ausführbarer Text in Quellen, Feldern, Parametern, Ansichten und im Hauptprozess bleibt verboten. Die bisherige deklarative Sprache bleibt lesbar.
- **Entscheidung und Folgen.** Getrennte, abschaltbare Ausführung mit festen Bibliotheken, fester Eingabe, Kostenrahmen und Sperre bei fehlendem Schutz. Im Vergleich scheiden beliebige Module im Hauptprozess wegen gemeinsamer Fehlerwirkung und eine zweite App wegen geteilter Wahrheit aus. Formeln allein decken neue Algorithmen nicht ab. Mehrkosten sind Image, Prozessstart, Pflege und neue Prüfpflichten.
- **Benachbarte Entscheidungen.** [0006](adr/0006-instance-parameters.md) trennt Parameter von Beobachtungen. [0030](adr/0030-freshness-templates-evidence.md) regelt den Beleg, [0034](adr/0034-wahrheit-hat-vorfahrt.md) den Vorrang der Wahrheit. Beide gelten auch bei Zeitdruck. Die neue Paketart ergänzt [0026](adr/0026-import-export.md) ausdrücklich um zunächst inaktiven Quelltext. Kein ausführbarer Inhalt im alten Austauschformat.
- **Zugriff.** [0036](adr/0036-mcp-lesezugang.md) und ältere Entwurfsgrenzen aus #106 erlauben keine Aktivierung mit dem Leseschlüssel. #83 verlangt jetzt schreibende KI-Werkzeuge bis zur Aktivierung. Eigene abschaltbare Schreibrolle, getrennte Schlüssel und gebundene Freigabe ergänzen den Leseweg. Kein stilles Aufwerten bestehender Zugänge.
- **Rückweg.** Ausführer einzeln sperrbar, aktive Verweise und Diagnose bleiben erhalten. Betroffene Ausgaben werden unbekannt. Rückwechsel auf kompatible Fassungen oder vorher geprüfte Bestandsdefinitionen. Ein altes Programm darf unbekannte Daten weder ausführen noch beim Speichern entfernen. Rückkehr über getestete Rückmigration oder passenden Sicherungsstand vor einem Datenbankwechsel.

### Was aus anderen Systemen übernommen wird

| Vorbild und Beleg | Konkrete Übernahme | Bewusste Grenze |
|---|---|---|
| [Open Policy Agent, Bundles](https://www.openpolicyagent.org/docs/management-bundles) | Inhalt, Version und zusammengehörige Regeln als prüfbare Einheit aktivieren. | Kein entferntes Nachladen. |
| [Camunda, Entscheidungstabellen](https://docs.camunda.io/docs/components/modeler/dmn/decision-table-hit-policy/) | Jede Tabelle benennt vorab, ob genau ein, der erste oder mehrere Treffer gelten. | Mehrdeutigkeit ohne Auswahlregel ist ein Fehler. |
| [Node-RED, Subflows](https://nodered.org/docs/user-guide/editor/workspace/subflows) | Wiederverwendbare Abläufe mit Anschlüssen und eigenen Einstellungen je Einsatz. | Keine freien Nachrichtenschleifen. |
| [Home Assistant, Blueprints](https://www.home-assistant.io/docs/blueprint/schema/) | Eingaben, Auswahlhilfen, Namen und Beschreibungen reisen mit der Vorlage. | Der Nutzer sieht Aufgaben und passende Quellen. |
| [Confluent, Schemaentwicklung](https://docs.confluent.io/platform/current/schema-registry/fundamentals/schema-evolution.html) | Gegen alle noch benutzten Fassungen prüfen, auch bei übersprungenen Versionen. | Die nächstältere Fassung allein genügt nicht. |
| [OPC UA, DataValue](https://reference.opcfoundation.org/Core/Part4/v105/docs/7.11) und [Quellzeit](https://reference.opcfoundation.org/Core/Part4/v105/docs/7.11.3) | Wert, Güte und Zeitpunkt der Beobachtung getrennt führen. | Neu rechnen verjüngt keine Messung. |
| [pluggy, Hook-Spezifikationen](https://pluggy.readthedocs.io/en/stable/) | Einen Anschluss beschreiben und jede Umsetzung vor Benutzung dagegen prüfen. | Kein fremder Import in Prisma selbst. |
| [Temporal, Wiederholung](https://docs.temporal.io/workflow-definition) | Reihenfolge, Uhr und verwendete Fassung für dieselbe Folge von Entscheidungen festhalten. | Proben können keine echten Befehle senden. |

## 3. Was in den Kasten gehört

Die App nennt den Bereich **Einstellungen › Werkzeuge**. „Erweiterung“ umfasst alle folgenden Arten. Jede kann als YAML beschrieben werden. Für eigene Berechnungen steht zusätzlich Python bereit. Ein Paket bündelt mehrere Arten, ist selbst keine weitere Art.

| Art und Kennung | Zweck und Alltagsbeispiel | Anschluss am Vertrag und Grenze | Pflichtprobe neben dem Normalfall |
|---|---|---|---|
| Rechenwerkzeug `calculation` | Aus Wärme und Feuchte den Taupunkt berechnen. | Liefert einen geprüften Wert an ein Feld. Python oder fertige Rechenschritte, keine Beschaffung von Daten. | Feuchte außerhalb des erlaubten Bereichs. |
| Formel `formula` | Zwei Messungen vergleichen oder Kosten addieren. | Getypter Ausdruck im Feld. Nur benannte Operationen, keine Programmauswertung aus Text. | Teilen durch null ergibt keine Zahl. |
| Prüfer `plausibility` | Einen plötzlichen Sprung markieren. | Nach dem Lesen Qualität höchstens senken. Ein fehlender Beleg lässt sich nicht gutrechnen. | Verdächtig, aber noch verwendbar, getrennt von unbrauchbar. |
| Umwandler `transform` | Minuten in Sekunden oder ein Merkmal in einen Zustand übersetzen. | Vor der Berechnung, mit Einheit, Rundung und Regel für unbekannte Wörter. | Falsche Einheit und neues Wort. |
| Ereignismuster `pattern` | Zwei Tastendrücke als Doppeldruck erkennen. | Geordnete Ereignisse am Eingang, begrenzte Wartezeit. | Ein doppelt geliefertes Ereignis zählt einmal. |
| Zeitregel `timer` | Seit wann, Mindestdauer, Entprellen, Nachhalten und zwei Schaltgrenzen. | Eigener Speicherplatz je Verwendung, Weckzeit im Kern. | Neustart kurz vor Ablauf. |
| Quellenwahl `selection` | Erster brauchbarer Wert, Mehrheit, Gewicht oder jüngste Messung. | Benannte Reihenfolge, Mindestzahl, Gleichstand und erlaubtes Alter je Feld. | Gleichstand ohne Vorrang bleibt offen. |
| Datumsregel `calendar` | Feiertage, feste Tage und mehrere gleichzeitige Anlässe. | Lokales Datum, Betriebstag und geprüfte Kalender als Eingänge. | Fehlender Kalender ist kein leerer Tag. |
| Problemregel `problem` | Auf eine seit gestern fehlende Messung hinweisen. | An Vertrag oder Vorlage gebunden, eröffnet und beendet einen Befund im Kern. | Neustart meldet denselben Grund nicht doppelt. |
| Vertragsvorlage `template` | Dieselbe Frage für weitere Räume anlegen. | Verbindet konkrete Versionen, Parameter, Ausgaben und Quellenrollen. | Fehlende Pflichtrolle verhindert den Wechsel. |
| Geräteprofil `device_profile` | Für eine Steckdose Schalter und Leistung wiederfinden. | Liefert passende Quellrollen und Fähigkeiten für den Tausch. Keine Treiber. | Zwei passende Quellen erfordern eine Wahl. |
| Ausgabeprofil `output_profile` | Einen Wert mit Name, Einheit und Zusatzangaben in HA zeigen. | Am Ausgang, nur unterstützte Sensorarten und stabile Identität. | Unpassende Einheit oder Doppelbelegung abweisen. |
| Abfrage und Ansicht `view` | „Wo fehlen seit gestern Werte?“ speichern. | An Vertrag oder Vorlagenmenge gehefteter Lesefilter mit Spalten. Kein Rückfluss in die Wahrheit. | Treffergrenze anzeigen und fehlende Rechte beachten. |
| Umzugsregel `migration` | Beim Wechsel Stunden in Minuten überführen. | Am Versionswechsel der Vorlage und ihrer Verträge. Nur ausdrücklich genannte Felder. | Zweite Ausführung verändert nichts, Rückweg erhält den alten Wert. |
| Ablauf `state_machine` | Wach, im Übergang oder schlafend unterscheiden. | Endliche Zustände, geordnete Übergänge, definierter Anfang und Rücksetzgrund. | Zwei gleichzeitige Gründe haben klare Reihenfolge. |
| Messreihe `window` | Mittelwert oder Trend der letzten zehn Minuten berechnen. | Begrenzter Zeit- und Stichprobenausschnitt an einem Feld. | Große Lücke verhindert scheinbar volle Abdeckung. |
| Tabelle und Kennlinie `lookup` | Den Anteil einer Leuchte am Messwert abziehen. | Lokale geprüfte Stützpunkte, Trefferart und Zwischenwerte. | Jenseits des Messbereichs keine heimliche Fortsetzung. |

**Startinhalt.** Für jede Zeile mindestens eine gebrauchsfertige, kopierbare Vorlage mit erfundenen Daten, gutem und schlechtem Fall sowie einer verständlichen Erklärung. Dazu kombinierte Rezepte für Dunkelheit, Kalender, Mehrheitsentscheid, Verbrauch, Taste, Schlaf, Gerätewechsel und Ausfall. Suche auch über Tätigkeiten wie „warten“, „umrechnen“ und „ersetzen“. Varianten teilen denselben Anschluss. Eine andere Formel, Geste, Kennlinie oder Feldgruppe darf kein neuer fest programmierter Menüpunkt sein.

**Vollständigkeitsprüfung für jede der 17 Zeilen.** Je Zeile dieselben sieben Nachweise, also mindestens 119 belegte Kombinationen. Ein grüner Nachweis für eine Formel ersetzt keinen für den Umzug.

1. In einer Vorlage einbinden und an einem realen Vertragstyp mit Testdaten benutzen. Eine Ansicht gehört zur Diagnose des Vertrags, eine Migration zu dessen Wechselplan.
2. Version, aufgelöste Eingänge, gewählten Weg, Ergebnis und Ablehnungsgrund nachvollziehen. Bei einer Vorlage ist das Ergebnis der erzeugte Aufbau, bei einer Abfrage die Trefferliste, beim Umzug die Änderungsliste.
3. In der App aus dem Schema anlegen, bearbeiten, probieren und wechseln. Ohne Hilfetexte und passende Maske keine Freigabe.
4. Über CLI **und** MCP finden, lesen, anlegen, ändern, prüfen, aktivieren und zurücknehmen. Gleiche Prüfungen und gleiche Wirkung.
5. Mitgelieferte Beispiele vor dem Wechsel automatisch ausführen. Einen absichtlich falschen Fall sicher abweisen.
6. Zwei Fassungen parallel nutzen, gezielt wechseln und auf die vorige Fassung zurückgehen.
7. Eine Erweiterung exportieren und in einen leeren Testbestand sowie einen mit Namenskonflikt einlesen. Ergebnis und Bedeutung müssen erhalten bleiben.

## 4. Eine Datei, dieselbe Aufgabe in der App

### Der gemeinsame Bauplan

Jede Fassung nennt eine dauerhafte englische Kennung, Art, Version, unterstützte Schnittstellenfassung, Herkunft, deutsche Kurzbezeichnung, Erklärung, Hilfe in Du-Form und Beispiel. Dazu kommen beschriebene Ein- und Ausgänge, Parameter mit Einheit und Grenzen, Abhängigkeiten, erlaubte Bibliotheken, Zustandsbedarf, Zeitverhalten, Kostenklasse, Testfälle und gegebenenfalls Umzugsregel. Fehlende Pflichttexte, unbeschriftete Auswahlwerte und unbekannte Bedienfelder stoppen die Freigabe. Hilfetexte sind reiner Text ohne ausführbaren Inhalt.

**Dateibeispiel als Anforderung an das Format.** Diese ausgedachte Karte fragt, ob ein Messwert unter einer Grenze liegt. Die Texte sind die in der App sichtbaren Ausnahmen von den englischen Bezeichnern. Die endgültige Schreibweise gehört ins Design.

```yaml
id: below_limit
kind: formula
version: "1.0.0"
interface: "1"
origin: local
text:
  name: "Ist es dunkel?"
  description: "Du siehst, ob das Licht unter deiner Grenze liegt."
  help: "Wähle die Helligkeit und deine Grenze."
inputs:
  light: {type: number, unit: lx, minimum: 0, required: true, label: "Helligkeit", help: "Wähle eine Messung."}
parameters:
  limit: {type: number, unit: lx, minimum: 0, default: 40, label: "Grenze", help: "Stelle deine Grenze ein."}
output: {type: boolean, label: "Dunkel", help: "Bei genau deiner Grenze gilt noch Nein."}
operation: {op: less_than, left: light, right: limit}
requires: []
state: none
clock: none
cost: small
tests:
  - {case: below, input: {light: 39}, expect: {status: valid, value: true}}
  - {case: equal, input: {light: 40}, expect: {status: valid, value: false}}
  - {case: missing, input: {light: null}, expect: {status: unknown, reason: input_unavailable}}
```

Die Probe `missing` bildet eine ausgefallene gebundene Quelle ab. Eine gar nicht zugeordnete Pflichtquelle verhindert schon das Einrichten. Die Karte ist eine einzelne Formel. Die vollständige Raumregel mit zwei Grenzen und Wartezeit steht in Kapitel 8.

- **YAML.** Genau ein Dokument mit sicheren Grundtypen. Doppelte Schlüssel, fremde Objekttypen, ausführbare Ausdrücke, Ankerketten, entfernte Verweise und Mehrdeutigkeiten ablehnen. Rechnen, Vergleiche, Mengen, Text, Zeit, Auswahltabellen und Zusammensetzung sind feste Operationen. Größe, Tiefe, Wiederholungen und Gesamtkosten schon vor dem Rechnen begrenzen.
- **Python.** Eine einzelne `.py`-Datei darf den gleichen Bauplan samt Tests als abgegrenzten YAML-Kommentar am Anfang enthalten. Der Kern liest nur diesen Kopf als Daten. Quelltext wird weder zur Erkennung noch zur Erstellung der Maske importiert. Nur der getrennte Ausführer prüft und rechnet. Alternativ bündelt ein Paket Karte und zugehörigen Text mit Prüfsumme. Kein Installationsskript.
- **Sprachneutral.** [JSON Schema 2020-12](https://json-schema.org/draft/2020-12) in einem veröffentlichten, lokal auflösbaren Teilumfang. Datentypen sind Wahrheitswert, begrenzte ganze Zahl, endliche Zahl, genaue Dezimalzahl als normierter Text, Text, Auswahl, Zeitpunkt mit Bezug, Dauer, Datum, begrenzte Liste und benanntes Objekt. Präzision, Einheit, Rundung, fehlend gegenüber leer und erlaubte Felder eindeutig beschreiben. Gleiche Beispiele müssen in allen Ausführern dasselbe Ergebnis innerhalb erklärter Toleranz liefern.
- **Aufruf.** Der Kern gibt nur erlaubte Werte, Status, Belegzeiten, eindeutige Eingangsfolge, Parameter, Auswertungszeit, Zeitzone, vereinbarte Zustandskopie und exakte Versionsliste weiter. Rückgabe ist ein Ergebniskandidat oder begrenzter Fehlergrund mit verwendeten Eingängen. Der Kern prüft Typ, Größe, Herkunft und Güte selbst. Bei undurchsichtiger Rechnung gelten alle übergebenen Werte als mögliche Beiträge. Keine vom Werkzeug erfundene Frische, Zustandsänderung oder Berechtigung.
- **Erweiterbarkeit.** Derselbe Vertrag verweist auf die fachliche Kennung und Fassung. Ein künftiger WebAssembly-Ausführer muss dieselben Ein- und Ausgaben sowie Prüfbeispiele beherrschen. Bestehende Python-Werkzeuge laufen weiter. Das Ausführen eines Python-Algorithmus in einer anderen Sprache erfordert eine passende Umsetzung, keine automatische Übersetzung. Keine Anpassung bestehender Verträge oder Werkzeugdateien für das Hinzufügen des Ausführers.
- **Zusammenbau.** Abhängigkeiten vor dem Aktivieren auf feste Fassungen und Inhaltsprüfsummen auflösen. Unbekannte Pflichtmerkmale, Schleifen, doppelte Ziele und widersprüchliche Einheiten sperren. Rückbezüge sind nur über einen erklärten vorherigen Zustand möglich. Ein Werkzeug darf keine beliebigen anderen Werkzeuge nachladen.

### Bearbeiten, prüfen und freigeben

| Schritt | Benni sieht | Verbindliches Verhalten |
|---|---|---|
| 1. Anlegen | „Vorlage verwenden“, „Selbst zusammenstellen“ oder „Datei auswählen“. | Auch CLI und MCP erzeugen einen ruhenden Entwurf. Keine Ausführung beim Hochladen. Mitgeliefertes für eigene Änderungen kopieren. |
| 2. Speichern | „Entwurf gespeichert. Deine Räume bleiben wie bisher.“ | Eigene Zeile mit Ausgangsversion und Bearbeitungszähler. Gleichzeitige Bearbeitung nie überschreiben. Unvollständige Entwürfe dürfen bleiben. |
| 3. Prüfen | „Drei Beispiele passen“ oder Unterschiede zwischen erwartet und erhalten. | Erst Form, Rechte, Abhängigkeiten und Grenzen prüfen, dann alle eingebetteten Fälle isoliert laufen lassen. Mindestens Normalfall, Grenze und Fehler. Bei Zustand zusätzlich Reihenfolge, Zeitablauf, Neustart und Lücke. Kein Überspringen. |
| 4. Ausprobieren | „Was wäre, wenn …?“ mit frei einstellbaren Werten und Uhr. | Getrennter Zustand und künstliche Zeit. Auch kaputte Eingänge, schnelle Folgen und Zeitwechsel testen. Kein Schreiben in laufende Werte, Katalog, Meldungen, Zeitplan, HA oder Geräte. |
| 5. Vergleichen | „So war es gestern mit beiden Regeln.“ | Echte aufgezeichnete Fälle in einer Kopie abspielen. Beide Fassungen zeigen Ergebnis, Güte, Grund, Frist und Zustandsfolge. Keine Aufzeichnung heißt „Kein Vergleich möglich“. |
| 6. Folgen ansehen | „8 Verträge verwenden das Werkzeug. Du änderst 2 direkt und 1 weiteren über eine Verbindung.“ | Alle direkten und indirekten Nutzer getrennt zählen, Überschneidungen einmal. Alte und neue Werte, verlorene Felder, Ausgabeänderungen, Kosten, weiterlaufende, neu bewertete und gelöschte Zustände zeigen. Ungeklärte Folgen sperren. |
| 7. Aktivieren | „Für diese zwei übernehmen“ nach bewusster Auswahl oder „Nur bereitstellen“. | Prüfung und Freigabe an genau diesen Inhalt binden. Die reine Bereitstellung ändert keinen Verbraucher. Für die erste Nutzung kann die Vorlage samt erstem Vertrag gemeinsam wechseln. |
| 8. Nachsehen | „Seit wann gilt das?“ und „Warum?“ | Gespeicherte Änderung mit Auslöser, Stand, betroffenen Objekten und erster gültiger oder begründet fehlender Antwort. Fehler nach Aktivierung lösen keinen heimlichen Regelwechsel aus. |
| 9. Rückgängig | „Diesen Wechsel zurücknehmen“ mit neuer Vorschau. | Eigener geprüfter Wechsel. Spätere Änderungen anderer Räume bleiben erhalten. Konflikte der betroffenen Objekte einzeln lösen. |
| 10. Mitnehmen | „Als Datei sichern“ und „Datei einlesen“. | Abhängigkeiten, Texte, Tests, Fassungen, benötigte Bibliotheken und Umzugsregeln mitnehmen. Neu zuordnen und erneut prüfen. Kein automatischer Start. |

**Wiederholbarkeit.** Aufzeichnung umfasst nur freigegebene Eingänge der gewählten Verträge, Anfangszustand mit Belegen, Zeitverlauf, Ereignisnummern, Lücken, Parameter, Zeitzonen- und Bibliotheksstand. Werte einmal geschützt ablegen und per Verweis verwenden. Aufbewahrung und Platz vorher zeigen. Einzelne Fälle löschbar, keine Bilder, Schlüssel oder Rohprotokolle. Fehlende Historie, anderer Bibliotheksstand oder fehlender Anfang werden markiert. Keinen identischen Vergleich behaupten. Wiederholungen sind bei vorhandenen passenden Fällen Teil der Prüfung. Beabsichtigte Abweichungen einzeln begründen, unerklärte sperren. Ohne echte Fälle bleiben die Pflichtbeispiele verbindlich. Für das Ablösen eingebauter Regeln gilt zusätzlich Kapitel 8.

**Wechsel und Rückweg.** Eine veröffentlichte Fassung bleibt unverändert. Gleiche Kennung und Version mit anderem Inhalt sind ein Konflikt. Dieselbe Datei erneut einzulesen ist folgenlos. Nur Hilfe geändert, kompatible Ergänzung und Bruch der Bedeutung bekommen unterscheidbare Versionsschritte. Auch eine kleinere Versionsänderung löst keinen stillen Wechsel aus. Einheiten, Wertebereiche, Pflichtfelder, Zustand und Bedeutungen gegen alle benutzten Vorgänger testen. Bei Bruch vollständiger Umzugspfad oder bewusst neue Einrichtung. Vorherige betroffene Einstellungen und Verweise als Rückweg festhalten. Kein Rückrechnen aus gerundeten Ergebnissen. Bei fehlender sicherer Umkehr die genaue Lücke vor dem Wechsel benennen und den normalen Wechsel sperren. Erstanlage rückgängig macht nur die neue Bindung nach Prüfung der Folgen.

**Aufbewahren.** Aktive, entworfene, für offene Vergleiche und für den letzten Rückweg benötigte Fassungen sind geschützt. Weitere Rückwege zunächst 30 Tage mit sichtbarem Ablauf. Löschen nur nach Prüfung aller Verweise. Bei Platzmangel zuerst entbehrliche Probeaufzeichnungen nach deren Frist entfernen, dann neue Aufzeichnungen stoppen und warnen. Keine stillen Löschungen geschützter Fassungen. Im Export fehlen echte Zuordnungen, Beobachtungen, Protokolle, Geheimnisse, Zustände und ausführbare Binärdateien. Auch Quelltext und Beispiele vor Weitergabe auf private Inhalte prüfen. Unbekannte Absender zeigen, Pakete mit widersprüchlichem Inhalt oder ungültigem Herkunftsnachweis ablehnen. Eine Prüfsumme allein belegt keinen vertrauenswürdigen Autor.

### Was beim Umschalten wirklich passiert

1. Der Kern verwaltet pro Entwurf, unveränderlicher Fassung, konkretem Einsatz, gespeicherter Probe und Wechselbeleg eigene Datensätze. Der Einsatz bindet Vertrag, Anschluss, Fassung und Parameter. Rückverweise finden alle Nutzer. Programmtext und unbenutzte Bibliotheken werden beim Öffnen einer Liste nicht geladen.
2. Die Vorbereitung läuft außerhalb des einzigen geordneten Schreibers. Sie nimmt einen konsistenten Ausschnitt, bildet die abhängigen Verträge, prüft die Beispiele und baut einen begrenzten Plan. In der Vorschau stehen Inhalt, Ausgangsrevision, Objektversionen, aufgelöste Abhängigkeiten, Auswahl und Auswirkungen auf konkrete Speicherplätze. Auch „keine“ ist eine bestätigte Menge.
3. Der Plan gehört 15 Minuten lang zum selben Zugang. Beim Abschluss prüft der Schreiber Berechtigung, Plan, erwarteten Stand und alle tatsächlichen Folgen nochmals. Schon ein anderer betroffener Speicherplatz bei gleicher Anzahl führt zu `activation_effects_conflict` und neuer Vorschau. Bewegliche Zähler und laufende Messwerte allein sind keine Änderung der Struktur. Neueste Messung für die erste Auswertung verwenden. Bei geänderter Basis erneut prüfen, nie still neu bestätigen.
4. Eine Datenbanktransaktion schreibt die betroffenen Zeilen, Zeit- und Zustandsfolgen, Rückweg, neue gemeinsame Revision, Änderungsprotokoll und Quittung. Erst danach wird der neue Aufbau als Einheit sichtbar. Keine Mischung zweier Fassungen in einem Durchlauf. Alte Antworten zur alten Generation verwerfen. Ein ausstehendes neues Ergebnis bleibt erkennbar ausstehend.
5. Abbruch vor dem Abschluss lässt die alte Auswahl stehen. Bei verlorenem Antwortpaket die Quittung über `request_id` nachsehen. Dieselbe Anfrage mit gleichem Inhalt liefert denselben Beleg, anderer Inhalt unter derselben Nummer wird abgewiesen. Nach Absturz zwischen Abschluss und Anzeige aus dem dauerhaften Stand aufbauen. Keine doppelte Taste oder Emission. Der gemeinsame Stand wird pro erfolgreichem Wechsel genau einmal erhöht.

## 5. So bedienst du die Werkzeuge

Die Startseite fragt „Was möchtest du herausfinden?“. Sie zeigt eigene und mitgelieferte Beispiele mit einem Satz, einer Beispielantwort und „Wird in … verwendet“. Filter nach Aufgabe, Quelle, Raum und Verwendung. Vom Vertrag führt „Wie entsteht das?“ zum selben Werkzeug und wieder an dieselbe Stelle. Bestehende Vorlagen, Dateien, Verlauf und Zugänge bleiben an ihren bekannten Orten erreichbar und verwenden denselben Bestand.

- **Das erste Mal.** Du suchst „dunkel“, tippst auf „Ist es dunkel?“ und siehst „Bei 39 ist es dunkel. Bei 40 ist es hell.“ Mit „Ausprobieren“ verschiebst du die Grenze. Erst „Für einen Raum verwenden“ fragt nach einer passenden Messung. Vor dem Wechsel steht dort „Hier ändert sich nur die Antwort. Eine Lichtregel kann darauf reagieren.“
- **Etwas Eigenes.** Du wählst „Vergleichen“, ziehst oder wählst zwei Werte und setzt „kleiner als“. „Beispiel hinzufügen“ lässt dich die erwartete Antwort wählen. Aus der Maske entsteht genau dieselbe Karte wie bei der Datei. Alternativ mit Tastatur und ohne Ziehen. Tabellen, Reihenfolgen, Wartezeiten, Zustandswechsel und Umzüge haben beschriftete Zeilen und eine Vorschau in Worten.
- **Rechenwerkzeug ändern.** Du kannst die Vorlage kopieren, Anschlüsse, Grenzwerte, Texte und Fälle bearbeiten, fertige Rechenschritte kombinieren oder das Rechenverfahren durch eine andere angebotene Fassung ersetzen. Bei einer eigenen Python-Datei bleibt der innere Algorithmus ein benannter Schritt. Austausch per Dateiauswahl in der App. Kein Verlust des alten Textes beim Speichern anderer Teile. Kein Zwang zu Terminal oder Quelltext für Einrichtung, Test, Benutzung und Rückweg.
- **Fehler beheben.** „Die Helligkeit fehlt, wähle eine Messung aus.“ Der Hinweis bleibt direkt am Feld. „Du hast Minuten gewählt, hier brauchst du Sekunden.“ Dazu „Umrechnen“. „Die Rechnung dauert zu lange, probiere weniger Messwerte.“ Die Arbeit bleibt erhalten. Bei einem Konflikt beide Entscheidungen nebeneinander und nur echte Unterschiede zeigen.
- **Zurück.** Du öffnest „Änderungen“, wählst den Wechsel und siehst „Ein Raum kehrt zur alten Regel zurück. Eine abgelaufene Wartezeit bleibt beendet.“ Nach der Bestätigung führt der Rückweg zum Vertrag mit der neuen Erklärung.

**Automatische Maske.** Zahl ergibt Zahlenfeld mit Einheit und Bereich, Wahrheitswert eine ausdrückliche Ja/Nein-Wahl, Auswahl eine beschriftete Liste, Zeitraum eine Dauer, Datum eine lokale Auswahl, Quelle eine nach Fähigkeit gefilterte Suche. Gruppen, wiederholbare Zeilen, optionale Angaben, abhängige Felder, Reihenfolge und verständliche Vorschläge stammen aus dem Schema. Kein vorausgewählter gefährlicher Wechsel. Auch Leerzustand, Laden, gesperrter Zugriff, fehlende Verbindung und „noch keine Messung“ haben einen nächsten Schritt. Ein unbekannter Feldtyp erzeugt eine erklärbare Sperre.

**Bedienprobe.** Zehnjährige Testperson ohne Vorwissen oder gleichwertiger moderierter Verständnistest mit synthetischen Daten. Ohne Vorsagen finden, in eigenen Worten erklären, Grenze testen, fehlende Quelle korrigieren, einen Raum auswählen und den Wechsel zurücknehmen. Getrennt nachweisen, dass die Person Probe und echten Wechsel unterscheiden kann. Wo jemand raten muss, Text und Weg nacharbeiten. Keine echten Hausdaten im Test.

**Gleiche Oberfläche überall.** Direkt in Prisma und vollständig in Kaleido gespiegelt, samt Rückweg, Dialogen und Rechten. Kein bloßer Link. Bei fehlender Spiegelung bleibt der direkte Zugang. 360 und 768 Pixel sowie 1280 × 720 prüfen. Unter 901 Pixeln kompaktes Menü, mindestens 44 Pixel große Bedienziele, kein seitliches Seitenscrollen. Poppy One und Graphit, hell, dunkel und System, reduzierte Bewegung, Tastatur, sichtbarer Fokus, Vorlesen und Bedeutung ohne Farbe. Eine Hauptaktion pro Schritt. Auch im Expertenbereich keine Rohdaten, internen Kennungen oder Programmtexte. Das externe Dateiformat und die Befehle bleiben der Fachweg.

## 6. Was als Wahrheit zählt

### Werte, Zeit und Diagnose

Der Kern behält die Regeln aus [quality](../src/core_contracts/quality.py). „Nicht verfügbar“ ist die Anzeige eines nicht lieferbaren Wertes. Es entsteht kein sechster Status. Vollständigkeit der Einrichtung, Erreichbarkeit, Alter, fachlicher Zustand und Qualität bleiben unterscheidbar.

| Zustand | Inhalt und Folge |
|---|---|
| `valid` | Wert vorhanden, auch falsch oder null als Zahl. Verdächtige Messung bleibt nur bei erlaubter Nutzung mit herabgesetzter Qualität und Grund verwendbar. |
| `held` | Früherer Wert, ausdrücklich erlaubte Übergangszeit, Grund und feste Zukunftsgrenze `held_until`. Formal `healthy`, sichtbar gehalten. Kein frischer Beleg. |
| `unknown` | Kein Wert, `degraded` und Grund, etwa `input_unavailable`, `input_stale` oder `evaluation_error`. Unbekannt bedeutet weder aus noch leer. |
| `unresolved` | Kein Wert, `degraded` und erklärter offener Entscheid, etwa fehlende eindeutige Zuordnung. |
| `not_applicable` | Nachweislich nicht zutreffend, ohne Wert und `healthy`. Das Fehlen einer Meldung allein beweist das nie. |

- Nur entscheidende Eingänge bestimmen die Antwort. Bei „alle an“ genügt ein belegtes Aus für Nein. Bei „mindestens eine an“ genügt ein belegtes An für Ja. Reichen die Belege nicht, bleibt die Antwort offen. Lücken als `partial_evidence` erklären, keinen vollständigen Nachweis vortäuschen. Bei Vorrangregeln zählt ein echtes Nein. Ein unbekannter vorrangiger Fall blockiert, sofern keine ausdrücklich erlaubte Ausweichregel greift. Gleichstand ohne Entscheidung liefert `conflict`. Keine ungefragte Null, kein alter Wert nach Rechenfehler.
- Namen, Version, Quelle und Empfangsweg, alter und neuer Zustand, verwendete Eingänge samt Wert, Einheit, Messzeit, Alter und Güte, abgelehnte Alternativen, Parameter, Zwischenschritte des Bauplans, entscheidender Zweig, Frist, Ausgang, Grund, Dauer und Durchlauf gehören zur Diagnose. Bei Python ist die innere Rechnung über eindeutigen Quellstand und reproduzierbare Eingabe prüfbar. Fachliche Zwischenergebnisse als benannte Teilergebnisse ausgeben. Keine unkontrollierten Programmprotokolle.
- Beispiel der ersten Ebene. „Es ist dunkel, weil 39 unter deiner Grenze von 40 liegt.“ Darunter „Vor 2 Minuten gemessen“, „Welche Regel?“ und „Was fehlte?“. Bei einem Fehler „Die Rechnung wurde gestoppt. Für diesen Raum fehlt die Antwort.“ Vollständige fachliche Werte nur im dafür berechtigten lokalen Detail, sensible Teile geschützt. Externe Protokolle enthalten keine privaten Rohwerte. Für jeden aktuellen Wert bleibt die letzte Herleitung verfügbar. Alte Läufe haben eine sichtbare Aufbewahrungsfrist. Probe und echter Betrieb sind getrennt markiert.
- Ein Werkzeug darf keine Quelle erfinden, manuelle Herkunft unterstellen oder eine fehlende Messung durch die aktuelle Uhrzeit ersetzen. Der Kern setzt Herkunft und Qualität aus den Belegen zusammen. Problemregeln teilen einen stabilen Schlüssel je Ursache, kennen Beginn, Ende und Wiederkehr. Ihre eigene Meldung darf sie nicht erneut auslösen.

### Was über einen Wechsel oder Neustart hinweg gilt

Ein Speicherplatz gehört zu Vertrag, Einsatz, benanntem Schritt und gegebenenfalls Mitglied. Er trägt seine Bedeutung, Zustandsfassung, ursprüngliche Belegzeit, Beginn, absolute Frist und Generation. Beobachtung, Beurteilung und Erinnerung sind drei getrennte Dinge. Der Kern entscheidet pro Platz, nie pauschal für den ganzen Raum.

| Fall | Behalten, neu bewerten oder zurücksetzen |
|---|---|
| Nur Beschreibung oder gleich wirksame Regel | Beleg, Ausgangslage, Beginn, laufende Übergangszeit und absolute Frist bleiben gleich. Keine neue Flanke oder Zählung. |
| Kürzere Gültigkeit | Vom ursprünglichen Beleg rechnen. Ist er zu alt, sofort unbrauchbar, zusammenhängende Dauer endet. Kein neu erzeugtes Nachhalten. |
| Längere Gültigkeit | Ein alter echter Beleg kann wieder reichen. Die vergangene Lücke bleibt. Dauer frühestens ab wieder belegter Kontinuität. Keine verlängerte laufende Übergangsfrist. |
| Neue Quelle, Deutung, Überwachung oder Ablaufparameter | Verträglichkeit nach ADR 0006 und 0030 einzeln belegen. Ohne Nachweis betroffene Ausgangslage verwerfen und neu aufbauen. Eine bereits hohe erste Messung ist kein neuer Tastendruck. |
| Neustart oder fehlender Zusammenhang | Nur dauerhaft erklärte, passende und noch gültige Zustände zurückholen. Lücken zeigen, keine nacherfundenen Ereignisse. Flüchtige Klassengrenzen aus [0011](adr/0011-multiclass-bucket.md) beginnen neu, im uneindeutigen Band ohne Beleg offen. Auch ungültiger Eingang setzt deren Merker zurück. |
| Eingaben fehlen während einer Frist | Eine absolute Frist läuft weiter. Bei Fälligkeit einmal prüfen. Fehlt der erforderliche Beleg, bleibt die Entscheidung begründet offen und wird beim nächsten zulässigen Anlass erneut geprüft. Kein Verlängern durch Wiederholung. |
| Rückweg auf eine frühere Fassung | Denselben Verträglichkeitstest erneut ausführen. Alte Beobachtungen, verbrauchte Ereignisse und abgelaufene Fristen kommen durch die Versionswahl nicht zurück. |

**Zeit und Reihenfolge.** Pro Zeitart sind Ursprung, Startbedingung, Unterbrechung, Verlängerung, Ablauf und Grenzvergleich Pflicht. Reguläres Höchstalter wird bei Überschreiten verletzt. Manuell festgelegte Enden und Haltefristen gelten bis ausschließlich zum Endzeitpunkt. Ein zustandsführendes Ereignis hat keine erfundene regelmäßige Meldefrist. Bei `stable_for` bricht eine Beleglücke die zusammenhängende Dauer. Für Fenster gelten Anfang einschließlich und Ende ausschließlich, maximale Anzahl und Mindestabdeckung. Überlauf und verlorene Ereignisse erzeugen eine sichtbare Lücke.

Geordnete Eingänge desselben Zeitpunkts vor der dazugehörigen Frist verarbeiten. Annahmereihenfolge und eindeutige Ereignisnummer sichern. Doppelte Nachricht ignorieren, ersetzte Frist über Generation erkennen. Beim Wiederanlauf fällige Schritte in fachlicher Reihenfolge genau einmal abarbeiten, ohne bei jedem Neustart einen neuen Beginn zu setzen. Die besonderen Verfahren aus [0015](adr/0015-state-machine-deadlines.md), [0032](adr/0032-ordered-machine-commands.md) und [0033](adr/0033-wake-planning-staged-evaluation.md) bleiben erhalten. Keine echte Befehlswirkung aus einer Probe.

Zeitpunkte absolut in UTC, Kalender und Betriebstag in der benannten Ortszeit. Bei automatischer Planung in `Europe/Berlin` in die nächste gültige Zeit der Frühjahrslücke rücken und bei doppelter Stunde das erste Vorkommen nehmen. Ungültige manuelle Uhrzeiten ablehnen und doppelte Zeiten vor Bestätigung eindeutig anzeigen. Sommerzeitwechsel, Schaltjahr, Monatsende, Jahreswechsel und Neustart während der doppelten Stunde prüfen. Fehlender Kalenderausschnitt, Ladefehler und belegte leere Liste bleiben drei verschiedene Fälle.

## 7. Schutz des Hauses und Befehlszugang

### Getrennte Rechnung

1. **Eingang begrenzen.** Nur freigegebene, lokal vorhandene Bibliotheken und benötigte Werte. Unvertrauenswürdigen Text nie im Hauptprozess ausführen. Keine installierbaren Module, freien Shell-Befehle, fremden Binärdateien, Objektarchive oder nachgeladenen Modelle. Auch Tests, Importe, Tabellen, reguläre Ausdrücke und Dateientpacken haben Größen- und Zeitgrenzen.
2. **Prozess tatsächlich isolieren.** Eigene unprivilegierte Identität, keine zusätzlichen Rechte, leere bereinigte Umgebung, alle geerbten Verbindungen geschlossen, nur begrenzte Ein- und Ausgabe über eigene Kanäle. Kein Netzwerk einschließlich lokaler Dienste, kein HA, keine Datenbank, kein Gerätezutritt, keine App-Ordner, Schlüssel oder fremden Prozessdaten. Nur lesbare benötigte Laufzeitdateien, begrenzter flüchtiger Arbeitsbereich, kein eigener dauerhafter Zustand. Frischer Prozess je Auftrag mit sauberer Startvorlage, keine Übernahme fremder Daten.
3. **Schutz im Zielsystem belegen.** [HA-App-Konfiguration](https://developers.home-assistant.io/docs/apps/configuration/) und AppArmor beibehalten. Dateizugriff durch [Landlock](https://docs.kernel.org/userspace-api/landlock.html) oder nachweislich gleichwertige Isolierung begrenzen, Systemaufrufe und Prozessstart durch [seccomp](https://docs.kernel.org/userspace-api/seccomp_filter.html) ergänzend beschränken. Kein einzelner Filter und keine Python-Importliste reichen allein. Keine Abschwächung des HA-Schutzes. Falls das auf einem Host nicht durchsetzbar ist, Python dort gesperrt mit verständlicher Diagnose. YAML und übrige Verträge arbeiten weiter. Ohne funktionierenden Nachweis für das freigegebene Ziel ist 2.0 unvollständig.
4. **Ressourcen durchsetzen.** Externer Wächter für verstrichene Zeit, Rechenzeit, gesamten Arbeitsspeicher, Anzahl der Prozesse und Threads, Datenmenge und Arbeitsdateien. [Prozessgrenzen](https://docs.python.org/3.14/library/resource.html) und [Gruppenlimits](https://docs.docker.com/engine/containers/resource_constraints/) nach tatsächlicher Verfügbarkeit prüfen. Virtueller Adressraum allein belegt keine RAM-Grenze. Eine einzelne Rechnung darf niemals die ganze App durch Speichermangel beenden. Ganze Arbeitsgruppe bei Überschreitung beenden, aufräumen und die betroffene Ausgabe erklären.
5. **Last steuern.** Zunächst ein aktiver Python-Auftrag je Gerät, ein Rechenthread. Startwerte für Versuche mit kleinen Aufgaben sind 1 Sekunde Rechenzeit, 3 Sekunden Gesamtzeit, 128 MiB je Prozess und 256 KiB Antwort. Für große Rechnungen getrennt vorab getestete Klasse mit höherem Budget und seltenerem Takt, etwa 512 MiB und 10 Sekunden Gesamtzeit. Nur bei belegter Reserve zulassen. Das Werkzeug selbst kann diese Werte nicht erhöhen. Kalter Start zählt mit. Keine Reserven aus unbekannten Messwerten erfinden.
6. **Nachweis im Betrieb.** Beim Start und nach Imagewechsel die Grenzen mit harmlosen Gegenproben auf fehlenden Zugriff, Zeitstopp, Speicherstopp und Aufräumen belegen. Fällt ein Schutz aus, keine neue Python-Arbeit starten. Begrenztes Rechnen ist kein Beweis, dass beliebiger Python-Text immer dieselbe Zahl liefert. Systemuhr, Zufall und wechselnde externe Daten gehören nicht in die Rechnung. Gleiche Eingabe mehrfach mit gleicher Umgebung prüfen, unerklärte Unterschiede sperren.

### Vorrang und Ausfall

Der einzige Schreiber ordnet Ereignisse und speichert Ergebnisse. Er wartet nie in einer Transaktion auf Python, Netz oder einen Vergleich. Betroffene Arbeit erhält einen unveränderlichen Ausschnitt samt Eingangsfolge, Version, Platzgeneration und spätestem Ergebniszeitpunkt. Die Auswertung trennt unabhängige Zweige ab. Für zusammengehörige Felder gilt ein gemeinsamer, vorab begrenzter Abschluss. Kein Teilstand einer zusammengehörigen Gruppe wird veröffentlicht. Die Frist der gesamten Kette darf nicht durch viele Einzelaufrufe vervielfacht werden.

Späte Antworten mit überholtem Stand verwerfen. Ein neuer Messwert darf einen älteren offenen Rechenauftrag nur bei ausdrücklich ersetzbaren Messungen ablösen. Gesten, Befehle und Fristen bleiben geordnet. Begrenzte Warteschlangen mit sichtbarem Überlauf und unterbrochenem Zusammenhang. Kein endloser Neuversuch. Zuerst Wiederholungen und Vorschauen pausieren, dann aufwendige Hintergrundwerte begrenzen. Keine Flut unveränderter HA-Meldungen. Laufende Wahrheiten, Quittungen und Fristen behalten Vorrang.

Ein Absturz, falsches Format, nicht endliche Zahl oder Zeitablauf macht nur das betroffene Ergebnis unbekannt. Abhängige Werte entscheiden nach ihrer Belegregel weiter, unabhängige Geschwister bleiben verfügbar. Drei gleichartige Ausfälle einer Verwendung innerhalb von fünf Minuten pausieren sie zunächst für eine Minute. Dann genau eine Probe. Bei erneutem Fehler Wartezeit bis höchstens 30 Minuten verdoppeln. Erfolg oder geprüfter Versionswechsel setzt die Serie zurück. Sperre und Restzeit über Neustart wahren. Gezielte Wiederprüfung möglich, nie unter Umgehung der Schutzgrenzen. Bei defektem Ausführer separat alle betroffenen Verwendungen benennen.

### Ein gemeinsamer Prüfweg für App, CLI und MCP

Die Verwaltungs-API bleibt die einzige Schreibstelle. Das bestehende Schreibprotokoll `X-Authoring-Protocol: 2` und seine Vorbedingungen gelten für die vorhandenen Wege. Neue Fähigkeiten werden ausdrücklich ausgehandelt, unbekannte Pflichtmerkmale abgelehnt. CLI ist ein dünner Client, MCP übersetzt dieselben Vorgänge. Kein direkter Datenbank- oder Dateizugriff. Befehlsnamen sind Beispiele für das Design.

| Aufgabe | CLI unter `prisma extension` | MCP mit Präfix `extension_` |
|---|---|---|
| Finden, lesen, Verwendung und Herleitung | `list`, `show`, `uses`, `explain` | `list`, `show`, `uses`, `explain` |
| Anlegen, ändern und übertragen | `create`, `edit`, `import`, `export` | `create`, `edit`, `import`, `export` |
| Prüfen und vergleichen | `check`, `test`, `simulate`, `replay`, `preview` | `check`, `test`, `simulate`, `replay`, `preview` |
| Freigeben und zurücknehmen | `activate`, `rollback`, `receipt` | `activate`, `rollback`, `receipt` |
| Gespeicherte Sicht öffnen | `query` | `query` |

- CLI und MCP erhalten je einen eigenen rotierbaren, auf Aufgaben begrenzten Schlüssel. Schreibzugang zunächst aus. Leseschlüssel bleiben lesend. Schlüssel nur einmal offen zeigen, geschützt speichern, einzeln widerrufen, beim Wechsel kurzen ausdrücklich begrenzten Übergang erlauben. Widerruf entwertet auch offene Freigaben. Kein Schlüssel in Dateipaket, Argumentliste, Verlauf, Ausgabe oder Fehlermeldung. Geschützter lokaler Transport, keine Weitergabe fremder Zugangsdaten. Siehe [MCP-Sicherheit](https://modelcontextprotocol.io/specification/2025-11-25/basic/security_best_practices).
- Der Mensch bestätigt den konkreten Wechsel im aufrufenden Client oder in der App. Der KI-Helfer darf danach selbst aktivieren. Freigabe an Zugang, Plan, Inhalt, Empfänger, Folgen und Ablauf binden, einmalig verbrauchen. Keine Selbstfreigabe durch den Text einer Datei, eine Modellantwort oder einen allgemeinen Schalter. Nur Berechtigte dürfen exportieren oder echte Fälle sehen.
- Alle Wege liefern dieselben Feldfehler, Folgen und Belege. Schreibprotokoll nennt Zugang, Aktion, Zeit, Ergebnis und betroffene Fassungen. Kein vollständiger Programmtext. Pflichtproben umfassen falsche Rolle, abgelaufenen Plan, ausgetauschten Inhalt, Wiederholung nach Verbindungsverlust und Schlüsselwechsel zwischen Vorschau und Bestätigung.

### Risiken nach praktischer Bedeutung

Einschätzung für einen Haushalt vor den Maßnahmen, keine gemessenen Ausfallquoten. Häufige Bedien- und Datenfehler bekommen die meisten Gegenproben. Seltene schwere Schäden erfordern wenige harte Schranken.

| Risiko | Wahrscheinlichkeit | Folge | Wichtigster Nachweis |
|---|---|---|---|
| Falsche Grenze, Einheit oder Quelle | hoch | falsche Antwort trotz gültiger Zahl | Grenzfälle, Einheitenprüfung, Vergleich beider Fassungen |
| Alte Messung nach Lücke oder Neustart | hoch | falsche Anwesenheit oder Zeit | Ausfall und Wiederanlauf mit ursprünglicher Belegzeit |
| Ungewollt viele Nutzer wechseln | mittel | mehrere Räume betroffen | vollständige Folgeliste, gezielte Auswahl, Konfliktprobe |
| Rechenlast, Ereignisschwall oder voller Speicher | mittel | HA stockt, Werte fehlen | Lastversuch mit Reserven und wirksamer Drosselung |
| Bibliothek wechselt Verhalten | mittel | andere Ergebnisse nach App-Update | festgeschriebene Versionen, Vergleich vor Auslieferung |
| Absturz beim Speichern | gering | gemischter Stand oder Doppelaktion | Abbruch vor und nach dem dauerhaften Abschluss |
| Fremde Datei oder missbrauchter Schlüssel | geringer bei eigenen Dateien, höher beim Import | private Daten oder Änderungen gefährdet | getrennte Ausführung, minimale Rechte, Widerruf und bewusste Freigabe |

## 8. Bestehende Sonderfälle herauslösen

Die fachlichen Entscheidungen wandern in auswechselbare Pakete. Geordnete Beobachtung, geschützte Zielauflösung, dauerhafte Zeitplanung und verlässliche Veröffentlichung bleiben gemeinsame Dienste. Keine Hintertür in Form eines neuen fest programmierten Sonderbefehls je Beispiel.

| Referenz | Herauszulösender Teil | Vergleich, der den Wechsel stoppen kann |
|---|---|---|
| Rechner, [Neustarttests](../tests/test_pc_restart.py), #290 | Profil für Erreichbarkeit und Leistung, Auswahl, Übergangsregel und Vorlage. | Ein brauchbares ausdrückliches Nein des ersten Eingangs gewinnt auch gegen hohe Leistung. Bei Verlust nur die vorgesehene Haltezeit nutzen, danach erlaubten Leistungszweig prüfen. Wiederhergestelltes Startbild erzeugt keine neue Haltezeit. Diagnose unterscheidet `host`, `grace` und `watts`. |
| Leuchten und Abdeckungen, [Ressourcen](../src/core_contracts/resource_facts.py), #276–277 | Geräteprofile, Fähigkeitsfelder, Gruppen und Ausgabeprofile. | Bis 32 verschiedene Leuchten je heutiger Gruppenvorlage, Mehrfachmitgliedschaft über Gruppen erlaubt. Zustand getrennt von Erreichbarkeit. Zustand, Zielbezug, Fähigkeiten und Herkunft aus derselben Beobachtung. Beim Tausch alle Bindungen gemeinsam, veraltete `binding_revision` führt zu erneutem Lesen nach 409. Unklare Herkunft ist keine Handbedienung. |
| Raumhelligkeit, #275 | Kennlinien je Messquelle, Korrektur der Lichtanteile, Quellenwahl und Zeitregel. | Erste Innenmessung, zweite, dann zulässiger saisonaler Außenwert. Keine Hochrechnung außerhalb gemessener Punkte. Fehlende Einmessung als Befund. Unter 40 Lux sofort dunkel, über 90 Lux fünf Minuten durchgehend bis hell. Dazwischen keine Umschaltung. Genau 40 und 90 sowie unterbrochene fünf Minuten eigens prüfen. Andere Raumregeln wie 100 Lux oder immer dunkel sind Parameter beziehungsweise Varianten. 15 Minuten Mindestbrenndauer bleiben bei Luma. |
| Flur, [Bewegung](../src/core_contracts/motion.py), #278 | Erst Bewegung, dann Tür auf und zu, anschließend zwei Minuten ohne Bewegung. Bleibt die Tür angelehnt, beginnt keine Frist. | Bewegung innerhalb der Frist unterbricht den Nachweis. Weder Ereignislücke noch alter Tasterstand belegen Weggang. Rückkehr beendet die Episode. Der ermittelte Weggang ersetzt keine Ortsmessung. |
| Homeoffice und Arbeitslicht, #283 | Quellenentscheidung und Ablauf. | Homeoffice braucht Signal, Zuhause und Arbeitstag. Zustandslose Taste schaltet Arbeitslicht um. Langes An im Wachzustand setzt es. Aus Schlaf oder während des Aufwachens dient der Druck zunächst dem Wecken, danach braucht es eine neue Geste. Ende durch Taste, Schlaf, zweiten Abwesenheitsort oder Wegsein. Raum-Aus beendet den Modus nicht. Fehlende nötige Orts- oder Schlafdaten bleiben unbekannt. Die frühere Idee „Haushalt, höchstens drei Stunden“ ist überholt. |
| Öffnungszone, #288 als neue Anforderung | Zusätzliches Feld für einen frischen positiven Nachweis je Mitglied. | Ein frisches ganz offenes Mitglied genügt auch neben gehaltenen oder unklaren. Nur gehalten offen liefert niemals ein positives Frischesignal. Bei fehlender entscheidender Abdeckung offenlassen. Belegtes vollständiges Nein getrennt prüfen. Leere und unvollständige Zone ausweisen. Vorhandene Sammelfelder unverändert. |
| Medien, #259, #268, #279, #285 | Profile, führende Quelle, Sitzung und Schlüssel. | Bild und Ton können auseinanderfallen. Pause, Menü, Stopp, Fortsetzen und Titelwechsel unterscheiden. Kein erfundener Titel bei unbekannter Quelle, keine gezählte Wiedergabe durch bloße Katalogaufnahme. |
| Tagesphase, [M9.2](https://github.com/Levtos/prisma/issues/266#issuecomment-7740721768) | Formel und Zeitplan mit zwölf Abschnitten in vier Gruppen (3, 4, 4, 1) und den drei saisonalen Gewichtssätzen je Instanz. | Auf- und Untergang für gestern, heute und morgen auf das örtliche Datum prüfen. Betriebstag vom Frühmorgen bis zum nächsten Frühmorgen. Fehlende nötige Anker lassen die Phase unbekannt. Nur die Weckgrenze darf vorläufig lokal, danach mit 05:35 Uhr geplant werden. Alle 365 Tage der [Jahrestabelle 2027](../tests/fixtures/m92-2027.csv) mit höchstens einer Minute Abweichung prüfen. Zusätzlich ein Schaltjahr mit 366 Tagen und eigener Vergleichsrechnung prüfen. Kein pauschales Abbilden auf neun alte Phasen. |
| Tagesart und Wecken, #286, #297 | Kalender, drei Musterlisten, Vorrangtabelle, Ablauf und Umzug. | Abwesend vor Krank vor Urlaub vor Feiertag vor Wochenende vor Arbeitstag. Nur einschlägige ganztägige Termine, Ende ausschließlich. Fehlende Abdeckung ist nicht frei. Eigene alte uneindeutige Suchwörter bleiben laut #297 mit einmaligem Hinweis bei Urlaub. Abwesend sperrt automatisches Wecken und automatischen Vor-Schlaf. Handzeit hat Vorrang. Wecken nur aus Schlaf zu Hause. Vor-Schlaf-Fenster endet mit Morgen. Aufwachfrist von 60 Minuten ab ursprünglichem Beginn prüfen. Innerhalb des Fensters nur die Restzeit nachholen, danach als verpasst kennzeichnen. Tagesart ist kein Ort. |

**Zusätzliche Gegenproben für den Schlaf.** Die vier Zustände `awake`, `pre_sleep`, `sleep` und `waking` sowie der Beginn einer Episode bleiben erhalten. Automatischer Vor-Schlaf bei laufendem Fernseher, ausgeschaltetem Rechner und belegtem Zuhause standardmäßig ab 23:00 Uhr vor Arbeitstagen, sonst ab 00:00 Uhr. Maßgeblich ist der Folgetag des Betriebstags. Beide Uhrzeiten sind änderbar. Manuelle Tasten bleiben unabhängig vom Fenster. Eine Handzeit um 03:00 Uhr umgeht Untergrenze und Mindestschlaf. Sonst zählt der Mindestschlaf an freien Tagen ab tatsächlichem Schlafbeginn. Nur frische Wecksignale nach Zustandsbeginn zählen. Ein schon beim Start vorhandener Zustand und das Einschalten eines zeitgesteuerten Ruhemodus zählen nicht. Kurze Tastendrücke ändern den Schlafzustand nicht.

**Übernahme je Paket.** Bestehende Nutzer und ihre abweichenden Einstellungen erfassen. Alte Installation unverändert lassen. Kandidat zunächst ohne Veröffentlichung aus denselben Eingängen rechnen lassen. Exakte Gleichheit für Status, Gründe, Übergänge, Zuordnung und Reihenfolge fordern. Numerische Toleranz nur pro Feld mit Begründung. Winter, Sommer, Übergang, Mitternacht, Ausfall und Neustart einschließen. Für mehrjährige Kalendervergleiche mindestens drei Kalenderjahre einschließlich Schaltjahr verwenden.

Erst nach Referenzfällen und Vergleich mit aufgezeichneten passenden echten Abläufen einen ausgewählten Einsatz umstellen. Fehlende Aufzeichnungen als fehlenden Nachweis nennen. Alter und neuer Erzeuger dürfen nie gleichzeitig dieselbe Wahrheit veröffentlichen. Vor dem Ausbau des festen Zweigs Rückweg einmal wirklich erproben und alle Verbraucher einschließlich Exporten, Ansichten und Altvorlagen prüfen. Für nicht umgestellte Verbraucher bleibt der bisherige Weg erhalten.

## 9. Python-Bibliotheken für den Haushalt

### Auswahl und Leseschlüssel

**80 geprüfte Kandidaten in acht Gruppen**, zusätzlich die Standardbibliothek. Die Auswahl zielt auf viele verschiedene Aufgaben im Haus. Sie ist keine Rangfolge nach Downloads. **52 A** als feste Erstauswahl, **26 B** ebenfalls für die Auslieferung vorgesehen, sobald die genannte Zusatzprüfung gelingt, **2 C** in der untersuchten Version unvereinbar. Auch A durchläuft den gemeinsamen Bau- und Schutztest. Kein Paket wird beim Aktivieren aus dem Internet geholt. Ein fehlendes Paket wird vor dem Wechsel mit dem Grund genannt. Keinen Algorithmus still durch einen anderen ersetzen.

**Tatsächliche Basis.** Das [Laufzeitimage](../wuschel/Dockerfile) ist `python:3.14.5-slim-bookworm`, also Debian mit [glibc 2.36](https://packages.debian.org/bookworm/libc6). Die [App-Konfiguration](../wuschel/config.yaml) nennt aktuell ausschließlich amd64. Die frühere ARM-Planung in ADR 0022 ist keine Freigabe. Die zweite Spalte innerhalb der Architekturangabe bewertet daher eine mögliche aarch64-Ausgabe. Sie belegt keine heute installierbare ARM-App.

**Quellenstand 20.12.2026.** Jeder Paketname führt auf die geprüfte Fassung bei PyPI. Grundlage sind dort Python-Anforderung, Lizenzangabe bzw. Klassifizierung, Veröffentlichungsdatum und Dateiliste mit [Plattformkennzeichen](https://packaging.python.org/en/latest/specifications/platform-compatibility-tags/). Die Fassung ist ein Prüfbeispiel, keine Zusicherung der jeweils neuesten Version. Für das Design zusätzlich die tatsächlichen Lizenzdateien, eingebetteten Daten, mitgelieferten nativen Bibliotheken und alle indirekten Abhängigkeiten prüfen. BSD-2 und BSD-3 bezeichnen die jeweilige Klauselzahl, Plus bedeutet „oder später“. Unpräzise Angaben wie BSD oder GPL vor Auslieferung klären. AND verlangt alle genannten Bedingungen, OR erlaubt eine der genannten Alternativen.

- **Datei für amd64 / aarch64.** U ist ein plattformunabhängiges Python-Paket, N eine passende fertige Linux-Datei für CPython 3.14 oder eine dazu passende stabile Schnittstelle. Für beide nur die normale Python-Variante und passende glibc-Untergrenze ansetzen. Q bedeutet vorerst nur Quellarchiv nachgewiesen, ? bedeutet passendes Paket nicht belegt, – bedeutet unpassende Python-Anforderung. 54 U/U und 20 N/N ergeben 74 passende Direktpakete für beide. Drei Quellbauten, ein offener ARM-Nachweis und zwei Versionskonflikte bleiben. Ein U beweist nichts über native Unterpakete.
- **Platz.** Angegeben ist die veröffentlichte komprimierte Dateigröße, bei zwei Werten wieder amd64 vor aarch64. Q hinter der Größe bezeichnet ein Quellarchiv. Größe auch bei C nur zum Vergleich. Die installierte Zusatzgröße kann wegen Entpacken, Daten und gemeinsamen Unterpaketen erheblich abweichen. Größen nicht einfach addieren.
- **Last je Zeile.** S, M und L sind vorsichtige Planungsbudgets für zusätzlichen installierten Platz, zusätzlichen Arbeitsspeicher beim Import und kalten Start. S plant bis 20 MiB, 32 MiB und 0,2 Sekunden ein. M plant bis 150 MiB, 128 MiB und 1 Sekunde ein. L braucht einen eigenen Versuch auch oberhalb dieser Werte. Ein MiB sind 1.048.576 Byte. Die Klasse beschreibt eine kleine typische Aufgabe einschließlich wichtiger Abhängigkeiten. Sie ist keine Messung oder Sicherheitsgarantie. Gerade Bild-, Tabellen- und Bahndaten können den Bedarf bestimmen.
- **Pflege.** Monat der betrachteten Veröffentlichung als grobes Aktivitätssignal. „Frisch“ steht für 2026, „ruhig“ für 2024–2025, „alt“ für früher. Ein altes stabiles Paket kann gut funktionieren. Vor Festlegung zusätzlich offene Fehler, unterstützte Python-Versionen, Sicherheitsmeldungen und Ersatzweg prüfen.
- **Noch offen.** Kein gemeinsamer Abhängigkeitsbau, Import oder Lastlauf in einem HA-Image im Rahmen dieses Lastenhefts. Weder Lizenzfreigabe noch RAM-Verbrauch, Startzeiten oder gleichzeitige Installierbarkeit sind damit bewiesen.

**Bereits enthalten.** Die [Python-Standardbibliothek](https://docs.python.org/3.14/library/) unter der [PSF-Lizenz samt Hinweisen zu Komponenten](https://docs.python.org/3.14/license.html) gehört auf beiden Zielarchitekturen zur jeweiligen Python-Basis, soweit dort gebaut. Gezielt freigeben, etwa `math`, `statistics`, `decimal`, `fractions`, `datetime`, `zoneinfo`, `calendar`, `itertools`, `bisect`, `collections`, `functools`, `unicodedata`, `json`, `csv` und `tomllib`. Kein zusätzlicher Paketdownload. Einzelimporte wie S nachmessen. Keine pauschale Freigabe der Standardbibliothek, siehe [Sicherheitshinweise](https://docs.python.org/3.14/library/security_warnings.html). Netz-, Prozess-, Datei- und dynamische Ausführungsdienste gehören nicht zum Werkzeuganschluss.

### 9.1 Zeit und Kalender

| Paket und Quelle | Zweck | Lizenzangabe | Datei | Platz | Last | Pflege | Empfehlung |
|---|---|---|---|---|---|---|---|
| [python-dateutil 4.0.0](https://pypi.org/project/python-dateutil/4.0.0/) | Datum, Abstand und Wiederholung | BSD-3 | U/U | 92,9 kB | S | 2026-11 frisch | A |
| [tzdata 2026.6](https://pypi.org/project/tzdata/2026.6/) | Ortszeiten und Zeitwechsel | Apache-2.0 | U/U | 348,2 kB | S | 2026-10 frisch | A · identisch zur Kernuhr |
| [holidays 0.111](https://pypi.org/project/holidays/0.111/) | Regionale Feiertage berechnen | MIT | U/U | 2,1 MB | M | 2026-12 frisch | A · Kalenderquelle bleibt maßgeblich |
| [workalendar 17.0.0](https://pypi.org/project/workalendar/17.0.0/) | Arbeitstage verschiedener Regionen | MIT | U/U | 210,7 kB | M | 2023-01 alt | B · Kalenderdaten abgleichen |
| [convertdate 2.4.1](https://pypi.org/project/convertdate/2.4.1/) | Kalenderarten umrechnen | MIT | U/U | 48,4 kB | M | 2026-02 frisch | B · benötigt PyMeeus |
| [lunardate 0.3.0](https://pypi.org/project/lunardate/0.3.0/) | Chinesischer Mondkalender | GPL-3.0+ | U/U | 18,8 kB | S | 2026-07 frisch | B · Jahresbereich prüfen |
| [isodate 0.7.2](https://pypi.org/project/isodate/0.7.2/) | Zeitspannen im ISO-Format | BSD | U/U | 22,3 kB | S | 2024-10 ruhig | A |
| [icalendar 7.3.3](https://pypi.org/project/icalendar/7.3.3/) | Gelieferte Kalenderdaten lesen | BSD-2 | U/U | 542,3 kB | M | 2026-12 frisch | A · keine Terminabfrage |
| [recurring-ical-events 3.10.3](https://pypi.org/project/recurring-ical-events/3.10.3/) | Wiederholungen in Zeitfenstern | LGPL-3.0+ | U/U | 256,2 kB | M | 2026-12 frisch | A · Anzahl begrenzen |
| [croniter 8.0.0](https://pypi.org/project/croniter/8.0.0/) | Nächster Zeitpunkt nach Zeitmuster | MIT | U/U | 72,5 kB | S | 2026-12 frisch | A · Suchhorizont |

### 9.2 Astronomie und Kalenderrechnung

| Paket und Quelle | Zweck | Lizenzangabe | Datei | Platz | Last | Pflege | Empfehlung |
|---|---|---|---|---|---|---|---|
| [astral 3.2](https://pypi.org/project/astral/3.2/) | Sonnenstand und Dämmerung | Apache-2.0 | U/U | 38,3 kB | S | 2022-11 alt | A · Referenztage testen |
| [ephem 4.2.1](https://pypi.org/project/ephem/4.2.1/) | Mond und Planetenpositionen | MIT | N/N | 1,8 MB / 1,8 MB | S | 2026-02 frisch | A |
| [skyfield 1.55](https://pypi.org/project/skyfield/1.55/) | Himmelspositionen aus Bahndaten | MIT | U/U | 371,1 kB | L | 2026-08 frisch | B · nur mit lokalen Datensätzen |
| [sgp4 2.27](https://pypi.org/project/sgp4/2.27/) | Satellitenbahnen fortrechnen | MIT | N/N | 218,1 kB / 219,4 kB | S | 2026-07 frisch | A · Bahndaten als Eingang |
| [jplephem 2.24](https://pypi.org/project/jplephem/2.24/) | Bahntabellen auswerten | MIT | U/U | 49,6 kB | M | 2026-01 frisch | B · Datenausschnitt mitliefern |
| [pymeeus 0.5.12](https://pypi.org/project/pymeeus/0.5.12/) | Astronomische Kalenderrechnung | LGPL-3.0 | Q/Q | 5,8 MB Q | M | 2022-12 alt | B · eigener Bau |
| [suntime 1.3.2](https://pypi.org/project/suntime/1.3.2/) | Einfacher Sonnenaufgang | LGPL-3.0 | U/U | 7,2 kB | S | 2024-03 ruhig | B · Polartag testen |
| [astropy 8.0.3](https://pypi.org/project/astropy/8.0.3/) | Zeit- und Koordinatensysteme | BSD-3 | N/N | 10,4 MB / 10,4 MB | L | 2026-11 frisch | B · automatische Downloads aus |
| [pyerfa 2.0.1.5](https://pypi.org/project/pyerfa/2.0.1.5/) | Astronomische Referenzsysteme | BSD-3 | N/N | 738,7 kB / 692,8 kB | M | 2024-11 ruhig | A |
| [pyluach 2.3.0](https://pypi.org/project/pyluach/2.3.0/) | Hebräischer Kalender | MIT | U/U | 25,9 kB | S | 2025-09 ruhig | A |

### 9.3 Mathematik und Statistik

| Paket und Quelle | Zweck | Lizenzangabe | Datei | Platz | Last | Pflege | Empfehlung |
|---|---|---|---|---|---|---|---|
| [numpy 2.5.5](https://pypi.org/project/numpy/2.5.5/) | Felder und Vektoren | BSD-3 AND 0BSD AND MIT AND Zlib AND CC0-1.0 | N/N | 15,7 MB / 15,3 MB | M | 2026-11 frisch | A · ein Rechenthread |
| [scipy 1.18.1](https://pypi.org/project/scipy/1.18.1/) | Filter, Kurven und Statistik | BSD | N/N | 35,3 MB / 34,1 MB | L | 2026-08 frisch | A · Teilmodule laden |
| [pandas 3.1.2](https://pypi.org/project/pandas/3.1.2/) | Zeitreihen und Tabellen | BSD-3 | N/N | 12,0 MB / 11,6 MB | L | 2026-11 frisch | A · Zeilen begrenzen |
| [sympy 1.14.0](https://pypi.org/project/sympy/1.14.0/) | Symbolische Formeln | BSD | U/U | 6,3 MB | M | 2025-04 ruhig | B · nur feste Ausdrücke |
| [mpmath 1.4.1](https://pypi.org/project/mpmath/1.4.1/) | Hohe Rechengenauigkeit | BSD-3 | U/U | 567,8 kB | S | 2026-03 frisch | A · Stellen begrenzen |
| [statsmodels 0.15.0](https://pypi.org/project/statsmodels/0.15.0/) | Trends und Regression | BSD-3 | N/N | 12,1 MB / 11,8 MB | L | 2026-08 frisch | B · kleine Fenster |
| [scikit-learn 1.10.0](https://pypi.org/project/scikit-learn/1.10.0/) | Gruppieren und Ausreißer erkennen | BSD-3 | N/N | 9,6 MB / 9,3 MB | L | 2026-12 frisch | B · keine Modelldateien |
| [sortedcontainers 2.4.0](https://pypi.org/project/sortedcontainers/2.4.0/) | Sortierte Messreihen | Apache-2.0 | U/U | 29,6 kB | S | 2021-05 alt | A |
| [uncertainties 3.2.3](https://pypi.org/project/uncertainties/3.2.3/) | Fehlerfortpflanzung bei Messungen | BSD-3 | U/U | 60,1 kB | M | 2025-04 ruhig | A |
| [networkx 3.7](https://pypi.org/project/networkx/3.7/) | Wege und Zusammenhang von Gruppen | BSD-3 | U/U | 2,1 MB | M | 2026-09 frisch | A · Knotengrenze |

### 9.4 Signale, Farben und Bilder

| Paket und Quelle | Zweck | Lizenzangabe | Datei | Platz | Last | Pflege | Empfehlung |
|---|---|---|---|---|---|---|---|
| [PyWavelets 1.9.0](https://pypi.org/project/PyWavelets/1.9.0/) | Störungen nach Zeitskala trennen | MIT AND BSD-3 | N/N | 4,5 MB / 4,4 MB | L | 2025-08 ruhig | A |
| [filterpy 2.0.0](https://pypi.org/project/filterpy/2.0.0/) | Messwerte mit Kalman-Filtern glätten | MIT | U/U | 111,4 kB | L | 2026-10 frisch | B · Zustand im Kern |
| [bottleneck 1.6.0](https://pypi.org/project/bottleneck/1.6.0/) | Gleitende Minima und Mittelwerte | BSD-2 | N/N | 378,3 kB / 369,0 kB | M | 2025-09 ruhig | A |
| [ruptures 1.1.10](https://pypi.org/project/ruptures/1.1.10/) | Sprungstellen in Reihen | BSD-2 | –/– | 320,7 kB Q | L | 2025-09 ruhig | C · verlangt Python unter 3.14 |
| [rapidfuzz 4.0.1](https://pypi.org/project/rapidfuzz/4.0.1/) | Ähnliche Texte finden | MIT | N/N | 3,1 MB / 1,6 MB | S | 2026-12 frisch | A · kein Identitätsbeweis |
| [colorspacious 1.1.2](https://pypi.org/project/colorspacious/1.1.2/) | Farbwahrnehmung umrechnen | MIT | U/U | 37,7 kB | M | 2018-04 alt | B · NumPy-Verträglichkeit |
| [webcolors 25.10.0](https://pypi.org/project/webcolors/25.10.0/) | Farbnamen und Farbwerte | BSD-3 | U/U | 14,9 kB | S | 2025-10 ruhig | A |
| [colour-science 0.4.7](https://pypi.org/project/colour-science/0.4.7/) | Farbräume und Farbtemperatur | BSD-3 | U/U | 9,1 MB | L | 2025-12 ruhig | B · Teilmodule |
| [pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/) | Bildmerkmale aus kleinen Testdaten | MIT-CMU | N/N | 7,1 MB / 6,5 MB | M | 2026-10 frisch | B · Pixelgrenze |
| [imageio 2.38.2](https://pypi.org/project/imageio/2.38.2/) | Bildformate lesen | BSD-2 | U/U | 328,7 kB | M | 2026-11 frisch | B · nur lokale Speicherpuffer |

### 9.5 Einheiten und Geodaten

| Paket und Quelle | Zweck | Lizenzangabe | Datei | Platz | Last | Pflege | Empfehlung |
|---|---|---|---|---|---|---|---|
| [pint 0.26.2](https://pypi.org/project/pint/0.26.2/) | Einheiten prüfen und umrechnen | BSD-3 | U/U | 351,9 kB | M | 2026-10 frisch | A |
| [babel 2.18.0](https://pypi.org/project/babel/2.18.0/) | Ortsübliche Zahlen und Einheiten | BSD-3 | U/U | 10,2 MB | M | 2026-02 frisch | A · feste Sprache |
| [geographiclib 2.1](https://pypi.org/project/geographiclib/2.1/) | Entfernung auf der Erde | MIT | U/U | 40,7 kB | S | 2025-08 ruhig | A |
| [geopy 2.5.0](https://pypi.org/project/geopy/2.5.0/) | Geodätische Abstände | MIT | U/U | 114,6 kB | S | 2026-07 frisch | A · ausschließlich Distanz |
| [shapely 2.2.0](https://pypi.org/project/shapely/2.2.0/) | Punkte in Flächen prüfen | BSD-3 | N/N | 2,3 MB / 2,2 MB | M | 2026-10 frisch | A |
| [pyproj 3.8.0](https://pypi.org/project/pyproj/3.8.0/) | Koordinatensysteme wechseln | MIT | N/N | 9,9 MB / 10,0 MB | M | 2026-09 frisch | B · lokale Gitter |
| [haversine 2.9.0](https://pypi.org/project/haversine/2.9.0/) | Luftlinie auf der Kugel | MIT | U/U | 7,7 kB | S | 2024-11 ruhig | A |
| [geohash2 1.1](https://pypi.org/project/geohash2/1.1/) | Gebiet als Kurzcode | AGPL-3.0+ | Q/Q | 15,4 kB Q | S | 2017-07 alt | B · Quellbau und Lizenzprüfung |
| [pycountry 26.2.16](https://pypi.org/project/pycountry/26.2.16/) | Länder und Regionen | LGPL-2.1-only | U/U | 8,0 MB | M | 2026-02 frisch | A |
| [timezonefinder 8.2.5](https://pypi.org/project/timezonefinder/8.2.5/) | Zeitzone zu Koordinaten | MIT | N/? | 55,0 MB / ? | L | 2026-07 frisch | B · ARM-Bau und Datenlizenz prüfen |

### 9.6 Wetter, Energie und Stoffwerte

| Paket und Quelle | Zweck | Lizenzangabe | Datei | Platz | Last | Pflege | Empfehlung |
|---|---|---|---|---|---|---|---|
| [psychrolib 2.5.0](https://pypi.org/project/psychrolib/2.5.0/) | Feuchte und Taupunkt | MIT | Q/Q | 9,5 kB Q | S | 2020-04 alt | B · Quellbau, Einheit fixieren |
| [metpy 1.7.1](https://pypi.org/project/metpy/1.7.1/) | Wettergrößen und Wind | BSD-3 | U/U | 424,4 kB | L | 2025-08 ruhig | B · nur Formeln |
| [pvlib 0.16.2](https://pypi.org/project/pvlib/0.16.2/) | Sonnenstrahlung und Solarertrag | BSD-3 | U/U | 19,4 MB | L | 2026-12 frisch | A · keine Wetterabfrage |
| [windpowerlib 0.2.2](https://pypi.org/project/windpowerlib/0.2.2/) | Windleistung abschätzen | MIT | U/U | 74,8 kB | L | 2024-02 ruhig | B · lokale Kennlinie |
| [pythermalcomfort 4.9.1](https://pypi.org/project/pythermalcomfort/4.9.1/) | Wärmeempfinden abschätzen | MIT | U/U | 398,0 kB | L | 2026-12 frisch | B · Laufzeitübersetzung prüfen |
| [psychrochart 0.11.1](https://pypi.org/project/psychrochart/0.11.1/) | Feuchte-Luft-Diagramm | MIT | –/– | 47,2 kB | L | 2024-04 ruhig | C · verlangt Python unter 3.14 |
| [rainflow 3.3.0](https://pypi.org/project/rainflow/3.3.0/) | Lastwechsel zählen | MIT | U/U | 5,0 kB | S | 2026-11 frisch | A |
| [fluids 1.3.1](https://pypi.org/project/fluids/1.3.1/) | Strömung und Druckverlust | MIT | U/U | 608,8 kB | M | 2026-06 frisch | A |
| [CoolProp 8.1.0](https://pypi.org/project/CoolProp/8.1.0/) | Stoffwerte für Wärmeberechnung | MIT | N/N | 11,3 MB / 11,3 MB | L | 2026-11 frisch | B · Referenzpunkte |
| [pysolar 0.13](https://pypi.org/project/pysolar/0.13/) | Sonnenhöhe und Bestrahlung | GPL laut PyPI | U/U | 46,9 kB | M | 2025-01 ruhig | B · Lizenzfassung klären |

### 9.7 Formate und Prüfung

| Paket und Quelle | Zweck | Lizenzangabe | Datei | Platz | Last | Pflege | Empfehlung |
|---|---|---|---|---|---|---|---|
| [pyyaml 6.0.5](https://pypi.org/project/pyyaml/6.0.5/) | Strukturierte Textdaten lesen | MIT | N/N | 820,5 kB / 805,1 kB | S | 2026-12 frisch | A · sicherer Teilumfang |
| [ruamel.yaml 0.19.1](https://pypi.org/project/ruamel.yaml/0.19.1/) | YAML mit Kommentaren | MIT | U/U | 118,1 kB | S | 2026-01 frisch | A · keine Objektkonstruktion |
| [orjson 3.13.0](https://pypi.org/project/orjson/3.13.0/) | Begrenzte JSON-Daten verarbeiten | MPL-2.0 AND (Apache-2.0 OR MIT) | N/N | 130,4 kB / 129,0 kB | S | 2026-10 frisch | A |
| [msgpack 1.2.4](https://pypi.org/project/msgpack/1.2.4/) | Kompakte Nachrichten lesen | Apache-2.0 | N/N | 465,1 kB / 455,2 kB | S | 2026-10 frisch | A · keine Erweiterungshaken |
| [cbor2 6.3.0](https://pypi.org/project/cbor2/6.3.0/) | Kompakte Sensordaten lesen | MIT | N/N | 477,9 kB / 465,2 kB | S | 2026-11 frisch | A · Typen begrenzen |
| [defusedxml 0.7.1](https://pypi.org/project/defusedxml/0.7.1/) | XML defensiv lesen | PSF | U/U | 25,6 kB | S | 2021-03 alt | A · Größenlimit bleibt |
| [tomli-w 1.2.0](https://pypi.org/project/tomli-w/1.2.0/) | Einstellungen als TOML ausgeben | MIT | U/U | 6,7 kB | S | 2025-01 ruhig | A |
| [jsonschema 4.26.0](https://pypi.org/project/jsonschema/4.26.0/) | Eingabeformen prüfen | MIT | U/U | 90,6 kB | M | 2026-01 frisch | A · lokale Verweise |
| [pydantic 2.14.4](https://pypi.org/project/pydantic/2.14.4/) | Strukturierte Werte prüfen | MIT | U/U | 494,9 kB | M | 2026-11 frisch | A · native Abhängigkeit prüfen |
| [attrs 26.1.0](https://pypi.org/project/attrs/26.1.0/) | Datenklassen und Prüfungen | MIT | U/U | 67,5 kB | S | 2026-03 frisch | A |

### 9.8 Abfragen, Vergleiche und Hilfen

| Paket und Quelle | Zweck | Lizenzangabe | Datei | Platz | Last | Pflege | Empfehlung |
|---|---|---|---|---|---|---|---|
| [jmespath 1.1.0](https://pypi.org/project/jmespath/1.1.0/) | Felder in Daten auswählen | MIT | U/U | 20,4 kB | S | 2026-01 frisch | A |
| [jsonpointer 3.12](https://pypi.org/project/jsonpointer/3.12/) | Ein Feld präzise adressieren | BSD-3 | U/U | 10,6 kB | S | 2026-11 frisch | A |
| [jsonpatch 1.49](https://pypi.org/project/jsonpatch/1.49/) | Geplante Änderungen beschreiben | BSD-3 | U/U | 27,4 kB | S | 2026-12 frisch | A · zugelassene Pfade |
| [deepdiff 9.3.0](https://pypi.org/project/deepdiff/9.3.0/) | Verschachtelte Werte vergleichen | MIT | U/U | 200,7 kB | M | 2026-12 frisch | A · Vergleich begrenzen |
| [more-itertools 11.2.1](https://pypi.org/project/more-itertools/11.2.1/) | Fenster und Folgen bilden | MIT | U/U | 74,4 kB | S | 2026-10 frisch | A |
| [cachetools 8.0.5](https://pypi.org/project/cachetools/8.0.5/) | Zwischenergebnisse im Aufruf | MIT | U/U | 19,8 kB | S | 2026-12 frisch | A · begrenzt und flüchtig |
| [intervaltree 3.2.1](https://pypi.org/project/intervaltree/3.2.1/) | Überschneidende Termine suchen | Apache-2.0 | U/U | 25,9 kB | S | 2025-12 ruhig | A |
| [python-slugify 8.0.4](https://pypi.org/project/python-slugify/8.0.4/) | Lesbare Kurzformen bilden | MIT | U/U | 10,1 kB | S | 2024-02 ruhig | B · Transliteration prüfen |
| [packaging 26.4](https://pypi.org/project/packaging/26.4/) | Paketversionen vergleichen | Apache-2.0 OR BSD-2 | U/U | 140,0 kB | S | 2026-11 frisch | A |
| [referencing 0.37.0](https://pypi.org/project/referencing/0.37.0/) | Lokale Schemaverweise auflösen | MIT | U/U | 26,8 kB | S | 2025-10 ruhig | A · kein Nachladen |

### 9.9 Aufnahmeprüfung vor dem Imagebau und im fertigen Image

1. Für jede Architektur in einer sauberen Kopie der wirklichen Basis die vollständige gemeinsame Abhängigkeitsliste samt Prüfsummen erstellen. Direkte und indirekte Pakete, Daten, Lizenzen und Hinweise als Stückliste festhalten. Quellbauten nur in getrennter Bauumgebung. Keine Bauwerkzeuge im Ausführer. Bei einem Konflikt zuerst kompatible Fassungen oder zwei fest mitgelieferte, getrennte Umgebungen untersuchen.
2. Jedes Paket isoliert und in Kombination mit seinem Fachgebiet prüfen. Beispiele sind Zeitzonenwechsel, Polartag, Temperatur in zwei Einheiten, kurze und lückenhafte Messreihe, fehlerhaftes Dokument und leere Geometrie. Kein Netz auch beim ersten Import, keine stillen Datenupdates. Datensätze für Bahnen, Feiertage und Zeitzonen mit Geltungsbereich und Stand ausweisen. Statische Tabellen ersetzen keinen aktuellen Wetter- oder Kalenderabruf.
3. Je Paket und Architektur protokollieren, wie viel größer das komprimierte Image und die entpackte Installation gegenüber derselben Basis werden. Einmal allein mit Unterpaketen und einmal zusätzlich zur gemeinsamen Auswahl messen. Geteilte Bestandteile nur einmal im Gesamtbedarf zählen. Je 30 kalte und warme Versuche. Mittlere und 95. Perzentilzeit für Import und typische Rechnung, höchste reale Speicherbelegung des Prozesses und der gesamten Gruppe, geteilten Speicher anteilig und verbleibende Reserve von HA erfassen. Im Bericht fehlende Werte als „unbekannt“ führen.
4. App-Start mit leerem und vollem Kasten vergleichen. Kein Vorladen aller Pakete. Schwere Bibliothek nur für passend eingeplante Arbeit laden. Bei Überschreitung zuerst Takt, gleichzeitig laufende Arbeit, Datenmenge oder Ladetechnik anpassen. Eine langsame Bibliothek allein ist kein Ablehnungsgrund. Unbeherrschbare Gefährdung von HA, fehlende Kompatibilität, unzulässige Weitergabe oder fehlende Abschottung sperren die betreffende Fassung mit dokumentierter Alternative.
5. Für die zwei C-Fälle zunächst Sprungerkennung mit gleitenden Fenstern und SciPy sowie Stoffwerte aus PsychroLib oder CoolProp anbieten. Fachliche Gleichwertigkeit je Beispiel nachweisen. Beim nächsten Kern-Release alle verwendeten Bibliotheksstände mit den aufgezeichneten Vergleichsfällen prüfen. Ein Werkzeug darf die mitgelieferte Liste anzeigen und seine Anforderungen daran prüfen.

## 10. Abgleich mit den offenen Aufgaben

Stichtag 20.12.2026. Abfrage der offenen Issues ohne Pull Requests in [Prisma](https://github.com/Levtos/prisma/issues?q=is%3Aissue%20is%3Aopen), [Luma](https://github.com/Levtos/luma/issues?q=is%3Aissue%20is%3Aopen) und [Somnus](https://github.com/Levtos/somnus/issues?q=is%3Aissue%20is%3Aopen), dazu genau Kaleido #27. Spätere Präzisierungen in den Diskussionen haben Vorrang. Offene Aufgaben können bereits ausgelieferte Teile enthalten. Bewertet wird die fachliche Wiederholbarkeit auf dem gemeinsamen 2.0-Kern einschließlich vorhandener Dienste aus 1.3.0. Es geht weder um die Zahl noch ausstehender Releases noch um eine Freigabe zur Schließung.

- **E · Als Erweiterung ohne Release lösbar.** Der Bedarf passt vollständig in die beschriebenen Anschlüsse. Vorausgesetzt sind vorhandene passende Quelldaten, feste Bibliotheken und bereits eingeführte allgemeine Dienste. Für jeden E-Fall muss eine neue Variante allein durch Import oder Maske denselben Weg bis zur Diagnose und zurück bestehen.
- **K · Braucht weiterhin Kerncode.** Mindestens ein wesentlicher Teil verändert den gemeinsamen Dienst, eine Oberfläche, einen Transport oder das zuständige Plugin. Bei Luma und Kaleido bezeichnet K Arbeit dort. Daraus folgt kein Prisma-Release. Gemischte Sammelaufgaben zählen einmal bei K.
- **K∗ · Auf der Seite „nicht allein als Erweiterung lösbar“ gesondert ausgewiesen.** Zwei Aufgaben bestehen aus Projektarbeit. Es wäre sachlich falsch, dafür Quellcode zu fordern.

| Bestand | Offen | E | K | K∗ |
|---|---:|---:|---:|---:|
| Prisma | 32 | 17 | 13 | 2 |
| Luma | 22 | 0 | 22 | 0 |
| Somnus | 0 | 0 | 0 | 0 |
| Kaleido, nur #27 | 1 | 0 | 1 | 0 |
| **Gesamt** | **55** | **17** | **36** | **2** |

**Aussage für das Ziel.** 17 der 30 fachlich oder technisch zu bewertenden Prisma-Aufgaben können ihre Fachlogik künftig über Dateien erhalten. Die übrigen 13 zeigen vor allem Grenzen bei Bedienung, sicheren Datenwegen und der gemeinsamen Speicherung. Die gesonderten 23 Aufgaben anderer Anwendungen würden durch mehr Python-Bibliotheken allein nicht verschwinden. Der entscheidende Nachweis ist eine neue, bisher unbekannte Variante aller 17 E-Fälle auf demselben unveränderten Image.

### Prisma

| Issue | Bedarf | Weg | Was genügt oder noch fehlt |
|---|---|---|---|
| [#74](https://github.com/Levtos/prisma/issues/74) | Arbeitsbasis | K∗ | Rollen, Freigaben und Betriebsregeln sind Projektarbeit. Die historische Ausführerplanung ist überholt. |
| [#106](https://github.com/Levtos/prisma/issues/106) | KI-Zugang | K | Lesen seit 1.1.0. Schreibrolle, Bestätigung und Transport müssen einmal im Kern entstehen. Danach tragen sie alle Arten. |
| [#137](https://github.com/Levtos/prisma/issues/137) | Zurückgestellte Architektur | K | Steckplätze, Abschalten fester Module, Tests und Betriebsform ändern die App. Auslöser einzeln beachten, Teile des Arbeitswegs existieren schon. |
| [#151](https://github.com/Levtos/prisma/issues/151) | Bedienprüfung | K | Die Befunde F01–23, K01–07 und L01–06 betreffen Navigation, Formulare, Status und Schutz vor Verlust. Hilfetexte allein genügen nicht. |
| [#250](https://github.com/Levtos/prisma/issues/250) | Kennung ändern | K | Historie, alle Verweise und die HA-Identität müssen zusammen umziehen. Eine Versionsabbildung darf das nicht. |
| [#258](https://github.com/Levtos/prisma/issues/258) | Stockende Übernahme | K | Kopien im Schreiber und Kosten der Statusabfrage im Kern beheben und messen. Prüfstein für Paket 2. |
| [#259](https://github.com/Levtos/prisma/issues/259) | Titelschlüssel | E | Nach R38b genügt ein stabiles Merkmal aus Geräteprofil und Umwandler. Der alte Abgleich von Lichtstilen ist entfallen. |
| [#263](https://github.com/Levtos/prisma/issues/263) | Wirkungsbeleg | K | Kaleido, Prisma und Traber müssen Versuch und echte Beobachtung sicher verbinden. Weder ein gleicher Wert noch eine Quittung genügt. Kein Pflichtpunkt für Luma 1.0. |
| [#266](https://github.com/Levtos/prisma/issues/266) | Sonnenmodell | E | Datumsregel, Rechenwerkzeug, Zeitplan und Vorlage für 3–4–4–1 mit vorhandenen Sonnenzeiten. 1.3.0. Der allgemeine Handyumbau liegt inzwischen bei #295. |
| [#268](https://github.com/Levtos/prisma/issues/268) | Zusätzliche Titelquelle | E | Geräteprofil, Auswahl vor Katalogzugriff, getrennte Schlüssel für Serie und Folge, Aufnahme ohne Zählen über die vorhandene Katalogfunktion aus 1.1.0. Kein Netzabruf. |
| [#269](https://github.com/Levtos/prisma/issues/269) | Folgen bis zum Speichern | K | Nur der Schreiber kann die bestätigte Menge bis zum Abschluss schützen. Seit 1.1.0 für Vorlagen, auf alle Arten ausdehnen. |
| [#273](https://github.com/Levtos/prisma/issues/273) | Cover und Bildarchiv | K | Lokale Trefferwertung ist möglich. Geschützter Abruf, Bildspeicher, Rechte und Pflege brauchen eigenen Code. Externe Suche aus dem alten Bild ist keine erlaubte Werkzeugfunktion. |
| [#274](https://github.com/Levtos/prisma/issues/274) | Bildschirmreferenz | K | Bedarf, autorisierter Einzelabruf, Traber-Antwort und private kurzlebige Übergabe fehlen als allgemeine Eingänge. Gleiche Adresse beweist kein frisches Bild. |
| [#275](https://github.com/Levtos/prisma/issues/275) | Raum dunkel | E | Kennlinie, Quellenwahl, Zeitregel und Vorlage ziehen Lichtbeiträge ab. 1.3.0, Einmessen vor Ort bleibt nötig. |
| [#276](https://github.com/Levtos/prisma/issues/276) | Lichtgruppen | E | Vorlage mit Mitgliederliste und Aggregat für Schaltzustand, Erreichbarkeit und Qualität. 1.3.0. |
| [#277](https://github.com/Levtos/prisma/issues/277) | Licht und Rollo | E | Geräteprofil und Vorlage nutzen die seit 1.3.0 vorhandene gemeinsame Zuordnung von Ziel, Ist, Fähigkeiten und Herkunft. Ein neuer Transport wäre K. |
| [#278](https://github.com/Levtos/prisma/issues/278) | Flur und Tür | E | Ereignisfolge, Zeitregel und neue Rückkehr unterscheiden Weggang und Ort. 1.3.0. |
| [#279](https://github.com/Levtos/prisma/issues/279) | Pause | E | Umwandler und Auswahl pro Quelle und für die führende Quelle. Pause bleibt von Stopp und Aus getrennt. 1.3.0, Geräteprüfung offen. |
| [#280](https://github.com/Levtos/prisma/issues/280) | Anlässe | E | Datumsregeln, parallele Treffer und Ablauf für eine zustandslose Taste bis zum nächsten Betriebstag oder erneuten Druck. |
| [#281](https://github.com/Levtos/prisma/issues/281) | Tasten | E | Geräteprofil und Ereignismuster für bereits erkannte Gesten auf dem geordneten Eingang aus 1.2.0. Neue Ereignisübertragung selbst wäre K. |
| [#282](https://github.com/Levtos/prisma/issues/282) | Simulationsrahmen | E | Ortsauswahl und Zeitregel liefern Abwesenheit einschließlich zweitem Ort, Beginn der Dunkelheit und Betriebstag. Ende bei Ankunft, spätestens Frühmorgen. Aufzeichnung in Luma. |
| [#283](https://github.com/Levtos/prisma/issues/283) | Homeoffice und Arbeitslicht | E | Entscheidung und Ablauf mit Taste, langer Geste und Endbedingungen. 1.3.0. Kein zusätzlicher Drei-Stunden-Timer. |
| [#284](https://github.com/Levtos/prisma/issues/284) | Sammlung für Luma | K | Viele Einzelwerte sind E. Der gesamte Umfang verlangt mindestens Cover und Bildschirmzugang sowie deren Nachweis. #263 ist dafür kein Freigabekriterium. |
| [#285](https://github.com/Levtos/prisma/issues/285) | Führendes Medium | E | Quellenwahl, Sitzungsregel und Titelschlüssel einschließlich Menü. Bildquelle kann trotz separatem Ton führen. 1.3.0, Nachweis über einen Abend bleibt offen. |
| [#286](https://github.com/Levtos/prisma/issues/286) | Schlaf und Wecken | E | Ablauf, Ereignisse, Datumsregel und Planwerkzeug auf vorhandenem Befehlsweg. Grundlagen 1.2.0, Präzisierungen 1.3.0. Weckregie bleibt außerhalb. |
| [#287](https://github.com/Levtos/prisma/issues/287) | Somnus-Prüfung | K∗ | Gegenprüfung und Entscheidungen sind Projektarbeit. Die ausführbaren Fälle gehören zu #286. |
| [#288](https://github.com/Levtos/prisma/issues/288) | Frisch ganz offen | E | Zusätzliches Vorlagenfeld mit Nachweis je Mitglied. Alte Sammelwerte reichen nicht aus. Bestehende Felder unverändert lassen. |
| [#289](https://github.com/Levtos/prisma/issues/289) | Sammlung für Umbra | K | Geräteprofile, frischer Öffnungsbeleg und Gesten sind E. Die gesamte Liste umfasst auch den Rückkanal für Status und Anforderungen in Kaleido. |
| [#290](https://github.com/Levtos/prisma/issues/290) | Rechner und Schlaf nach Neustart | E | Nach dem Befund vom 19.12. Verknüpfung und Haltezeit ändern, Zweig erklären, Wiederanlauf prüfen. Kein belegter allgemeiner Stillstand des Kerns. Diagnose in 1.3.0. |
| [#294](https://github.com/Levtos/prisma/issues/294) | Import, Vorschau, Verlauf | K | Ort der Aktion, verständliche Listenunterschiede und Standardansicht des Verlaufs sind gemeinsame Bedienfunktionen. |
| [#295](https://github.com/Levtos/prisma/issues/295) | Handybedienung | K | Alle Seiten und Dialoge im gemeinsamen Rahmen anpassen und auf drei Breiten prüfen. Aus dem Umfang von 1.3.0 herausgelöst. |
| [#297](https://github.com/Levtos/prisma/issues/297) | Sechs Tagesarten | E | Datumsregel, Reihenfolge, drei Musterlisten und Migrationsregel für eigene Wörter. 1.3.0. |

### Luma

| Issue | Bedarf | Weg | Was genügt oder noch fehlt |
|---|---|---|---|
| [#1](https://github.com/Levtos/luma/issues/1) | Aufbau | K | Entwurf des Plugins mit eigenem Zustand, Datenmodell und Übernahmeplan. Design bereits abgenommen. |
| [#3](https://github.com/Levtos/luma/issues/3) | Qualität und Einrichtung | K | Luma entscheidet den Umgang mit fehlenden Fakten und sperrt Aktionen vor der Einrichtung. Ein örtlicher Ersatz für Anwesenheit ändert Prisma nicht. |
| [#4](https://github.com/Levtos/luma/issues/4) | Lichtwunsch | K | Aus Gruppen und Tagesphase je Lampe den Gewinner, Kelvin und Helligkeit bestimmen. |
| [#5](https://github.com/Levtos/luma/issues/5) | Vorrang und Sperren | K | Nachleuchten und Mindestbrenndauer sind Lichtentscheidungen. Unbekannte Anwesenheit hebt die Weggangssperre nicht auf. |
| [#6](https://github.com/Levtos/luma/issues/6) | Senden und Ausnahmen | K | Zielvergleich, Überblendung, Wiederholung und Schutz manueller Eingriffe sind Ausführungszustand. |
| [#7](https://github.com/Levtos/luma/issues/7) | Einmessen | K | Lampen gezielt schalten und Messreihe exportieren. Prisma kann die geprüften Kennlinien danach als Parameter nutzen. |
| [#8](https://github.com/Levtos/luma/issues/8) | Raumtaster | K | Prisma liefert Gesten. Die Überstimmung und ihre Aufhebung gelten je Lichtgruppe in Luma. |
| [#9](https://github.com/Levtos/luma/issues/9) | Modi | K | Arbeitslicht und Anwesenheit sind Fakten. Aufhellung, Farbtemperatur und Rangfolge sind Lichtwünsche. |
| [#10](https://github.com/Levtos/luma/issues/10) | Flur und Bad | K | Lichtende und 3.600 Sekunden Vergessensschutz ohne Verlängerung sind Luma-Fristen. |
| [#11](https://github.com/Levtos/luma/issues/11) | Medien | K | Theater, Pause, Musik und Menü steuern Licht anhand des führenden Mediums. |
| [#12](https://github.com/Levtos/luma/issues/12) | Umschalten und Merken | K | Sitzungswahl und bewusste Titelwahl brauchen Bedienung und Fachdaten in Luma, dazu Kaleido #27. |
| [#13](https://github.com/Levtos/luma/issues/13) | Farben | K | Gerätefähigkeiten kommen aus Prisma. Farbkorrektur, Sperrfarben und Weißersatz bestimmen den Wunsch. |
| [#14](https://github.com/Levtos/luma/issues/14) | Bildberechnung | K | Messflächen, Farbauswahl und Übergänge gehören zur Bildaufbereitung und Lichtausgabe. |
| [#15](https://github.com/Levtos/luma/issues/15) | Ordner und Anlässe | K | Prisma liefert die Anlässe. Reihenfolge, Bildablage, Diashow und Coverersatz gehören zu Luma und Kaleido. |
| [#16](https://github.com/Levtos/luma/issues/16) | Fernsehbild | K | Abrufbedarf, Messbereiche und Rückfall beim zweiten schwarzen Bild brauchen den geschützten Bildweg. |
| [#17](https://github.com/Levtos/luma/issues/17) | Rechnerbild | K | Weitere lokale Bildquelle und Übergabe reiner Farben erfordern einen eigenen Eingang. |
| [#18](https://github.com/Levtos/luma/issues/18) | Nachtweg | K | Hinweg, Rückweg und Nachlauf führen Licht anhand frischer Bewegungen und Tasten. |
| [#19](https://github.com/Levtos/luma/issues/19) | Wecklicht | K | Somnus führt Regie. Luma setzt die Rampe ab dem bestätigten Beginn fort, ohne Helligkeitssperre. |
| [#20](https://github.com/Levtos/luma/issues/20) | Simulation | K | Luma zeichnet bis zu 60 Abende auf und spielt sie ab. Prisma liefert den Rahmen aus #282. |
| [#21](https://github.com/Levtos/luma/issues/21) | Probelauf | K | Luma simuliert Wünsche und kennzeichnet eigene Testaktionen. Eine Prisma-Probe schaltet nie. |
| [#22](https://github.com/Levtos/luma/issues/22) | Übernahme | K | Alte Lichteinstellungen, Fehlerkorrektur und Zuordnung im Zielsystem liegen außerhalb der Prisma-Migration. |
| [#23](https://github.com/Levtos/luma/issues/23) | Beta und Rückweg | K | Freigabe, Wechsel der Gerätehoheit und Rückkehr zu den alten Integrationen sind Betriebsaufgaben des Plugins. |

### Somnus

Zum Stichtag keine offenen Issues. Der UX-Pull-Request ist keine weitere Aufgabe dieser Abfrage. Die Bedarfe zum Wecken und ihrer Gegenprüfung stehen oben unter Prisma #286 und #287.


### Kaleido

| Issue | Bedarf | Weg | Was genügt oder noch fehlt |
|---|---|---|---|
| [#27](https://github.com/Levtos/kaleido/issues/27) | Fachdaten | K | Eigene Tabellen, gemeinsamer Abschluss mit Plugin-Zustand, sparsames Journal und Wechsel des Speicherstands gehören zu Kaleido. Voraussetzung für Luma #12. |

## 11. Kernarbeit, Reihenfolge und Abnahme

### Wo der feste Kern endet

Die [Paketgrenzen](architecture/b25/grenzen.md) bleiben erhalten. Der Kern definiert Anschlüsse und verwaltet Reihenfolge, Zeit, Herkunft, Budget und Zustandswechsel. Die Speicherung verwaltet Zeilen und Quittungen. Die Verwaltung prüft Beschreibungen und bereitet Pläne vor. Die App verbindet Ausführer und Transporte. Eine Erweiterung importiert kein Kernpaket und keine andere Erweiterung. Abhängigkeiten verwenden die geprüften Anschlüsse. Aktuelle interne Programmmodule sind keine öffentliche Python-Bibliothek.

### Arbeitspakete für den späteren Entwurf

Größe als grobe Zahl zusammenhängender, einzeln prüfbarer Änderungen einschließlich Tests und Dokumentation. S entspricht etwa 1–2, M 3–5, L 6–9, XL mindestens 10. Das ist eine Schätzung des Zuschnitts, kein Zeitversprechen. Der erste vollständige Weg durch alle Schichten kommt vor der Breite.

| Folge | Größe | Ergebnis, das sich getrennt prüfen lässt |
|---|---|---|
| 0. Entscheidungen und Nachweise | M | Neues ADR, sprachneutraler Anschluss, Referenzfälle, Bedrohungsgrenzen, Messaufbau und Beleg für durchsetzbare Prozessgrenzen auf dem HA-Ziel. Vor großem Ausbau klären. |
| 1. Verzeichnis und einfachster Weg | L | Formel aus Kapitel 4 vollständig über Maske, Datei, CLI und MCP im Testsystem führen. Versionszeilen, Verwendung, Rechte, Diagnose, Tests, Export und Rückweg. Alle sieben Nachweise zuerst an diesem Fall. |
| 2. Speicherung und Wechsel | L | Rückverweise, begrenzte Vorbereitung, gemeinsame Übernahme, Konflikt- und Wiederanlaufbeleg. Messung gegen #258 und #269. Keine vollständige Kopie im Schreiber für einen lokalen Wechsel. |
| 3. Geordnete Auswertung | XL | Qualitätsfortpflanzung, Ereignisse, Uhr, Fenster, Zustand, Kosten, Wiederholung, Drosselung und getrennte Ergebnisannahme. Alte Auswertung als Vergleich. |
| 4. Python und Paketbasis | XL | Getrennter Ausführer, feste offline nutzbare Umgebungen, Prüfung aller 80 Kandidaten, dokumentierte Messwerte je Ziel, Schutzprüfung und gezielte Abschaltung. |
| 5. Alle Anschlüsse | XL | Übrige Arten in Gruppen für Eingänge, Rechnen, Zeit, Einrichtung, Diagnose und Umzug. Jede Gruppe mit Vorlagen und sieben Nachweisen liefern. |
| 6. Bedienung und Zugang | L | Alle automatisch erzeugten Masken, verständliche Hilfe, Suchwege, Kaleido-Spiegelung, Befehlsparität, Schlüsselwechsel und moderierte Bedienprobe über alle Gruppen. |
| 7. Ablösung der Sonderfälle | XL | Zuerst Rechner und Lichtgruppen, dann Dunkelheit, Flur und Arbeitslicht, danach Medien, Kalender und Schlaf. Vergleich und Rückweg jeweils vor dem nächsten Wechsel. |
| 8. Betriebsnachweis | L plus Beobachtungszeit | Belastung, Fehler, Versionswechsel, Wiederherstellung, Nachweisliste je Issue, sechs Monate Beobachtung nach gesonderter Betriebsfreigabe. |

### Wann das Ziel nachgewiesen ist

**Schnell einsetzbar.** Zehn Durchläufe von der Auswahl einer vorbereiteten Vorlage oder Datei bis zur ersten erklärten Antwort an einem Vertrag. Je fünf mit YAML und Python, davon mindestens die Hälfte ohne technische Hilfsmittel in der App. Zeit für Zuordnung, Beispiele und Bestätigung zählt mit. Keine vorab angelegten Einsätze, kein neues Image, kein Oberflächenbau. Ziel in wenigstens neun Fällen höchstens zehn Minuten, bei einfachen Vorlagen fünf. Jeden Ausreißer einschließlich Wartezeit und Ursache berichten. Entwicklungszeit eines neuen Algorithmus getrennt nennen.

**Größe und Reaktionszeit.** Kleinen Referenzbestand, 1.000 Fassungen mit 500 Verträgen sowie das Doppelte mit identischer lokaler Änderung vergleichen. Ausweisen, wie viele Verträge direkt und über andere betroffen sind. Kleine Änderung bedeutet ein Werkzeug, ein Verbraucher, höchstens zehn Folgewerte und kleine Beispiele. Je 100 Vorgänge messen, 95 von 100 sollen die Ziele der Eingangstabelle erreichen. Listenöffnung bis zur ersten bedienbaren Auswahl, Speichern bis zur Quittung, Vorschau bis zur vollständigen Folgenliste und Wechsel ab Bestätigung messen. Längere Wiederholungen getrennt mit Fortschritt und Abbruch. Bei gleichem betroffenen Ausschnitt darf der Aufwand im Schreiber nicht mit dem ganzen Bestand wachsen. Eine Änderung an allen Nutzern darf entsprechend länger dauern.

**Schutz geht vor Tempo.** Gegen denselben Haushalt ohne laufende Probe vergleichen. Kalter Start, Ereignisschwall, langsame Datenbank, verlorene Verbindung, volles Laufwerk, klemmendes Werkzeug, gleichzeitiger Import und Fristablauf gehören in den Versuch. Schreiberwartezeit, Rückstand, längste Fristverspätung, Prozessspitzen, HA-Reaktionszeiten und tatsächliche Ausfälle offenlegen. Ein verfehltes Zeitziel führt zur Untersuchung. Ein durch Prisma blockiertes HA, unkontrolliertes Speicherwachstum, eine verlorene bestätigte Änderung, eine doppelte Aktion oder ein fälschlich als frisch ausgegebener Wert sperrt die Betriebsfreigabe.

**Langer Betrieb.** Zuerst mindestens sieben Tage Dauerlast und ein beschleunigtes Kalenderjahr mit Zeitwechseln, Lücken und wiederholten Neustarts. Anschließend auf der freigegebenen Version sechs echte Kalendermonate beobachten. Täglich Bereitschaft, Fehler je Ausführer, unerwartete Neustarts, Datenlücken, Speichertrend, Warteschlangen, Fristen, Wiederholungen und Rückwege zusammenfassen. Kein ausuferndes Dauerprotokoll privater Werte. Fehlende Beobachtungszeit ist kein grüner Nachweis.

Ein absichtlich fehlerhafter Testfall mit korrekt isolierter Ausgabe ist ein bestandener Schutztest. Echte Werkzeugfehler, fehlerhafte Eingangsdaten, HA-Ausfälle und Prisma-Fehler getrennt zählen und sichtbar lassen. Jede unerwartete Fehlfunktion im abgenommenen Umfang bricht den Nachweis „fehlerfrei“ für den betroffenen Stand ab. Nach Korrektur beginnt dessen Zeitraum neu. Kernwechsel beginnen einen neuen Versionsnachweis. Ein regulärer Werkzeugwechsel ohne Fehler unterbricht die Beobachtung des Kerns nicht. Sicherheitskorrekturen haben Vorrang vor einer langen Statistik.

## 12. Offene Alltagsfragen an Benni

Die Empfehlungen sind Vorschläge. Sie sind noch nicht entschieden.

### 1. Möchtest du beim Ausprobieren automatisch die letzten 24 Stunden der von dir ausgewählten Werte zum Vergleichen haben?

- **Dafür spricht** der schnelle Vergleich mit einer echten Nacht oder einem typischen Morgen, auch wenn gestern noch niemand an einen Fehler gedacht hat.
- **Dagegen spricht** die zusätzliche Aufzeichnung, aus der sich Gewohnheiten erkennen lassen.
- **Empfehlung.** Zunächst nur erfundene Beispiele. Beim ersten echten Vergleich gezielt anbieten, die ausgewählten Werte ab jetzt für 24 Stunden zu merken. Vorher anzeigen, welche das sind, und jederzeit löschen lassen.

### 2. Möchtest du eine neue Fassung zuerst in einem einzigen Raum ausprobieren, wenn mehrere Räume dieselbe Regel verwenden?

- **Dafür spricht** ein überschaubarer erster Wechsel mit leichtem Rückweg.
- **Dagegen spricht** ein zweiter Schritt für die übrigen Räume. Vorübergehend können zwei Räume verschieden antworten.
- **Empfehlung.** „Zuerst in einem Raum“ als ersten Weg anbieten. „Alle gemeinsam“ nach sichtbarer Auswahl zulassen. Fachlich untrennbare Gruppen bleiben zusammen.

### 3. Möchtest du sofort eine Meldung bekommen, wenn ein Werkzeug einmal ausfällt, oder erst, wenn die Störung anhält?

- **Für sofort spricht** die frühe Warnung, wenn eine wichtige Antwort fehlt.
- **Für später spricht** mehr Ruhe bei einer einzelnen kurzen Störung.
- **Empfehlung.** Jede Lücke sofort am Wert zeigen. Bei zeitkritischen Aufgaben wie dem nächsten Wecken sofort zusätzlich melden, sonst nach drei Fehlschlägen oder fünf Minuten anhaltendem Ausfall, je nachdem, was zuerst eintritt. Pro Ursache einmal melden und die Erholung sichtbar machen.
