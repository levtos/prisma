# Prisma 2.0 – der Werkzeugkasten

## Verständnisprotokoll

### Das baust du

Du kannst Prisma mit einer einzigen Datei eine neue Art von Vertrag beibringen, zum Beispiel einen Tag mit 24 Phasen.

### So fühlt es sich für Benni im Alltag an

Du wählst die Datei aus, prüfst die Vorschau und legst den neuen Vertrag neben dem mit zwölf Phasen an, sodass beide ihre Antwort erklären können.

### Das passiert im Hintergrund

Ein kleiner, gründlich geprüfter Kern hält die vielen Baupläne und Werkzeuge voneinander getrennt, damit ein Fehler nur die betroffenen Werte ausfallen lässt und Prisma ein halbes Jahr fehlerfrei laufen kann.

### Was es NICHT ist

- **Keine Fernbedienung.** Prisma liest Beobachtungen aus Home Assistant und liefert geprüfte Antworten. Prisma verändert nie das Haus. Andere Programme entscheiden selbst, was sie mit einer Antwort tun.
- **Keine zweite App.** Du findest die Baupläne, Werkzeuge und Erklärungen in Prisma. Es gibt genau einen Ort, an dem die Antwort entsteht.
- **Kein überwachter Ordner.** Eine Datei auf deiner Festplatte ist zum Einlesen oder Mitnehmen da. Speichern in Prisma sichert einen Entwurf. Der Entwurf ändert keine Wahrheit.
- **Keine HA-Vorlagen mit Jinja.** Deine Formel darf nur die angegebenen Werte verwenden. So kann Prisma vorher zeigen, wovon das Ergebnis abhängt, und später dieselbe Rechnung wiederholen.
- **Kein Internetzugang für Werkzeuge.** Wetter und Kalender kommen über Home Assistant. So lässt sich auch ohne Netz mit vorhandenen Beobachtungen rechnen.
- **Kein Laden für beliebige Programme.** Die erlaubten Rechenhilfen kommen zusammen mit Prisma. Ein Haushalt genügt, eigene Firmenkonten oder Benutzerverwaltung sind unnötig.

### Annahmen, die von Bennis Bild abweichen könnten

| So ist es vorgesehen | Warum das wichtig ist |
|---|---|
| Du kannst ein Werkzeug wie einen Anspitzer bereitlegen. Ein Bauplan erklärt, wie daraus ein Vertrag entsteht. | Erst der konkrete Vertrag mit zugeordneten Quellen liefert eine Antwort. Für ein unbenutztes Werkzeug oder einen neuen Bauplan siehst du „0 Verträge betroffen“. |
| Ein neuer Vertrag mit 24 Phasen kann neben dem mit zwölf stehen. | So erhalten die bisherigen Leser weiter ihre zwölf bekannten Antworten. Die neue Auswahl ersetzt sie nicht heimlich. |
| Wenn du eine benutzte Fassung wechselst, sind anfangs alle betroffenen Verträge ausgewählt. | Du siehst alle Folgen und kannst einzelne Verträge oder zusammengehörige Gruppen abwählen. |
| Ein KI-Helfer darf bei „Grün“ selbst wechseln und zurückspringen, wenn die Änderung ungeschützt ist. | Bei „Unvollständig beurteilbar“ siehst du in „Wartet auf dich“, was fehlt, und kannst mit einem Klick aktivieren. Auch geschützte Änderungen brauchen deinen Klick. Bei „Fehlgeschlagen“ kann niemand aktivieren, bis der Fehler behoben ist. |
| Unter „Änderungen › Versionen“ stehen der Gesamtstand und die Fassungen einzelner Teile getrennt. | Abschnitt 8.1 des bisherigen UX-Lastenhefts beschreibt hauptsächlich Gesamtstände. Für 2.0 gilt vorrangig der freie Wechsel zwischen allen erhaltenen Fassungen jedes Werkzeugs, Bauplans und Vertrags. Der Gesamtstand bleibt zum Vergleichen da. |
| Ein Rücksprung verändert keine früheren Messungen. | Prisma stellt die gewählte Fassung mit ihrem sicheren Rückweg ein. Fehlt beim Umbau eines gespeicherten Zustands etwas, siehst du das vorher. |
| Die neue Oberfläche kommt als früher Teil von 2.0. | Es gibt dafür kein eigenes Release 1.4.0. Du bedienst Prisma direkt und in Kaleido auf die gleiche Weise. |
| Die zehn Minuten beginnen bei „Datei wählen“. | Die fertige Datei beschreibt den neuen Typ vollständig. Die Zeit zum Erfinden einer neuen Rechnung und zum Einrichten fehlender Quellen ist darin nicht enthalten. |
| Eine richtige Zahl kann inhaltlich falsch sein. | Eine fehlende Zahl fällt sofort auf. Ob ein gültiger Wert inhaltlich stimmt, zeigen Beispiele und Vergleiche. |
| Ein halbes Jahr fehlerfrei ist ein Ziel. | Ein schneller Test kann die Zeit vorspulen. Erst der Betrieb zeigt, ob die App so lange durchhält. |

### Die Grundeigenschaften auf einen Blick

Zeiten und Größen für 2.0 sind Ziele oder Schätzungen. Der spätere Testbericht zeigt die Messungen.

| Deine Frage | Kurze Antwort |
|---|---|
| Wo liegt mein Bauplan? | Nach dem Einlesen und Speichern liegt sein Text in der Datenbank von Prisma, die PostgreSQL heißt. |
| Wo liegt der Python-Text? | Auch er liegt in der Datenbank, und Prisma gibt nur die gewählte Fassung und die erlaubten Werte direkt an einen abgeschotteten Rechenprozess weiter. |
| Wie wird gespeichert? | Jeder Entwurf, jede feste Fassung und jede Verwendung hat eine eigene Zeile mit ihren zusammengehörigen Angaben. |
| Muss Prisma alles laden? | Beim Start lädt Prisma den aktiven Aufbau, bei einer einzelnen Änderung soll es nur die betroffenen Teile prüfen. |
| Was macht „Speichern“? | Dein Entwurf bleibt für später erhalten und die bisherigen Antworten bleiben gleich. |
| Was macht „Auswirkungen zeigen“? | Du siehst, welche Antworten sich ändern und wer sie liest, soweit Prisma das weiß. Bleiben die Art der Antwort und die möglichen Werte gleich, passt sie für alle Leser. Unbekannte Leser in Home Assistant sind dann nur ein Hinweis. |
| Was macht „Aktivieren“? | Prisma prüft noch einmal und übernimmt die ausgewählten Teile zusammen, im Normalfall ohne Neustart. |
| Wie lange dauert es? | Für eine kleine Änderung planen wir unter einer Sekunde zum Speichern, fünf Sekunden für die Vorschau und zwei Sekunden zum Umschalten. |
| Wie schnell ist die App bereit? | Der Werkzeugkasten soll sich in zwei Sekunden öffnen und den App-Start um höchstens fünf Sekunden verlängern. |
| Wie oft wird gerechnet? | Ein Vertrag rechnet bei einer wichtigen Änderung seiner Eingänge oder wenn sein nächster Zeitpunkt kommt. |
| Was passiert bei vielen Messungen? | Prisma kann für eine langsame Rechnung den neuesten Messwert nehmen, wenn der Bauplan das erlaubt, und zählt jeden nötigen Tastendruck weiterhin einzeln. |
| Was passiert bei einem Fehler? | Vor dem Wechsel bleibt die bisherige Fassung aktiv, bei einem späteren Rechenfehler zeigt nur der betroffene Wert „Nicht verfügbar“. |
| Was passiert beim Neustart? | Die letzte vollständig übernommene Auswahl kehrt zurück und abgelaufene Zeiten beginnen nicht von vorn. |
| Was belastet Home Assistant? | Rechnen auf demselben Gerät und viele neue Antworten kosten Kraft, deshalb bremst Prisma zuerst die Proben. |
| Wie groß wird die App? | Allein für die Bibliotheken rechnen wir grob mit 265 MB gepackten Dateien und 0,7 bis 1 GB installiert, zusätzlich zur übrigen App. |
| Was kostet ein Update? | Auch die Rechenhilfen gehören zum App-Paket und können beim Update erneut heruntergeladen werden. |
| Wann kommen neue Bibliotheken? | Neue Hilfen und Sicherheitskorrekturen brauchen ein Release, normalerweise gebündelt und bei erreichbaren Sicherheitslücken früher. |
| Wie groß darf der Kasten werden? | Wir prüfen zunächst 1.000 Fassungen und 500 Verträge und zeigen dir, wenn für mehr der Platz oder die Kraft fehlt. |
| Was bleibt ohne Internet möglich? | Du kannst vorhandene Werte und Beispiele nutzen, fehlende neue Messungen erkennst du als Lücke. |

### Kleines Wörterbuch

| Wort | Einfach erklärt |
|---|---|
| Home Assistant (HA), App, Kern, Release | HA verbindet das Haus. Prisma ist eine App darin. Ihr festes Grundprogramm heißt Kern, eine neu ausgelieferte Fassung Release. |
| Wahrheit, Vertrag, Vertragsbauplan | Eine Wahrheit ist eine geprüfte Antwort. Der Vertrag liefert sie für deine Quellen. Ein Bauplan beschreibt die ganze Vertragsart, aus der du Verträge anlegen kannst. |
| Quelle, Bindung, Eingang, Parameter | Eine Quelle liefert eine Beobachtung. Die Bindung verbindet sie mit einem Eingang. Einen Parameter wie die gewünschte Grenze stellst du selbst ein. |
| Werkzeug, Vorlage, Profil | Ein Werkzeug hilft bei einer Aufgabe. Eine Vorlage füllt Angaben für einen Einsatz vor. Ein Profil merkt sich, wie etwas angeschlossen oder angezeigt wird. |
| Schema, Typ, Einheit | Der Bauplan sagt, welche Felder gebraucht werden und ob etwa eine Zahl in Minuten hineinpasst. |
| YAML, Python, WebAssembly | YAML beschreibt Baupläne als Text, Python beschreibt Rechenschritte, WebAssembly wäre später eine weitere Art, diese auszuführen. |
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
| Erzeuger, Verbraucher, Plugin | Ein Teil liefert eine Antwort, ein anderer benutzt sie. Ein Plugin ergänzt seine eigene App um eine Aufgabe, etwa Licht. |
| Datenbank, Zeile, Transaktion | Die Datenbank bewahrt Einträge auf. Eine Zeile gehört zu einem Eintrag. Eine Transaktion übernimmt alle zusammengehörigen Änderungen oder keine. |
| Schreiber, Quittung, Generation | Eine Stelle ordnet die Änderungen. Die Quittung belegt den Abschluss. Eine laufende Nummer hilft, verspätete Antworten zu erkennen. |
| Eingangsfolge, Flanke, Speicherplatz | Prisma merkt sich die Reihenfolge. Eine Flanke ist ein echter Wechsel. Ein Speicherplatz merkt sich etwa, wann eine Wartezeit angefangen hat. |
| Zeitstempel, UTC, Zeitfenster | Eine Zeitangabe hält den genauen Moment fest. UTC ist eine gemeinsame Uhr ohne Sommerzeit. Ein Zeitfenster hat Anfang und Ende. |
| API, JSON, Prüfsumme | Die API nimmt vereinbarte Anfragen entgegen. JSON ordnet Daten als Text. Die Prüfsumme hilft zu erkennen, ob der Inhalt gleich geblieben ist. |
| Lizenz, Import, Versionskonflikt | Die Lizenz sagt, unter welchen Bedingungen eine Hilfe benutzt und weitergegeben werden darf. Beim Import wird etwas eingelesen. Zwei verlangte Fassungen können sich widersprechen. |
| Betriebssystem, Prozessgrenze, Thread | Das Betriebssystem teilt die Arbeit auf und setzt Grenzen. Ein Thread ist ein einzelner Arbeitsablauf in einem Programm. |
| Testumgebung, Dauerlast, Perzentil | Das ist ein getrennter Ort zum Ausprobieren. Bei Dauerlast gibt es länger viel zu tun. Das 95. Perzentil zeigt, wie lange 95 von 100 Versuchen höchstens brauchen. |
| Wertebereich, Bedeutungsbruch | Der Wertebereich sagt, welche Antworten möglich sind. Ändert sich diese Vereinbarung, kann ein Leser die neuen Antworten falsch verstehen. |
| Probelauf, bereitgestellt, aktiv | Du kannst Folgen prüfen, eine Fassung für später bereitlegen oder sie tatsächlich verwenden. |
| KI-Schlüssel, Notbremse | Der Schlüssel erlaubt einem Helfer bestimmte Aufgaben. Die Notbremse stoppt diesen Zugang sofort oder lässt ihn nur noch etwas vorbereiten. |

**Direkt zu den Fragen**

[Was gibt es schon?](#2-belegter-bestand-und-nötige-änderungen) · [Welche Werkzeuge gibt es?](#3-was-in-den-kasten-gehört) · [Wie lese ich einen Bauplan ein?](#4-eine-datei-dieselbe-aufgabe-in-der-app) · [Wie sieht die Bedienung aus?](#5-so-bedienst-du-die-werkzeuge) · [Was gilt bei Lücken?](#6-was-als-wahrheit-zählt) · [Wie bleibt das Haus geschützt?](#7-schutz-des-hauses-und-befehlszugang)

[Wie ziehen bisherige Verträge um?](#8-bestehende-sonderfälle-herauslösen) · [Welche Rechenhilfen kommen mit?](#9-python-bibliotheken-für-den-haushalt) · [Welche Aufgaben lösen wir damit?](#10-abgleich-mit-den-offenen-aufgaben) · [Wie prüfen wir das?](#11-kernarbeit-reihenfolge-und-abnahme)

## 1. Auftrag und Entscheidungsstand

Stand 20.12.2026 · Lastenheft zur Gegenprüfung · kein Bauauftrag, keine Freigabe. Maßgeblich sind [control #83](https://github.com/Levtos/control/issues/83), [Zielbild](https://github.com/levtos/control/issues/83#issuecomment-7865923690), [Bibliotheksauftrag](https://github.com/levtos/control/issues/83#issuecomment-7865987418), [Vollständigkeit](https://github.com/levtos/control/issues/83#issuecomment-7886418674) und [Grundhaltung](https://github.com/levtos/control/issues/83#issuecomment-7893278370). Spätere Festlegungen gehen den Varianten im ersten Beitrag vor.

**Verbindliche Präzisierung.** Das [Kernbild mit fünf Auflagen](https://github.com/Levtos/prisma/pull/302#issuecomment-7894232723) hat Vorrang. Ergänzend gelten die [technische Gegenprüfung](https://github.com/Levtos/prisma/pull/302#issuecomment-7893821234), die [Klärung zu Auswahl und Befunden](https://github.com/Levtos/prisma/pull/302#issuecomment-7894085105) und die [konsolidierte Auflagenliste einschließlich T11 bis T13](https://github.com/Levtos/prisma/pull/302#issuecomment-7894308779). Die [revidierte Entscheidung zum KI-Zugang samt Nachträgen](https://github.com/Levtos/prisma/pull/302#issuecomment-7894342522) ersetzt die frühere Pflicht zur Einzelbestätigung. Bei Widersprüchen mit dem UX-Lastenheft gilt für 2.0 dieses Dokument.

**Entschieden.** Eine einzige Datei kann Prisma einen vollständigen neuen Vertragstyp geben. YAML und abgeschottetes Python, sprachneutrale Ein- und Ausgabe, App, CLI und schreibender KI-Zugang gehören zusammen. Jede Rechnung bleibt in Prisma erklärbar. Alle Arten erfüllen dieselben sieben Pflichten. HA hat Vorrang. Ein neuer Bauplan oder ein neues Werkzeug mit vorhandenen Fähigkeiten braucht weder App- noch Oberflächen-Release. Der Kern umfasst auch die fest gelieferten Bibliotheken und ihre Sicherheitsupdates. Neue Transporte, neue Ausführer und eine geänderte HA-Schnittstelle bleiben Releasearbeit. Kein Compiler in 2.0.

**Technische Festlegung dieses Entwurfs.** Die folgenden Soll-Regeln, Zahlen, Namen und Pakete konkretisieren den Auftrag für die Gegenprüfung. Sie sind keine weiteren bereits erteilten Freigaben. Kapitel 2 beschreibt den belegten Bestand, Kapitel 10 den Vergleich mit offenen Aufgaben. Die Einordnung einer Aufgabe als möglich ersetzt keinen Nachweis im Haus.

**Reihenfolge.** Bestehende Arbeit an 1.3.0, Luma L0/L1-Vorbereitung und Kaleido K-E behält Vorrang. Nach diesem Lastenheft folgen Claude-Gegenprüfung, Klärung und eigener Design-PR mit erneutem Verständnisprotokoll. Erst nach Review und Go beginnt der Bau gemäß [Arbeitsregeln](https://github.com/Levtos/control/blob/main/docs/workflow/working-rules.md). Dieses Dokument erweitert die Anforderungen an die [neue Oberfläche](ux/lastenheft-prisma-ux.md), ohne eine zweite Bedienwelt einzuführen.

## 2. Belegter Bestand und nötige Änderungen

Basis [Prisma 1.3.0, 670ace5](https://github.com/Levtos/prisma/tree/670ace5961609bf601b22c100703559e3144123e) mit [Überblick](../README.md), [API](api.md), [Verlauf](../CHANGELOG.md), [1.3.0](prisma-1.3.0.md) und [ADR 0001 bis 0036](adr/).

| Heute | Folgerung für 2.0 |
|---|---|
| Vor der objektweisen Speicherung enthielt eine Revision den gesamten Aufbau. Seit [ADR 0035](adr/0035-objektweises-speichern.md) stehen in PostgreSQL einzelne Objekte in `cc_object_*`. Eine Zeile enthält einen Schlüssel und zusammengehörige Daten, etwa eine ganze Feldliste. Vertragswerte, Beobachtungen und Zustände haben ihren eigenen Speicher. | Der eingelesene Bauplan wird ein versioniertes Objekt. Kein Gesamtarchiv pro Klick, keine Zeile pro Buchstabe, Feld oder Rechenschritt. |
| [Laden und Abschluss](../src/core_contracts/persistence.py), [Änderungsauswahl](../src/core_contracts/object_activation.py) und [Zeilenschreiben](../src/core_contracts/object_storage.py) sind verschiedene Arbeiten. Beim Start entsteht der aktuelle Aufbau im Speicher. Ein Vergleich kann trotzdem beide Gesamtstände durchlaufen. | „Eine Zeile geschrieben“ beweist keine schnelle Vorschau. Gelesene, kopierte, geprüfte und geschriebene Objekte sowie Wartezeit des Schreibers getrennt messen. |
| Einfache Objekte haben Vorschau und direktes Speichern mit Versionsschutz. Vorlagen haben Entwürfe mit eigener `draft_version` und Fortsetzung nach [ADR 0029](adr/0029-draft-lifecycle-continuation.md). Bei [Mehrfachänderungen](../src/core_contracts/registry_batch.py) arbeitet die Vorschau heute mit `full`, bindet Akteur und Stand und gilt 15 Minuten. `registry/batch/save` braucht Vorschau und eindeutige Anfrage. | Entwürfe für neue Fassungen folgen dem Vorlagenweg. Bei normalen Quellen bleibt direktes Speichern erhalten. Die gebündelte Aktivierung braucht einen vorbereiteten, begrenzten Änderungsplan. |
| `cc_object_state` zählt den gemeinsamen Stand, `cc_object_change` protokolliert Änderungen mit eigener Aufbewahrung, regulär 30 Tage. Der in API und #83 erwähnte globale Rückweg `registry/rollback` scheitert im Zeilenbetrieb in [authoring](../src/core_contracts/authoring.py) mit `registry_rollback_unavailable`. | **Widerspruch zum alten Bild.** Ein Zähler ist kein gespeichertes Gesamtbild. Rückgängig in 2.0 ist ein neuer, geprüfter Wechsel bestimmter Verweise und Einstellungen. |
| [wiring](../src/core_contracts/wiring.py) verbindet feste Fähigkeiten im Programm. [declarative](../src/core_contracts/declarative.py) wertet bekannte Arten mit Kostenkontrolle und wiederverwendeten Zwischenergebnissen synchron aus. [runtime](../src/core_contracts/runtime.py) verarbeitet betroffene Eingänge, fällige Zeiten und Folgewerte in Reihenfolge, kennt auch Gesamtberechnung und besondere Projektionen. Dauerhaft speichern geht dem Bekanntgeben voraus. | Ein weiterer Dateiname erzeugt heute keine neue Rechenart. Es fehlen eine geladene, geprüfte Beschreibung und ein sicherer Übergang vom geordneten Rechnen zur getrennten Python-Arbeit. |
| [Heutige Modellgrenzen](../src/core_contracts/declarative_models.py) umfassen u. a. 128 Definitionen, 256 Knoten, Tiefe 16, 64 Eingänge und 32 Felder in ihrem jeweiligen Geltungsbereich. | Diese Grenzen schützen heutige Formate. 1.000 gespeicherte Fassungen sind keine 1.000 zugleich geladenen Definitionen. Bestehende Grenzen nie still anheben oder auf alle neuen Objekte übertragen. |

### Neues ADR im Design-PR

**Titelvorschlag „Gespeicherte Erweiterungen und getrennte Ausführung“**. Nächste freie Nummer bei Anlage verwenden. Hier wird kein ADR beschlossen.

- **Anlass und Geltung.** [0003](adr/0003-declarative-platform.md) verbietet gespeicherten Code. Diesen Teil gezielt aufheben. Zulässig sind versionierte, prüfbare Texte in PostgreSQL. Die Registry ist der Datenbestand, kein Ordner. Frei ausführbarer Text in Quellen, Feldern, Parametern, Ansichten und im Hauptprozess bleibt verboten. Die bisherige deklarative Sprache bleibt lesbar.
- **Entscheidung und Folgen.** Getrennte, abschaltbare Ausführung mit festen Bibliotheken, fester Eingabe, Kostenrahmen und Sperre bei fehlendem Schutz. Im Vergleich scheiden beliebige Module im Hauptprozess wegen gemeinsamer Fehlerwirkung und eine zweite App wegen geteilter Wahrheit aus. Formeln allein decken neue Algorithmen nicht ab. Mehrkosten sind Image, Prozessstart, Pflege und neue Prüfpflichten.
- **Benachbarte Entscheidungen.** [0006](adr/0006-instance-parameters.md) trennt Parameter von Beobachtungen. [0030](adr/0030-freshness-templates-evidence.md) regelt den Beleg, [0034](adr/0034-wahrheit-hat-vorfahrt.md) den Vorrang der Wahrheit. Beide gelten auch bei Zeitdruck. Die neue Paketart ergänzt [0026](adr/0026-import-export.md) ausdrücklich um zunächst inaktiven Quelltext. Kein ausführbarer Inhalt im alten Austauschformat.
- **Zugriff.** [0036](adr/0036-mcp-lesezugang.md) und ältere Entwurfsgrenzen aus #106 erlauben keine Aktivierung mit dem Leseschlüssel. #83 verlangt jetzt schreibende KI-Werkzeuge bis zur Aktivierung. Abschaltbare Schreibrechte, getrennte Schlüssel und der automatische Probelauf aus Kapitel 7 ergänzen den Leseweg. Kein stilles Aufwerten bestehender Zugänge.
- **Rückweg.** Ausführer einzeln sperrbar, aktive Verweise und Diagnose bleiben erhalten. Betroffene Ausgaben werden unbekannt. Rückwechsel auf kompatible Fassungen oder vorher geprüfte Bestandsdefinitionen. Ein altes Programm darf unbekannte Daten weder ausführen noch beim Speichern entfernen. Rückkehr über getestete Rückmigration oder passenden Sicherungsstand vor einem Datenbankwechsel.

### Was aus anderen Systemen übernommen wird

| Vorbild und Beleg | Konkrete Übernahme | Bewusste Grenze |
|---|---|---|
| [Open Policy Agent, Bundles](https://www.openpolicyagent.org/docs/management-bundles) | Inhalt, Version und zusammengehörige Regeln als prüfbare Einheit aktivieren. | Kein entferntes Nachladen. |
| [Camunda, Entscheidungstabellen](https://docs.camunda.io/docs/components/modeler/dmn/decision-table-hit-policy/) | Jede Tabelle benennt vorab, ob genau ein, der erste oder mehrere Treffer gelten. | Mehrdeutigkeit ohne Auswahlregel ist ein Fehler. |
| [Home Assistant, Blueprints](https://www.home-assistant.io/docs/blueprint/schema/) | Eingaben, Auswahlhilfen, Namen und Beschreibungen reisen mit der Vorlage. | Der Nutzer sieht Aufgaben und passende Quellen. |
| [Confluent, Schemaentwicklung](https://docs.confluent.io/platform/current/schema-registry/fundamentals/schema-evolution.html) | Gegen alle noch benutzten Fassungen prüfen, auch bei übersprungenen Versionen. | Die nächstältere Fassung allein genügt nicht. |
| [OPC UA, DataValue](https://reference.opcfoundation.org/Core/Part4/v105/docs/7.11) und [Quellzeit](https://reference.opcfoundation.org/Core/Part4/v105/docs/7.11.3) | Wert, Güte und Zeitpunkt der Beobachtung getrennt führen. | Neu rechnen verjüngt keine Messung. |
| [pluggy, Hook-Spezifikationen](https://pluggy.readthedocs.io/en/stable/) | Einen Anschluss beschreiben und jede Umsetzung vor Benutzung dagegen prüfen. | Kein fremder Import in Prisma selbst. |
| [Temporal, Wiederholung](https://docs.temporal.io/workflow-definition) | Reihenfolge, Uhr und verwendete Fassung für dieselbe Folge von Entscheidungen festhalten. | Proben können keine echten Befehle senden. |

## 3. Was in den Kasten gehört

### Drei verschiedene Dinge

| Was du anlegst | Was es kann | Was die Vorschau sagt |
|---|---|---|
| **Werkzeug** | Wie ein Anspitzer liegt es bereit, bis es jemand benutzt. Es kann zum Beispiel eine Zeitspanne teilen. | „0 Verträge betroffen“, solange es niemand verwendet. |
| **Vertragsbauplan** | Eine einzige Datei enthält die ganze Anleitung für eine neue Vertragsart, etwa „Tagesphase mit 24 Abschnitten“. Du kannst sie nach der Prüfung genauso auswählen wie einen eingebauten Vertragstyp. | „0 Verträge betroffen“, solange noch kein Vertrag daraus entsteht. |
| **Vertrag** | Du wählst den Bauplan und die passenden Quellen. Erst jetzt entsteht eine konkrete, erklärte Antwort, die HA und Plugins lesen können. | Die Vorschau zeigt die erste neue Antwort sowie bei einem Wechsel die Unterschiede und alle bekannten Leser. |

Du kannst den bisherigen Vertrag mit zwölf Phasen weiter benutzen und den neuen mit 24 daneben anlegen. Ein weiterer Bauplan mit 36 Phasen ist auf demselben Weg möglich. Die Anzahl ist keine feste Grenze im Programm. Der neue Vertrag erhält eine eigene Identität. Niemand wird automatisch auf ihn umgeleitet.

**Wann sich etwas ändert.** Das bloße Hinzufügen einer Fassung hat keine Wirkung auf vorhandene Antworten. Änderst du die benutzte Werkzeugversion, folgt die Vorschau allen Verwendungen über andere Werkzeuge und Baupläne bis zu den konkreten Verträgen. Wechselst du einen Bauplan, zählt sie seine ausgewählten Verträge. Beim Vertrag zeigt sie dessen Ausgaben, nachfolgende Verträge und Verbraucher. Die erste Aktivierung eines neuen Vertrags erzeugt eine neue Wahrheit. Keine dieser Tätigkeiten schaltet Geräte.

### Welche Werkzeuge ein Bauplan verwenden kann

Du findest sie unter **Einstellungen › Werkzeuge**. Ein fertiger Bauplan bringt seine gesamte Beschreibung in einer YAML- oder Python-Datei mit. Er kann die folgenden Hilfen verwenden oder mitliefern. Du brauchst sie vor dem Einlesen nicht von Hand zusammenzusetzen. Eine Vertragsvorlage ist eine wiederverwendbare Voreinstellung für einen Typ. Der vollständige Bauplan definiert den Typ selbst.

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
| Vertragsvorlage `template` | Dieselbe Frage für weitere Räume anlegen. | Belegt für einen Bauplan Versionen, Einstellungen und Quellenrollen vor. | Fehlende Pflichtrolle verhindert den Wechsel. |
| Geräteprofil `device_profile` | Für eine Steckdose Schalter und Leistung wiederfinden. | Liefert passende Quellrollen und Fähigkeiten für den Tausch. Keine Treiber. | Zwei passende Quellen erfordern eine Wahl. |
| Ausgabeprofil `output_profile` | Einen Wert mit Name, Einheit und Zusatzangaben in HA zeigen. | Am Ausgang, nur unterstützte Sensorarten und stabile Identität. | Unpassende Einheit oder Doppelbelegung abweisen. |
| Abfrage und Ansicht `view` | „Wo fehlen seit gestern Werte?“ speichern. | An Vertrag oder Vorlagenmenge gehefteter Lesefilter mit Spalten. Kein Rückfluss in die Wahrheit. | Treffergrenze anzeigen und fehlende Rechte beachten. |
| Umzugsregel `migration` | Beim Wechsel Stunden in Minuten überführen. | Am Versionswechsel der Vorlage und ihrer Verträge. Nur ausdrücklich genannte Felder. | Zweite Ausführung verändert nichts, Rückweg erhält den alten Wert. |
| Ablauf `state_machine` | Wach, im Übergang oder schlafend unterscheiden. | Endliche Zustände, geordnete Übergänge, definierter Anfang und Rücksetzgrund. | Zwei gleichzeitige Gründe haben klare Reihenfolge. |
| Messreihe `window` | Mittelwert oder Trend der letzten zehn Minuten berechnen. | Begrenzter Zeit- und Stichprobenausschnitt an einem Feld. | Große Lücke verhindert scheinbar volle Abdeckung. |
| Tabelle und Kennlinie `lookup` | Den Anteil einer Leuchte am Messwert abziehen. | Lokale geprüfte Stützpunkte, Trefferart und Zwischenwerte. | Jenseits des Messbereichs keine heimliche Fortsetzung. |
| Gruppenauswertung `aggregate` | Alle, mindestens eine, Anzahl oder Anteil in einer Gruppe ermitteln. | Verarbeitet Mitglieder samt einzelner Güte, Abdeckung und Nenner. Eine Quellenwahl allein genügt dafür nicht. | Leere Gruppe, doppeltes Mitglied und fehlender entscheidender Beleg. |
| Zähler und Summen `accumulator` | Laufzeit, Verbrauch oder Ereignisse über Zeit sammeln. | Dauerhafter Stand mit Einheit, letzter Ereignisnummer und festgelegtem Rücksetzen, etwa am Betriebstag. | Doppelte Meldung und Neustart an der Rücksetzgrenze zählen höchstens einmal. |
| Manuelle Eingabe `manual_input` | Taste, Schalter, Zahl oder Auswahl in Prisma bereitstellen. | Eigener Eingang mit Herkunft, Gültigkeit und Ablauf. Die Taste ist ein einzelnes Ereignis, kein Gerätebefehl. | Abgelaufener Wert und alter Tastendruck nach Neustart. |
| Datenliste `data_list` | Wörter oder Werte über eine eigene Liste pflegen. | Versionierte Einträge, leere Liste, Reihenfolge und Umgang mit gleichen Werten ausdrücklich beschreiben. | Leer, fehlend und doppelt unterscheiden. |
| Einrichtungsprüfung `setup_check` | Zum Beispiel eine fehlende Pflichtquelle finden. | Prüft den geplanten Aufbau und verlinkt auf das betroffene Feld. Fehlende Messwerte gesondert beurteilen. | Ungebundene Rolle gegenüber gebundener, gerade ausgefallener Quelle. |

**Startinhalt.** Für jede Zeile mindestens eine gebrauchsfertige, kopierbare Vorlage mit erfundenen Daten, gutem und schlechtem Fall sowie einer verständlichen Erklärung. Dazu kombinierte Rezepte für Dunkelheit, Kalender, Mehrheitsentscheid, Verbrauch, Taste, Schlaf, Gerätewechsel und Ausfall. Suche auch über Tätigkeiten wie „warten“, „umrechnen“ und „ersetzen“. Varianten teilen denselben Anschluss. Eine andere Formel, Geste, Kennlinie oder Feldgruppe darf kein neuer fest programmierter Menüpunkt sein.

**Vollständigkeitsprüfung.** 22 Werkzeugarten × 7 Nachweise ergeben **154 Kombinationen**. Für den vollständigen Vertragsbauplan kommen dieselben sieben Nachweise hinzu, insgesamt **161**. Der Bauplan ist keine 23. Werkzeugart. Das Paketformat bündelt Inhalte für den Transport.

1. Werkzeug im Bauplan und über eine Vorlage im Vertrag einsetzen. Aus dem Bauplan selbst einen Vertrag mit Testdaten bilden. Eine Ansicht gehört zur Diagnose des Vertrags, eine Migration zu dessen Wechselplan.
2. Version, aufgelöste Eingänge, gewählten Weg, Ergebnis und Ablehnungsgrund nachvollziehen. Bei einer Vorlage ist das Ergebnis der erzeugte Aufbau, bei einer Abfrage die Trefferliste, beim Umzug die Änderungsliste.
3. In der App aus dem Schema anlegen, bearbeiten, probieren und wechseln. Ohne Hilfetexte und passende Maske keine Freigabe.
4. Über CLI **und** MCP finden, lesen, anlegen, ändern, prüfen, aktivieren und zurücknehmen. Gleiche Prüfungen und gleiche Wirkung.
5. Mitgelieferte Beispiele vor dem Wechsel automatisch ausführen. Einen absichtlich falschen Fall sicher abweisen.
6. Zwei Fassungen parallel nutzen, gezielt wechseln und vorwärts wie rückwärts auf jede erhaltene Fassung springen.
7. Bauplan oder Werkzeug exportieren und in einen leeren Testbestand sowie einen mit Namenskonflikt einlesen. Ergebnis und Bedeutung müssen erhalten bleiben.

## 4. Eine Datei, dieselbe Aufgabe in der App

### Was eine einzige Datei mitbringt

Eine Datei definiert einen neuen Typ vollständig. Sie nennt Eingangsrollen mit Güte und Einheiten, veränderbare Einstellungen, mindestens eine Ausgabe mit festem Typ und Wertebereich, Berechnung, Zustand, Auslöser und nächsten Fälligkeitszeitpunkt. Dazu kommen Kennung, Version, benötigte Werkzeuge, Herkunft, deutsche Bedien- und Diagnosetexte in Du-Form sowie ausführbare Prüffälle mit Erwartungen. Zustand und Zeitplan dürfen ausdrücklich leer sein. Jeder Einsatz hat eigene Bindungen und eigenen Zustand. Der Bauplan enthält keine echten Zuordnungen.

### Beispiel für den neuen Vertragstyp mit 24 Phasen

**Erfundene Testdaten, keine Vorgabe für die Tagesplanung.** Hier werden zwei angelieferte Zeitpunkte in 24 gleich lange Abschnitte geteilt. Die Testspanne läuft von Mitternacht bis Mitternacht in UTC. Mit anderen Grenzen ist ein Abschnitt nicht zwingend eine Stunde lang. Der bisherige Typ mit zwölf Phasen bleibt unverändert. Dieses Formatbeispiel beschreibt den geforderten Umfang. Die endgültige Schreibweise folgt im Design.

```yaml
kind: contract_blueprint
id: day_cycle_24
version: 1
interface: 1
origin: local
text:
  name: "Tagesphase mit 24 Abschnitten"
  description: "Du siehst den laufenden Abschnitt und wann er endet."
  help: "Wähle Beginn und Ende des gesamten Zeitraums."
  diagnosis: "Du bist im Abschnitt {phase} von 24. Er endet um {next_change}."
  unavailable: "Prüfe, ob beide Zeiten vorliegen und der Zeitraum jetzt gilt."
inputs:
  start: {type: instant, required: true, quality: valid, label: "Beginn", help: "Wähle den Anfang."}
  end: {type: instant, required: true, quality: valid, label: "Ende", help: "Wähle das Ende."}
settings:
  digits: {type: integer, minimum: 0, maximum: 2, default: 0, label: "Nachkommastellen", help: "Wähle die Genauigkeit der Prozentanzeige."}
outputs:
  phase: {type: integer, minimum: 1, maximum: 24, label: "Abschnitt", help: "Hier siehst du die Nummer."}
  next_change: {type: instant, range: "(now,end]", label: "Nächster Wechsel", help: "Hier siehst du das Ende des Abschnitts."}
  progress: {type: number, unit: "%", minimum: 0, maximum: 100, label: "Fortschritt", help: "Hier siehst du, wie viel Zeit schon vergangen ist."}
requires: {formula: 1}
cost: small
compute:
  missing: {status: unknown, reason: input_unavailable}
  guards:
    - {require: "start < end", otherwise: invalid_value}
    - {require: "start <= now and now < end", otherwise: outside_interval}
  steps:
    fraction: "elapsed(start, now) / elapsed(start, end)"
    phase: "1 + floor(fraction * 24)"
    next_change: "interpolate_time(start, end, phase / 24)"
    progress: "round(fraction * 100, digits)"
  return: [phase, next_change, progress]
state:
  last_phase: {type: integer, minimum: 1, maximum: 24, initial: null, write_on_valid: phase, use: diagnosis, restore: compatible_only, reset: interval_changed}
schedule:
  "on": [input_change, settings_change, start_up]
  next: "next_change"
  before_interval: "start"
  on_missing_or_expired: wait_for_input
  on_invalid: wait_for_input
tests:
  defaults: {start: "2030-01-01T00:00:00Z", end: "2030-01-02T00:00:00Z"}
  cases:
    - case: start
      now: "2030-01-01T00:00:00Z"
      expect: {status: valid, phase: 1, next_change: "2030-01-01T01:00:00Z", progress: 0, last_phase: 1}
    - case: middle
      now: "2030-01-01T12:30:00Z"
      expect: {status: valid, phase: 13, next_change: "2030-01-01T13:00:00Z", progress: 52, last_phase: 13}
    - case: boundary
      now: "2030-01-01T13:00:00Z"
      expect: {status: valid, phase: 14, next_change: "2030-01-01T14:00:00Z", progress: 54, last_phase: 14}
    - case: restart
      restore: {last_phase: 13}
      now: "2030-01-01T13:02:00Z"
      expect: {status: valid, phase: 14, next_change: "2030-01-01T14:00:00Z", progress: 54, last_phase: 14}
    - case: missing
      now: "2030-01-01T12:30:00Z"
      input: {end: null}
      expect: {status: unknown, reason: input_unavailable, next_due: null}
    - case: reversed
      now: "2030-01-01T12:30:00Z"
      input: {end: "2029-12-31T23:00:00Z"}
      expect: {status: unknown, reason: invalid_value, next_due: null}
    - case: finished
      now: "2030-01-02T00:00:00Z"
      expect: {status: unknown, reason: outside_interval, next_due: null}
  sequences:
    - {case: continuity, run: [start, middle, boundary, restart, missing, restart, finished], expect_no_duplicate_due: true}
```

Der Kern liefert die Prüfuhr `now`. Im Beispiellauf um 12:30 Uhr ist Abschnitt 13 aktiv. Um 13 Uhr wird ohne neue Messung Abschnitt 14 fällig. Fortschritt bezieht sich auf den letzten Rechenzeitpunkt. Der gespeicherte Abschnitt erklärt den vorherigen Lauf und ersetzt nie eine fehlende Zeit. Nach einem Neustart zählt die aktuelle Uhr. Die Folgeprobe unterbricht einen Eingang und prüft nach seiner Rückkehr, dass keine Grenze doppelt zählt. Die englischen Gründe im Beispiel sind Diagnosedetails. Der Kern bildet sie auf die bestehenden Status und Fehlergründe ab. Bei geänderten Grenzen wird der alte Merker verworfen. Ein Ende vor dem Beginn liefert einen begründeten Fehler ohne neue Frist.

### Gleicher Anschluss für Datei und Maske

- **YAML.** Genau ein Dokument mit sicheren Grundtypen. Doppelte Schlüssel, fremde Objekttypen, ausführbare Ausdrücke, Ankerketten, entfernte Verweise und Mehrdeutigkeiten ablehnen. Rechnen, Vergleiche, Mengen, Text, Zeit, Auswahltabellen und Zusammensetzung sind feste Operationen. Größe, Tiefe, Wiederholungen und Gesamtkosten schon vor dem Rechnen begrenzen. Die Kurzform, etwa `expr: "start < end"`, wird mit einer eigenen Grammatik in denselben geprüften Operationsbaum übersetzt. Prisma speichert ihn zusammen mit dem Quellstand. Kein Jinja, kein Ausführen beliebigen Textes.
- **Python.** Eine einzelne `.py`-Datei beschreibt den vollständigen Typ im selben Format als abgegrenzten YAML-Kommentar am Anfang und enthält die eigentliche Rechnung im Python-Teil. Der Kern liest nur diesen Kopf als Daten. Quelltext wird weder zur Erkennung noch zur Erstellung der Maske importiert. Nur der getrennte Ausführer prüft und rechnet. Alternativ bündelt ein Paket Bauplan und zugehörigen Text mit Prüfsumme. Kein Installationsskript.
- **Sprachneutral.** [JSON Schema 2020-12](https://json-schema.org/draft/2020-12) in einem veröffentlichten, lokal auflösbaren Teilumfang. Datentypen sind Wahrheitswert, begrenzte ganze Zahl, endliche Zahl, genaue Dezimalzahl als normierter Text, Text, Auswahl, Zeitpunkt mit Bezug, Dauer, Datum, begrenzte Liste und benanntes Objekt. Präzision, Einheit, Rundung, fehlend gegenüber leer und erlaubte Felder eindeutig beschreiben. Gleiche Beispiele müssen in allen Ausführern dasselbe Ergebnis innerhalb erklärter Toleranz liefern.
- **Aufruf.** Der Kern gibt nur erlaubte Werte, Status, Belegzeiten, eindeutige Eingangsfolge, Parameter, Auswertungszeit, Zeitzone, vereinbarte Zustandskopie und exakte Versionsliste weiter. Zurück kommen Kandidaten für die benannten Ausgaben, gegebenenfalls für Zustand und nächste Fälligkeit, oder ein begrenzter Fehlergrund mit verwendeten Eingängen. Der Kern prüft Typ, Größe, Herkunft und Güte selbst. Bei undurchsichtiger Rechnung gelten alle übergebenen Werte als mögliche Beiträge. Keine vom Werkzeug erfundene Frische, Zustandsänderung oder Berechtigung.
- **Erweiterbarkeit.** Derselbe Vertrag verweist auf die fachliche Kennung und Fassung. Ein künftiger WebAssembly-Ausführer muss dieselben Ein- und Ausgaben sowie Prüfbeispiele beherrschen. Bestehende Python-Werkzeuge laufen weiter. Das Ausführen eines Python-Algorithmus in einer anderen Sprache erfordert eine passende Umsetzung, keine automatische Übersetzung. Keine Anpassung bestehender Verträge oder Werkzeugdateien für das Hinzufügen des Ausführers.
- **Zusammenbau.** Abhängigkeiten vor dem Aktivieren auf feste Fassungen und Inhaltsprüfsummen auflösen. Unbekannte Pflichtmerkmale, Schleifen, doppelte Ziele und widersprüchliche Einheiten sperren. Rückbezüge sind nur über einen erklärten vorherigen Zustand möglich. Ein Werkzeug darf keine beliebigen anderen Werkzeuge nachladen.

**Zeit und Zustand bleiben unter Kontrolle des Kerns.** Der Kern übernimmt nur deklarierte Speicherfelder und zulässige Zeitpunkte. Eine schon fällige Zeit darf keine Endlosschleife erzeugen. Das Ergebnis enthält je Ausgabe Wert, Güte, Grund und Belege. Textbausteine verwenden ausschließlich die benannten Felder. Bei fehlender Diagnose, fehlender Maske oder unvollständigen Tests ist der Typ noch nicht einsatzbereit.

### Vom Einlesen bis zur ersten Antwort

| Schritt | Was du siehst | Was Prisma macht |
|---|---|---|
| 1. Anlegen | „Datei wählen“, „Vorlage verwenden“ oder „Selbst zusammenstellen“. | Baut dieselbe Beschreibung aus Datei, Maske, CLI oder MCP. Kein Ausführen beim Einlesen. |
| 2. Speichern | „Dein Entwurf ist gespeichert. Die bisherigen Antworten bleiben gleich.“ | Eigene Entwurfszeile mit Ausgangsversion und Bearbeitungszähler. Unfertige Arbeit bleibt erhalten. Kein Überschreiben paralleler Änderungen. |
| 3. Prüfen | Beispiele mit erwarteter und erhaltener Antwort. | Prüft Form, Rollen, Rechte, Abhängigkeiten und Grenzen, führt alle Tests isoliert aus. Pflicht sind Normalfall, Grenze und Fehler, bei Zustand zusätzlich Reihenfolge, Frist, Neustart und Lücke. |
| 4. Ausprobieren | „Was wäre, wenn es 13 Uhr wäre?“ | Nur eine Kopie mit eigener Uhr rechnet. Du kannst Zeit, Werte und Ausfälle durchspielen. Keine echten Zustände, Fristen, Zähler oder Meldungen ändern sich. |
| 5. Auswirkungen zeigen | „0 Verträge betroffen“ für den neuen Bauplan allein. | Zeigt die gesamte Kette aus Werkzeugen, Bauplänen, Verträgen und Lesern sowie einen Vergleich mit jetzt und dem vorhandenen Verlauf. |
| 6. Typ aktivieren | „Du kannst jetzt einen Vertrag mit 24 Abschnitten anlegen.“ | Stellt die geprüfte Fassung wie einen eingebauten Vertragstyp in der Auswahl bereit. Der Vertrag mit zwölf Phasen bleibt erhalten. |
| 7. Vertrag anlegen | „Wähle Beginn und Ende.“ | Ordnet nur passende vorhandene Quellen zu. Eine nicht zugeordnete Pflichtrolle sperrt den Vertrag. Eine zugeordnete, ausgefallene Quelle wird als Ausfall erklärt. |
| 8. Vertrag aktivieren | „Du legst einen neuen Vertrag an. Der bisherige bleibt gleich.“ | Führt den Probelauf für den konkreten Einsatz aus und übernimmt ihn bei Freigabe. Bauplan und erster Einsatz können auch zusammen geprüft und übernommen werden. |
| 9. Nachsehen | „Du bist im Abschnitt 13 von 24. Er endet um 13 Uhr.“ | „Warum?“ zeigt verwendete Fassung, Eingänge, Rechenweg, Zustand und nächste Prüfung. |
| 10. Wechseln oder mitnehmen | „Andere Version verwenden“, „Zurücknehmen“ und „Als Datei sichern“. | Prüft den konkreten Wechsel einschließlich Rückweg. Ein Export lässt sich mit anderen Zuordnungen erneut einlesen. |

### Auswirkungen zeigen

**Ein Knopf, ein Probelauf.** Im Editor stehen „Speichern“, „Auswirkungen zeigen“ und „Aktivieren“ zusammen. Die Vorschau verändert weder Entwurf noch aktive Daten. Auch ohne gespeicherten Entwurf funktioniert sie. Derselbe vollständige Probelauf ist über CLI und MCP jederzeit als `--dry-run` abrufbar. Kapitel 7 beschreibt, wann der Helfer danach selbst wechseln darf.

1. Alle direkten und indirekten Verwendungen auflösen. Jedes Werkzeug, jeden Bauplan und jeden Vertrag einmal zählen, die einzelnen Wege aufklappbar lassen. Ein bloßes Hinzufügen und das Umstellen der Nutzer getrennt zeigen. Bei einem Wechsel sind **alle betroffenen Verträge vorausgewählt**. Abwählen ist möglich, untrennbare Mengen nur zusammen. Jede andere Auswahl erzeugt eine neue Vorschau.
2. Aktive und vorgeschlagene Fassung mit denselben jetzigen Eingängen und demselben Zeitpunkt prüfen. Bei unbenutzten Objekten gibt es keine Live-Bindung. Dann die mitgelieferten Beispiele durchspielen und ausdrücklich „0 Verträge betroffen“ ausweisen. Bei einem neuen Vertrag „Bisher keine Antwort“ zeigen. Keine erfundenen vorherigen Werte.
3. Über den vorhandenen Verlauf, zum Beispiel die letzten 24 Stunden, dieselben Beobachtungen in derselben Reihenfolge mit beiden Fassungen wiederholen. Werte, Ausgaben, Qualität, Gründe, Zustandswechsel, Fristen und fehlende Zeiträume nebeneinander zeigen. Hinzugefügte, umbenannte oder entfernte Felder, veränderte Einheiten, Wertebereiche, Last und konkrete Zustandsfolgen hervorheben. Ein Vergleich allein des aktuellen Wertes reicht nicht.
4. **Jede Ausgabe hat einen festen Typ und Wertebereich.** Der Bauplan nennt mögliche Auswahlwerte, Grenzen, Einheit, Umgang mit leeren Werten und Bedeutung. Kaleido-Plugins melden über das SDK, welche Verträge und Felder sie lesen und welche Typen und Werte sie verstehen. HA-Sensoren melden dies über ihr Ausgabeprofil. Die Meldung nennt auch die Fassung des Lesers und die dazugehörige Vertragsversion. Prisma kennt heute diese Erwartungen noch nicht vollständig.
5. **Der Wertebereich einer Ausgabe ist das Versprechen an alle Leser.** Bleiben Typ und Wertebereich gleich, ist der Wechsel für jeden Leser verträglich, auch für unbekannte Leser hinter einem HA-Sensor. Die Vorschau zeigt bekannte Leser, HA-Sensoren und den Hinweis auf mögliche weitere Leser. Die fehlende Liste einzelner HA-Automationen ändert die Prüfstufe nicht. Davon getrennt gilt eine fehlende oder veraltete Erwartungsmeldung eines **bekannten Plugins** als „Unvollständig beurteilbar“.
6. **Jede Änderung von Typ oder Wertebereich einer bestehenden Ausgabe ist ein geschützter Bedeutungsbruch**, auch bei Erweiterung und vollständigem Umzug. Jetzt vergleicht die Vorschau den gesamten neuen Bereich mit den gemeldeten Erwartungen und benennt die Unsicherheit für unbekannte Leser. Beispiel „Luma liest diesen Vertrag und kennt den Wert `late_dusk` nicht.“ Die App zeigt „Späte Dämmerung“, auch wenn der Wert heute noch nicht aufgetreten ist. Ein nachweislich inkompatibler Leser braucht einen geprüften Umstieg oder bleibt am bisherigen Vertrag. Der sichere Standard ist ein neuer Vertrag daneben. Änderungen an Lesererwartungen zwischen Prüfung und Wechsel machen den Plan ungültig.

**Wiederholung aus vorhandenen Daten.** Der [vorhandene Verlauf](../src/core_contracts/retention.py) ist die Quelle. `raw_days` reicht von 1 bis 3.650 Tagen. Die vorhandene Einstellung bleibt maßgeblich. Keine zweite Rohaufzeichnung und keine Änderung der Aufbewahrung für eine Probe. Nur fehlende Zusatzangaben wie Anfangszustand je Speicherplatz, Ereignisfolge, Versionsbezüge und Zeitkontext ergänzen, soweit belegbar. Fehlen sie rückwirkend, den betroffenen Bereich als Lücke markieren. Zusammenfassungen sind keine einzelnen Ereignisse. Fehlen für einen benutzten Vertrag Teile des Verlaufs, der Anfangszustand oder erst seit 2.0 erfasste Zusatzangaben, zeigt Prisma den noch möglichen Vergleich und nennt die betroffenen Zeiten und fehlenden Angaben. Das Ergebnis ist „Unvollständig beurteilbar“. Die KI stellt nur bereit. Benni kann nach sichtbarer Begründung in „Wartet auf dich“ mit einem Klick aktivieren. Ein festgestellter Fehler hat immer Vorrang. Beabsichtigte Abweichungen begründen. Die gesonderte Gleichheitsprüfung zur Ablösung fester Zweige in Kapitel 8 braucht weiterhin echte Vergleichsfälle.

### Versionen und Rückweg

- **Getrennte Zählung.** „Konfiguration 30, 31, 32“ nennt den gemeinsamen Stand. Daneben haben Werkzeug, Bauplan und Vertrag je eine eigene Folge `v1`, `v2`, `v3`. Jede inhaltliche Änderung erzeugt eine neue unveränderliche Version. Der bearbeitbare Entwurf ist davon getrennt. Ein Vertrag zeigt seine eigene Version, den benutzten Bauplan und alle aufgelösten Werkzeugversionen. Eine bloße Auswahl einer erhaltenen Fassung überschreibt sie nicht. Die Auswahl wird als neuer Wechsel protokolliert.
- **Freie Wahl.** Neue Version importieren, Auswirkungen zeigen, aktivieren. Von v3 auf v1 und anschließend auf v2 springen ist per Klick oder Befehl möglich. Nur die gewählten Einsätze ändern sich. Die abgewählte v3 bleibt als unveränderliche Fassung erhalten. Ein daraus erzeugter Entwurf steht zur weiteren Bearbeitung bereit. Aus einer Änderung daran entsteht die nächste freie Nummer. Gleiche Kennung und Version mit anderem Inhalt sind ein Konflikt. Derselbe Inhalt unter derselben Version kann gefahrlos erneut eingelesen werden.
- **Alle Versionen bleiben erhalten, bis Benni sie ausdrücklich löscht.** Es gibt keine automatische 30-Tage-Löschung für Versionen oder ihre benötigten Rückwege. Aufbewahrungsfristen für Probedaten, bestehenden Rohverlauf und Betriebsprotokolle sind davon getrennt. Bei knappem Platz warnen und entbehrliche Probedaten nach ihrer Frist entfernen. Keine automatische Entfernung alter Fassungen. Die KI löscht keine Fassung. Vor dem Löschen alle Verweise und verlorenen Rückwege zeigen. Eine benutzte Fassung erst nach vollständiger sicherer Umstellung ihrer Nutzer entfernen.
- **Zustand.** Gegen alle verwendeten Vorgänger prüfen. Umzüge halten alte Einstellungen, Speicherform und nötige Rückabbildung fest. Der Rücksprung verwendet den festgehaltenen Rückweg auf dem heutigen Zustand. Keine Rückrechnung aus gerundeten Ergebnissen und kein Zurückdrehen der Uhr. Fehlt der Rückweg, die Lücke und betroffenen Plätze vor dem Wechsel zeigen. Der normale Rücksprung bleibt gesperrt. Eine ausdrücklich gewählte Neueinrichtung mit erklärtem Zustandsverlust ist ein eigener geschützter Vorgang. Vergangene Antworten bleiben unverändert.
- **Export und Import.** Bauplan, Werkzeugtexte, genaue Versionen, Abhängigkeiten, Beispiele, Hilfen und Umzugsbeschreibungen mitnehmen. Echte Bindungen, Beobachtungen, Protokolle, Schlüssel, persönliche Zustände und Binärdaten bleiben draußen. Vor Weitergabe auch Quelltext und Beispiele prüfen. Herkunft „lokal“ oder „eingelesen von …“ und Prüfsumme genügen zur Zuordnung. Sie garantieren kein Vertrauen. Bei widersprüchlichem Inhalt stoppen. Auf einer zweiten Installation dasselbe Paket einlesen, andere Quellen zuordnen und mit denselben Tests prüfen. Keine automatische Aktivierung.

### Was beim Umschalten wirklich passiert

1. Der Kern verwaltet pro Entwurf, unveränderlicher Fassung, konkretem Einsatz, gespeicherter Probe und Wechselbeleg eigene Datensätze. PostgreSQL hält den vollständigen YAML- oder Python-Text der Fassung. Der Einsatz bindet Vertrag, Anschluss, Fassung und Parameter. Rückverweise finden alle Nutzer. Programmtext und unbenutzte Bibliotheken werden beim Öffnen einer Liste nicht geladen.
2. Die Vorbereitung läuft außerhalb des einzigen geordneten Schreibers. Sie nimmt einen konsistenten Ausschnitt, bildet die abhängigen Verträge, prüft die Beispiele und baut einen begrenzten Plan. In der Vorschau stehen Inhalt, Ausgangsrevision, Objektversionen, aufgelöste Abhängigkeiten, Auswahl und Auswirkungen auf konkrete Speicherplätze. Auch „keine“ ist eine bestätigte Menge.
3. Der Plan gehört 15 Minuten lang zum selben Zugang. Beim Abschluss prüft der Schreiber Berechtigung, aktuelle Schutzmarkierungen, Lesererwartungen, Plan, erwarteten Stand und alle tatsächlichen Folgen nochmals. Schon ein anderer betroffener Speicherplatz bei gleicher Anzahl führt zu `activation_effects_conflict` und neuer Vorschau. Bewegliche Zähler und laufende Messwerte allein sind keine Änderung der Struktur. Neueste Messung für die erste Auswertung verwenden. Bei geänderter Basis erneut prüfen, nie still neu bestätigen.
4. Eine Datenbanktransaktion schreibt die betroffenen Zeilen, Zeit- und Zustandsfolgen, Rückweg, neue gemeinsame Revision, Änderungsprotokoll, gegebenenfalls KI-Zähler und Quittung. Erst danach wird der neue Aufbau als Einheit sichtbar. Keine Mischung zweier Fassungen in einem Durchlauf. Alte Antworten zur alten Generation verwerfen. Ein ausstehendes neues Ergebnis bleibt erkennbar ausstehend.
5. Abbruch vor dem Abschluss lässt die alte Auswahl stehen. Bei verlorenem Antwortpaket die Quittung über `request_id` nachsehen. Dieselbe Anfrage mit gleichem Inhalt liefert denselben Beleg, anderer Inhalt unter derselben Nummer wird abgewiesen. Nach Absturz zwischen Abschluss und Anzeige aus dem dauerhaften Stand aufbauen. Keine doppelte Taste oder Emission. Der gemeinsame Stand wird pro erfolgreichem Wechsel genau einmal erhöht.

## 5. So bedienst du die Werkzeuge

### Ein gemeinsamer Einstieg in Prisma und Kaleido

Das [UX-Lastenheft](ux/lastenheft-prisma-ux.md) einschließlich #250, #294, #295 und #151 gehört in ein eigenes frühes Paket von 2.0. Es liefert Navigation, mobile Ansicht, Erscheinungsbild und Grundbausteine vor den endgültigen Werkzeugseiten. Kein eigenes UX-Release 1.4.0. Der erste Nachweis in Paket 1 darf mit einer schlichten Übergangsmaske beginnen. Aufbauend auf [Kaleido #16](https://github.com/Levtos/kaleido/issues/16) und UX §11 erzeugt ein gemeinsamer Formularbaustein aus dem Kaleido UI Kit die Masken beider Einstiege. Beide lesen dieselbe Version, zeigen dieselben Folgen und verwenden dieselben Rechte.

| Bildschirm | Was du tust | Was du direkt erkennst |
|---|---|---|
| Einstellungen › Werkzeuge | Suche „Tagesphase“ oder wähle „Datei wählen“. | Baupläne, Hilfen und Beispiele mit einem Satz, einer Beispielantwort und der Zahl der Verwendungen. |
| Editor | Öffne „Tagesphase mit 24 Abschnitten“. Speichere den Entwurf oder wähle „Auswirkungen zeigen“. | „Der bisherige Vertrag mit zwölf Abschnitten bleibt erhalten.“ Du kannst vor dem Aktivieren die Antworten ausprobieren. |
| Automatische Eingabemaske | Wähle Beginn, Ende und Genauigkeit. Stelle für die Probe 12:30 Uhr ein. | „Du bist im Abschnitt 13 von 24.“ Eine weitere Probe zeigt dir den nächsten Wechsel um 13 Uhr. |
| Auswirkungen zeigen | Vergleiche „Jetzt“ und „Bisheriger Verlauf“ und prüfe die Leser. | Bei einer neuen Vertragsart „0 Verträge betroffen“, bei einem Wechsel die ganze Kette mit Auswahl und verständlichen Warnungen. |
| Vertrag › Warum? | Öffne die Erklärung der ersten Antwort. | Die tatsächlich verwendeten Zeiten, der nächste Wechsel und die Fassungen von Vertrag, Bauplan und Werkzeugen. |
| Änderungen › Versionen | Wähle „Gesamtstände“ zum Vergleichen oder „Werkzeuge“, „Baupläne“ und „Verträge“ zum Wechseln. | Aktive Fassung, alle erhaltenen Versionen, Unterschiede und „Zu dieser Version wechseln“. Vor jedem Wechsel kommt die Vorschau. |
| Wartet auf dich | Öffne den Vorgang und lies, was geschützt ist, was fehlt oder was fehlgeschlagen ist. | Du siehst Absender, Auswirkungen und Grund. Bei „Unvollständig beurteilbar“ oder einer grünen geschützten Änderung kannst du mit einem Klick aktivieren. Bei „Fehlgeschlagen“ führt dich der Hinweis zum Fehler. Aktivieren ist gesperrt. |
| Änderungen › KI-Aktivierungen | Öffne „durch KI-Zugang“ und dann „Zurücknehmen“. | Schlüsselname, Zeitpunkt, Begründung, betroffene Verträge und geprüfter Rückweg. |
| Einstellungen › Zugänge | Wähle den Schlüssel und seine Notbremse. | „Sofort sperren“ und „Nur bereitstellen“ wirken auch auf noch offene Aufträge. |

**Ausprobieren ohne Fachwissen.** Beschriftete Wenn-dann-Zeilen, Auswahlhilfen, Tabellen und eine Vorschau in ganzen Sätzen erklären den Ablauf. Beispiel „Wenn es 13 Uhr wird, beginnt Abschnitt 14.“ Du kannst Eingänge, Einstellungen, Schritte und Tests ändern, ein Werkzeug ersetzen oder eine Datei für ein neues Rechenverfahren einlesen. Ein eigener Python-Algorithmus bleibt ein benannter Schritt mit Ein- und Ausgaben. Die App bewahrt seinen Text auch bei Änderungen anderer Felder. Für die Benutzung brauchst du weder Programmtext noch Terminal.

**Hilfe am richtigen Ort.** „Das Ende liegt vor dem Beginn, wähle eine spätere Zeit.“ Der Satz bleibt beim Feld und führt dorthin. „Deine Quelle liefert gerade keine Zeit, probiere ein Beispiel aus.“ Deine Eingaben bleiben erhalten. Bei einem Konflikt nur die abweichenden Entscheidungen zeigen.

**Automatische Maske.** Zahl ergibt Zahlenfeld mit Einheit und Bereich, Wahrheitswert eine ausdrückliche Ja/Nein-Wahl, Auswahl eine beschriftete Liste, Zeitraum eine Dauer, Datum eine lokale Auswahl, Quelle eine nach Fähigkeit gefilterte Suche. Gruppen, wiederholbare Zeilen, optionale Angaben, abhängige Felder, Reihenfolge und verständliche Vorschläge stammen aus dem Schema. Die Vorauswahl der Nutzer ist noch keine Freigabe. Auch Leerzustand, Laden, gesperrter Zugriff, fehlende Verbindung und „noch keine Messung“ haben einen nächsten Schritt. Ein unbekannter Feldtyp erzeugt eine erklärbare Sperre.

**Bedienprobe.** Zehnjährige Testperson ohne Vorwissen oder gleichwertiger moderierter Browser-Test aus Sicht eines zehnjährigen Menschen mit synthetischen Daten. Ohne Vorsagen finden, in eigenen Worten erklären, einen Phasenwechsel testen, eine fehlende Quelle korrigieren, die beiden Verträge unterscheiden und den Wechsel zurücknehmen. Getrennt nachweisen, dass die Person Probe und echten Wechsel unterscheiden kann. Wo jemand raten muss, Text und Weg nacharbeiten. Keine echten Hausdaten im Test.

**Gleiche Oberfläche überall.** Direkt in Prisma und vollständig in Kaleido gespiegelt, samt Rückweg, Dialogen und Rechten. Kein bloßer Link. Bei fehlender Spiegelung bleibt der direkte Zugang. 360 und 768 Pixel sowie 1280 × 720 prüfen. Unter 901 Pixeln kompaktes Menü, mindestens 44 Pixel große Bedienziele, kein seitliches Seitenscrollen. Poppy One und Graphit, hell, dunkel und System, reduzierte Bewegung, Tastatur, sichtbarer Fokus, Vorlesen und Bedeutung ohne Farbe. Eine Hauptaktion pro Schritt. Auch im Expertenbereich keine Rohdaten, internen Kennungen oder Programmtexte. Das externe Dateiformat und die Befehle bleiben der Fachweg.

**Bewusst später.** Ein grafischer Editor mit Kästchen und Pfeilen kommt in den Backlog. Node-RED gehört nicht zu 2.0. Verwaltungs-API und Schema werden stabil versioniert und mit Beispielen, Fehlern, Berechtigungen und Kompatibilitätsangaben dokumentiert. Ein späterer externer Editor kann damit lesen, Entwürfe anlegen und prüfen. Er hat denselben Prüfweg wie CLI und MCP. Außerhalb von Prisma berechnete Logik ist keine Prisma-Wahrheit.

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
- Beispiel der ersten Ebene. „Du bist im Abschnitt 13 von 24, weil seit dem Beginn zwölf ganze Abschnitte vergangen sind.“ Darunter „Wann wechselt der Abschnitt?“, „Welcher Bauplan?“ und „Was fehlte?“. Bei einem Fehler „Die Rechnung wurde gestoppt, prüfe die Eingaben.“ Vollständige fachliche Werte nur im dafür berechtigten lokalen Detail, sensible Teile geschützt. Externe Protokolle enthalten keine privaten Rohwerte. Für jeden aktuellen Wert bleibt die letzte Herleitung verfügbar. Alte Läufe haben eine sichtbare Aufbewahrungsfrist. Probe und echter Betrieb sind getrennt markiert.
- Ein Werkzeug darf keine Quelle erfinden, manuelle Herkunft unterstellen oder eine fehlende Messung durch die aktuelle Uhrzeit ersetzen. Der Kern setzt Herkunft und Qualität aus den Belegen zusammen. Problemregeln teilen einen stabilen Schlüssel je Ursache, kennen Beginn, Ende und Wiederkehr. Ihre eigene Meldung darf sie nicht erneut auslösen.
- Jede Lücke ist sofort am Wert sichtbar. Ein Befund nennt Beginn, Ende und Ursache. Wann er als Störung gilt, ist je Problemregel einstellbar. Standard sind drei aufeinanderfolgende Fehlschläge oder fünf Minuten ununterbrochener Ausfall, je nachdem, was zuerst eintritt. Eine belegte Erholung beendet den Befund und die Serie. Ein Neustart beginnt die Frist nicht neu. Über eine Benachrichtigung entscheiden HA oder Kaleido.

### Was über einen Wechsel oder Neustart hinweg gilt

Ein Speicherplatz gehört zu Vertrag, Einsatz, benanntem Schritt und gegebenenfalls Mitglied. Er trägt seine Bedeutung, Zustandsfassung, ursprüngliche Belegzeit, Beginn, absolute Frist und Generation. Beobachtung, Beurteilung und Erinnerung sind drei getrennte Dinge. Der Kern entscheidet pro Platz, nie pauschal für den ganzen Raum.

| Fall | Behalten, neu bewerten oder zurücksetzen |
|---|---|
| Nur Beschreibung oder unveränderte Wirkung | Beleg, Ausgangslage, Beginn, laufende Übergangszeit und absolute Frist bleiben gleich. Keine neue Flanke oder Zählung. |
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
2. **Prozess tatsächlich isolieren.** Eigene unprivilegierte Identität, keine zusätzlichen Rechte, leere bereinigte Umgebung, alle geerbten Verbindungen geschlossen, nur begrenzte Ein- und Ausgabe über eigene Kanäle. Kein Netzwerk einschließlich lokaler Dienste, kein HA, keine Datenbank, kein Gerätezutritt, keine App-Ordner, Schlüssel oder fremden Prozessdaten. Nur lesbare benötigte Laufzeitdateien, begrenzter flüchtiger Arbeitsbereich, kein eigener dauerhafter Zustand. Vorgewärmte Arbeiter laden die zu ihrem Profil gehörenden geprüften Bibliotheken einmal. Für jeden Auftrag gilt ein sauberer Anfangszustand.
3. **Schutz im Zielsystem belegen.** [HA-App-Konfiguration](https://developers.home-assistant.io/docs/apps/configuration/) und AppArmor beibehalten. Dateizugriff durch [Landlock](https://docs.kernel.org/userspace-api/landlock.html) oder nachweislich gleichwertige Isolierung begrenzen, Systemaufrufe und Prozessstart durch [seccomp](https://docs.kernel.org/userspace-api/seccomp_filter.html) ergänzend beschränken. Kein einzelner Filter und keine Python-Importliste reichen allein. Keine Abschwächung des HA-Schutzes. Falls das auf einem Host nicht durchsetzbar ist, Python dort gesperrt mit verständlicher Diagnose. YAML und übrige Verträge arbeiten weiter. Ohne funktionierenden Nachweis für das freigegebene Ziel ist 2.0 unvollständig.
4. **Ressourcen durchsetzen.** Externer Wächter für verstrichene Zeit, Rechenzeit, gesamten Arbeitsspeicher, Anzahl der Prozesse und Threads, Datenmenge und Arbeitsdateien. [Prozessgrenzen](https://docs.python.org/3.14/library/resource.html) und [Gruppenlimits](https://docs.docker.com/engine/containers/resource_constraints/) nach tatsächlicher Verfügbarkeit prüfen. Virtueller Adressraum allein belegt keine RAM-Grenze. Eine einzelne Rechnung darf niemals die ganze App durch Speichermangel beenden. Ganze Arbeitsgruppe bei Überschreitung beenden, aufräumen und die betroffene Ausgabe erklären.
5. **Last steuern.** Zunächst ein aktiver Python-Auftrag je Prisma-Installation, ein Rechenthread. Startwerte für Versuche mit kleinen Aufgaben sind 1 Sekunde Rechenzeit, 3 Sekunden Gesamtzeit, 128 MiB je Prozess und 256 KiB Antwort. Für große Rechnungen getrennt vorab getestete Klasse mit höherem Budget und seltenerem Takt, etwa 512 MiB und 10 Sekunden Gesamtzeit. Nur bei belegter Reserve zulassen. Das Werkzeug selbst kann diese Werte nicht erhöhen. Profilaufbau und warme Rechnung getrennt messen. Die tatsächlich verstrichene Gesamtzeit einschließlich Warten und eines nötigen Kaltstarts bleibt begrenzt. Keine Reserven aus unbekannten Messwerten erfinden.
6. **Nachweis im Betrieb.** Beim Start und nach Imagewechsel die Grenzen mit harmlosen Gegenproben auf fehlenden Zugriff, Zeitstopp, Speicherstopp und Aufräumen belegen. Fällt ein Schutz aus, keine neue Python-Arbeit starten. Begrenztes Rechnen ist kein Beweis, dass beliebiger Python-Text immer dieselbe Zahl liefert. Systemuhr, Zufall und wechselnde externe Daten gehören nicht in die Rechnung. Gleiche Eingabe mehrfach mit gleicher Umgebung prüfen, unerklärte Unterschiede sperren.

### Warme Arbeiter und wiederverwendeter Schutz

**Gemeinsame Grundlage mit [Kaleido #12](https://github.com/Levtos/kaleido/issues/12).** In [Beta 5](https://github.com/Levtos/kaleido/releases/tag/v0.1.0-beta.5) sind Prozessgrenzen, Überwachung der Antwortkanäle, unabhängiger Wächter, Ressourcenmessung und gezielter Wiederanlauf enthalten. Diese Bausteine einmal als gemeinsam gepflegte, versionierte Schicht nutzen und in beide Apps fest einbauen. Jede Installation betreibt ihre eigenen Prozesse. Prisma benötigt zum Rechnen keinen laufenden Kaleido-Dienst. Prisma ergänzt die engere Abschottung für eingelesenen Text, saubere Aufrufzustände und Bibliotheksprofile. Die vorhandenen synthetischen Versuche mit 0, 1, 13 und 30 Modulen als Vergleichsmethode übernehmen. Sie ersetzen weder eigene Lastfälle noch den Nachweis auf dem HA-Host.

**Was warm bleiben darf.** Ein Profil umfasst nur benötigte, unveränderliche Bibliotheken eines bestimmten Image- und Paketstands. Häufig genutzte Profile nach Bedarf vorwärmen. Eingaben, Werkzeugtexte, globale Änderungen, Zufallszustände, offene Dateien und Zwischenergebnisse dürfen nie in den nächsten Auftrag gelangen. Die vorgewärmte Basis bleibt sauber. Für nicht zuverlässig rücksetzbare native Module einen isolierten Ausführungskontext aus dieser Basis verwenden. Ein bloßes Leeren einiger Variablen reicht nicht. Zwei aufeinanderfolgende Aufträge mit widersprüchlichen Testdaten müssen die Trennung beweisen.

**Austausch.** Den Arbeiter nach einer festgelegten Anzahl Aufträge (Startwert 500), bei anhaltendem Speicherwachstum gegenüber dem warmen Ausgangswert, nach Grenzverletzung, bei unklarem Aufräumergebnis oder bei Imagewechsel austauschen. Alte Generationen dürfen keine Ergebnisse mehr einreichen. Bei knappem Speicher ungenutzte Profile zuerst freigeben. Aufwärmen unterliegt denselben Schutzgrenzen. Nur gesunde Arbeiter nehmen neue Arbeit an. Zustand und Fristen liegen ausschließlich in Prisma.

### Vorrang und Ausfall

Der einzige Schreiber ordnet Ereignisse und speichert Ergebnisse. Er wartet nie in einer Transaktion auf Python, Netz oder einen Vergleich. Betroffene Arbeit erhält einen unveränderlichen Ausschnitt samt Eingangsfolge, Version, Platzgeneration und spätestem Ergebniszeitpunkt. Die Auswertung trennt unabhängige Zweige ab. Für zusammengehörige Felder gilt ein gemeinsamer, vorab begrenzter Abschluss. Kein Teilstand einer zusammengehörigen Gruppe wird veröffentlicht. Die Frist der gesamten Kette darf nicht durch viele Einzelaufrufe vervielfacht werden.

Späte Antworten mit überholtem Stand verwerfen. Ein neuer Messwert darf einen älteren offenen Rechenauftrag nur bei ausdrücklich ersetzbaren Messungen ablösen. Gesten, Befehle und Fristen bleiben geordnet. Begrenzte Warteschlangen mit sichtbarem Überlauf und unterbrochenem Zusammenhang. Kein endloser Neuversuch. Zuerst Wiederholungen und Vorschauen pausieren, dann aufwendige Hintergrundwerte begrenzen. Keine Flut unveränderter HA-Meldungen. Laufende Wahrheiten, Quittungen und Fristen behalten Vorrang.

**Rechentakt.** Der Bauplan nennt relevante Änderungen einschließlich Güte und Ablauf, fällige Zeitpunkte sowie bei Bedarf einen Mindestabstand und die längste erlaubte Wartezeit. In einem Lastversuch kommen austauschbare Messwerte alle zwei Sekunden an, zwischen zwei Rechnungen liegen mindestens zehn Sekunden. Der erste Wert startet die Arbeit. Bis zum nächsten erlaubten Termin bleibt nur der jüngste Auftrag vorgemerkt. Dauernd neue Werte verschieben diesen Termin nicht. Überholte Ergebnisse verwerfen, vorhandene Gültigkeitsgrenzen und feste Fälligkeiten nie nach hinten schieben. Zähler, Summen, Ereignisse und Schritte mit relevanter Reihenfolge dürfen keine Beiträge verlieren. Bei Überlast Lücke statt erfundener Vollständigkeit melden.

Ein Absturz, falsches Format, nicht endliche Zahl oder Zeitablauf macht nur das betroffene Ergebnis unbekannt. Abhängige Werte entscheiden nach ihrer Belegregel weiter, unabhängige Geschwister bleiben verfügbar. Unabhängig von der fachlichen Störungsmeldung schützt eine technische Pause vor Endlosschleifen. Drei gleichartige Ausfälle einer Verwendung innerhalb von fünf Minuten pausieren sie zunächst für eine Minute. Dann genau eine Probe. Bei erneutem Fehler Wartezeit bis höchstens 30 Minuten verdoppeln. Erfolg oder geprüfter Versionswechsel setzt die Serie zurück. Sperre und Restzeit über Neustart wahren. Gezielte Wiederprüfung möglich, nie unter Umgehung der Schutzgrenzen. Bei defektem Ausführer separat alle betroffenen Verwendungen benennen.

### Lokaler Bild- und Binäreingang

Ein gemeinsamer Eingang für [#273](https://github.com/Levtos/prisma/issues/273) und [#274](https://github.com/Levtos/prisma/issues/274) gehört zum 2.0-Kern. HA oder Traber liefern auf einem berechtigten lokalen Weg begrenzte Daten mit Quellenbezug, Beobachtungszeit, Format, Größe, eindeutiger Beobachtungsnummer und kurzer Ablaufzeit. Der Kern prüft Berechtigung, Format, Grenzen für Größe und entpackte Daten, Frische und Kapazität. Er übergibt eine kurzlebige Referenz oder einen begrenzten Speicherpuffer nur an berechtigte Empfänger. Kein freier Dateipfad, keine Internetadresse und kein eigener Abruf durch Python.

Ablauf, Neustart oder Widerruf entwerten die Referenz. Eine erneute Verwendung derselben Adresse belegt keine neue Beobachtung. Diagnose zeigt Herkunft, Alter, Größe und Ablehnungsgrund. Keine Bildinhalte in Verlauf, Export oder Protokoll. Ist eine alte Probe dadurch nicht wiederholbar, wird die Lücke erklärt. Zu große, beschädigte, doppelte, veraltete und unberechtigt angeforderte Daten getrennt testen. Die Plattform liefert den Eingang. Fachliche Auswertung bleibt bei Bauplänen, Werkzeugen oder dem zuständigen Plugin.

### Ein gemeinsamer Prüfweg für App, CLI und MCP

Die Verwaltungs-API bleibt die einzige Schreibstelle. Das bestehende Schreibprotokoll `X-Authoring-Protocol: 2` und seine Vorbedingungen gelten für die vorhandenen Wege. Neue Fähigkeiten werden ausdrücklich ausgehandelt, unbekannte Pflichtmerkmale abgelehnt. CLI ist ein dünner Client, MCP übersetzt dieselben Vorgänge. Kein direkter Datenbank- oder Dateizugriff. Befehlsnamen sind Beispiele für das Design.

| Aufgabe | CLI unter `prisma extension` | MCP mit Präfix `extension_` |
|---|---|---|
| Finden, lesen, Verwendung und Herleitung | `list`, `show`, `uses`, `explain` | `list`, `show`, `uses`, `explain` |
| Anlegen, ändern und übertragen | `create`, `edit`, `import`, `export` | `create`, `edit`, `import`, `export` |
| Prüfen und vergleichen | `check`, `test`, `simulate`, `replay`, `preview` | `check`, `test`, `simulate`, `replay`, `preview` |
| Freigeben und zurücknehmen | `stage`, `activate`, `rollback`, `receipt` | `stage`, `activate`, `rollback`, `receipt` |
| Gespeicherte Sicht öffnen | `query` | `query` |

- CLI und MCP erhalten je einen eigenen rotierbaren, auf Aufgaben begrenzten Schlüssel. Schreibzugang zunächst aus. Leseschlüssel bleiben lesend. Schlüssel nur einmal offen zeigen, geschützt speichern, einzeln widerrufen, beim Wechsel kurzen ausdrücklich begrenzten Übergang erlauben. Widerruf entwertet auch offene Freigaben. Kein Schlüssel in Dateipaket, Argumentliste, Verlauf, Ausgabe oder Fehlermeldung. Geschützter lokaler Transport, keine Weitergabe fremder Zugangsdaten. Siehe [MCP-Sicherheit](https://modelcontextprotocol.io/specification/2025-11-25/basic/security_best_practices).

**Eigenständiger KI-Zugang.** Ein dafür freigegebener KI-Schlüssel darf über CLI und MCP selbst aktivieren und zurücknehmen. Ein normaler erfolgreicher Auftrag benötigt keine zweite menschliche Bestätigung. Schutzrechte, Markierungen, Notbremse und Obergrenze kann die KI nicht selbst ändern. Der Kern ermittelt die Wirkung aus der tatsächlichen Änderung einschließlich indirekter Umzüge. Ein anderer Befehlsname, eine Kopie oder ein Import unter gleichem Ziel umgehen den Schutz nicht.

**Automatischer Probelauf vor jedem Wechsel, auch vor der Rücknahme**

1. Form, Rechte, Typen und vollständige Beschreibung prüfen.
2. Abhängigkeiten, feste Versionen, Verweise und Unterstützung des Ausführers prüfen.
3. Sämtliche Tests und Beispiele der betroffenen Fassungen laufen lassen.
4. Was-wäre-wenn mit den aktuellen Werten und getrenntem Zustand durchspielen. Für den noch unbenutzten Typ ohne tatsächliche Eingänge die fehlende Verwendung anzeigen und seine vollständigen Testeingaben verwenden.
5. Die vollständige Folgenvorschau aus Kapitel 4 einschließlich Verlauf, Nutzerwahl, Rückweg und Lesererwartungen erstellen. Ergebnis an Schlüssel, Inhalt, Stand und genau diesen Plan binden.

`prisma extension activate day_cycle_24 --dry-run` zeigt nur das Ergebnis. Dasselbe gilt für `rollback --dry-run` und den gleichwertigen MCP-Parameter `dry_run: true`. Es gibt keine Aktivierung, Bereitstellung, Änderung der Versionen oder Belastung des Aktivierungslimits durch eine reine Probe. Eine frühere grüne Vorschau ersetzt den automatischen Probelauf beim tatsächlichen Wechsel nicht.

Für den gesamten Plan gilt die strengste der drei Prüfstufen. Ein Fehler hat Vorrang vor fehlenden Angaben. Der Schutz eines Objekts gilt unabhängig von der Prüfstufe.

| Prüfstufe | Wann sie gilt | Wer aktivieren oder zurücknehmen darf |
|---|---|---|
| **Fehlgeschlagen** | Fehler in der Form, nicht bestandene Tests, verletzte Schutzgrenzen oder ein Konflikt. | Niemand, auch Benni nicht. „Wartet auf dich“ zeigt den Fehler. Erst beheben und neu prüfen. |
| **Unvollständig beurteilbar** | Kein Fehler, aber lückenhafter Verlauf, fehlende Zusatzangaben oder keine aktuelle Erwartungsmeldung eines bekannten Plugins. | Die KI stellt nur bereit. „Wartet auf dich“ zeigt Benni genau, welche Folge aus welchem Grund nicht beurteilt werden konnte. Benni kann mit einem Klick aktivieren oder zurücknehmen. |
| **Grün** | Alle Prüfungen bestanden. Bei gleichem Typ und Wertebereich sind unbekannte HA-Leser nur ein Hinweis. | Die KI darf bei ungeschütztem Plan, freigegebenem Schlüssel und freiem Limit selbst aktivieren oder zurücknehmen. Bei geschützten Änderungen genügt Bennis Klick nach der Vorschau. |

**Geschützte Änderungen.** Die KI darf sie höchstens bereitstellen. Das gilt auch beim Rückweg und bei indirekten Änderungen.

- Eingebaute Vertragstypen, mitgelieferte Werkzeuge und deren Umzüge ändern. Die unveränderte Benutzung eines mitgelieferten Werkzeugs ändert dieses nicht.
- Ein von Benni in der App als „geschützt“ markiertes Objekt ändern.
- Ausgaben oder Felder entfernen, Typ oder Wertebereich ändern, sonstige Bedeutungsbrüche ohne vollständigen Umzug, Umzug ohne sicheren Rückweg oder Löschen einer benutzten Fassung.

**Gemischter Plan.** Sobald ein zu ändernder Bestandteil geschützt ist, wartet der gesamte Plan. Keine heimliche Teilaktivierung. Eine andere Auswahl benötigt einen eigenen Probelauf.

**Protokoll und Rückweg.** Jede KI-Aktivierung und jede KI-Rücknahme trägt „durch KI-Zugang“, Schlüsselname, Zeitpunkt, betroffene Verträge, alte und neue Fassungen, kurze Begründung und Quittung. Wenn Benni aktiviert, zeigt das Protokoll getrennt, was die KI vorbereitet und was Benni freigegeben hat. Keine Schlüsselwerte, vollständigen Programme oder privaten Eingaben im Protokoll. Ein Klick oder Befehl startet die Rücknahme mit denselben Prüfungen. Die frühere Pflicht zur Bestätigung jedes KI-Auftrags ist aufgehoben.

**Notbremse und Schleifenschutz.** Benni kann jeden Schlüssel sofort sperren oder auf „nur bereitstellen“ setzen. Bei Sperre alle weiteren Zugriffe dieses Schlüssels abweisen. Herabgestufte Schlüssel dürfen vorbereiten und prüfen. Offene Aufträge dürfen nicht mehr selbst übernehmen. Unmittelbar beim Abschluss Rechte, Schutz, Empfänger und verfügbare Plätze erneut prüfen. Bereits abgeschlossene Aktionen bleiben sichtbar und rücknehmbar.

Standardmäßig höchstens **20 KI-Aktivierungen pro Stunde**, durch Benni einstellbar. Als technische Auslegung zählt je Prisma-Installation ein gemeinsames gleitendes Fenster der letzten 60 Minuten über CLI, MCP und alle KI-Schlüssel. Erfolgreiche KI-Rücknahmen zählen mit. Ein unteilbarer Wechsel zählt einmal. Doppelte Anfragen mit derselben Quittung zählen nicht erneut. Parallelität, Schlüsselrotation und Neustart setzen das Fenster nicht zurück. Der nächste Auftrag bleibt mit Grund und nächstmöglichem Zeitpunkt bereitgestellt. Kein automatischer späterer Start. Benni kann weiterhin selbst eingreifen.

**Gegenproben.** Falsche Rolle, gesperrter oder gewechselter Schlüssel, abgelaufener Plan, geänderter Empfänger, nachträglich gesetzter Schutz, 20. und 21. Wechsel, parallele Anfragen am Limit, Rücknahme, Neustart und Verbindungsabbruch nach dem Speichern. Zusätzlich prüfen, dass ein reiner Probelauf bei vollem Limit weiter funktioniert, ein gemischter Plan ganz wartet und der Klick nach einer geänderten Vorschau nicht mehr gilt.

**Gegenprobe mit einem benutzten Vertrag.** Ein HA-Sensor gibt „Ja“ oder „Nein“ aus. Welche Automationen ihn lesen, ist unbekannt. Nur der Grenzwert der Rechnung ändert sich. Typ und mögliche Antworten bleiben gleich. Der Vertrag ist ungeschützt, der KI-Schlüssel freigegeben und das Limit frei.

| Variante | Erwartung |
|---|---|
| Vollständiger Verlauf, alle Prüfungen bestanden | „Grün“. Die KI aktiviert selbst. Unbekannte HA-Leser erscheinen als Hinweis. |
| Derselbe Wechsel mit einer Lücke im Verlauf | „Unvollständig beurteilbar“. Die KI stellt nur bereit. „Wartet auf dich“ zeigt die Lücke. Benni kann mit einem Klick aktivieren. |
| Vollständiger Verlauf, aber ein bekanntes Plugin hat seine Erwartungen noch nicht gemeldet | „Unvollständig beurteilbar“. Benni sieht, welches Plugin betroffen ist, und kann mit einem Klick aktivieren. |
| Zusätzlich zur Verlaufslücke schlägt ein Test fehl | „Fehlgeschlagen“. Auch Benni kann den Wechsel nicht aktivieren. |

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
| Fremde Datei oder missbrauchter Schlüssel | geringer bei eigenen Dateien, höher beim Import | private Daten oder Änderungen gefährdet | getrennte Ausführung, minimale Rechte, Widerruf, Probelauf und Schutzmarkierung |

## 8. Bestehende Sonderfälle herauslösen

**Einzige fachliche Anforderung an die Übernahme ist exakte Gleichheit mit [1.3.0](prisma-1.3.0.md).** Alle dort fest eingebauten Sonderfälle ziehen in 2.0 vollständig in Baupläne und Werkzeuge um. Das umfasst auch die bisherigen Zweige für Rechner, Ressourcen, Gruppen, Raumhelligkeit, Flur, Arbeitslicht, Medien, Tagesphase, Kalender und Schlaf. Fachliche Vorgaben bleiben in den verlinkten Aufgaben aus Kapitel 10. Das Beispiel mit 24 Phasen ist ein zusätzlicher Vertragstyp.

Vorhandene Tests und aufgezeichnete echte Fälle mit denselben Eingängen, Zeiten und Ausgangszuständen vergleichen. Werte, Qualität, Gründe, Herkunft, Zustände, Fristen, Reihenfolge und Wiederanlauf müssen exakt übereinstimmen. Fehlende Vergleichsdaten oder jede Abweichung verhindern die Ablösung. Nur ein Erzeuger veröffentlicht. Nach grünem Vergleich und geschütztem Wechsel wird der feste Zweig abgeschaltet und im nächsten regulären Kern-Release entfernt. Kein dauerhafter Parallelbetrieb. Der geprüfte Rückweg bleibt über die gleichwertige Bauplanfassung erhalten.

## 9. Python-Bibliotheken für den Haushalt

### Auswahl und Leseschlüssel

**78 Kandidaten in acht Gruppen nach der Prüfung von 80 Paketen**, zusätzlich die Standardbibliothek. Die Auswahl zielt auf viele verschiedene Aufgaben im Haus. Sie ist keine Rangfolge nach Downloads. **52 A** als feste Erstauswahl, **24 B** ebenfalls für die Auslieferung vorgesehen, sobald die genannte Zusatzprüfung gelingt, **2 C** in der untersuchten Version unvereinbar. Auch A durchläuft den gemeinsamen Bau- und Schutztest. Kein Paket wird beim Aktivieren aus dem Internet geholt. Ein fehlendes Paket wird vor dem Wechsel mit dem Grund genannt. Keinen Algorithmus still durch einen anderen ersetzen.

**Tatsächliche Basis.** Das [Laufzeitimage](../wuschel/Dockerfile) ist `python:3.14.5-slim-bookworm`, also Debian mit [glibc 2.36](https://packages.debian.org/bookworm/libc6). Die [App-Konfiguration](../wuschel/config.yaml) nennt aktuell ausschließlich amd64. Die frühere ARM-Planung in ADR 0022 ist keine Freigabe. Die zweite Spalte innerhalb der Architekturangabe bewertet daher eine mögliche aarch64-Ausgabe. Sie belegt keine heute installierbare ARM-App.

**Quellenstand 20.12.2026.** Jeder Paketname führt auf die geprüfte Fassung bei PyPI. Grundlage sind dort Python-Anforderung, Lizenzangabe bzw. Klassifizierung, Veröffentlichungsdatum und Dateiliste mit [Plattformkennzeichen](https://packaging.python.org/en/latest/specifications/platform-compatibility-tags/). Die Fassung ist ein Prüfbeispiel, keine Zusicherung der jeweils neuesten Version. Für das Design zusätzlich die tatsächlichen Lizenzdateien, eingebetteten Daten, mitgelieferten nativen Bibliotheken und alle indirekten Abhängigkeiten prüfen. BSD-2 und BSD-3 bezeichnen die jeweilige Klauselzahl, Plus bedeutet „oder später“. Unpräzise Angaben wie BSD oder GPL vor Auslieferung klären. AND verlangt alle genannten Bedingungen, OR erlaubt eine der genannten Alternativen.

- **Datei für amd64 / aarch64.** U ist ein plattformunabhängiges Python-Paket, N eine passende fertige Linux-Datei für CPython 3.14 oder eine dazu passende stabile Schnittstelle. Für beide nur die normale Python-Variante und passende glibc-Untergrenze ansetzen. Q bedeutet vorerst nur Quellarchiv nachgewiesen, ? bedeutet passendes Paket nicht belegt, – bedeutet unpassende Python-Anforderung. 53 U/U und 20 N/N ergeben 73 passende Direktpakete für beide. Zwei Quellbauten, ein offener ARM-Nachweis und zwei Versionskonflikte bleiben. Ein U beweist nichts über native Unterpakete.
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

### 9.9 Bewusst nicht aufgenommen

Diese Entscheidungen betreffen die als Werkzeug angebotenen Bibliotheken. Eine von einem anderen Paket intern benötigte Abhängigkeit ist keine Freigabe zur direkten Verwendung.

| Gruppe | Begründung |
|---|---|
| `requests`, `httpx`, `aiohttp`, `paho-mqtt` | Netzwerk- und Nachrichtenzugänge liegen bei HA und den dafür vorgesehenen Integrationen. |
| `torch`, `tensorflow` | Für die vereinbarten Aufgaben fehlt ein Anwendungsfall, der den zusätzlichen Umfang der Modell- und Rechenumgebungen rechtfertigt. |
| `onnxruntime` | Ein eigener Modellbetrieb mit Modellformaten und geprüfter Herkunft gehört nicht zum vereinbarten Rechenweg. |
| `polars`, `pyarrow` | Für begrenzte Messfenster decken die ausgewählten Tabellen- und Zahlenpakete den Bedarf ab, eine zweite Tabellenumgebung hätte derzeit keinen eigenen Prüfstein. |
| `numexpr`, `asteval`, `simpleeval` | Der eigene geprüfte Operationsbaum soll für Formeln genau eine Bedeutung und eine Kostenprüfung liefern. |
| `jinja2` | Eine zweite Vorlagensprache würde die Prüfung der Eingänge und die Erklärbarkeit erschweren. |
| `matplotlib` | Die Darstellung gehört zur Oberfläche, Werkzeuge liefern strukturierte Ergebnisse. |
| `opencv` | Für den begrenzten lokalen Eingang genügen die vorgesehenen Daten- und Bildhilfen, eine weitere große Bildverarbeitung braucht einen eigenen Anwendungsfall. |
| `pytz`, `arrow`, `pendulum` | `zoneinfo` und `python-dateutil` decken die Zeitaufgaben bereits ab. |
| [geohash2](https://pypi.org/project/geohash2/1.1/) | Geringer Zusatznutzen bei eigenem Quellbau, alter Veröffentlichung und zusätzlicher Lizenzprüfung. |
| [pysolar](https://pypi.org/project/pysolar/0.13/) | Die benötigten Rechnungen decken Astral und pvlib bereits ab, die genaue Lizenzfassung wäre zusätzlich zu klären. |

### 9.10 Größe und Pflege

Die direkten Paketdateien der ursprünglichen Sichtung ergeben für amd64 rund 265 MB komprimiert. Die beiden gestrichenen kleinen Dateien ändern die Größenordnung kaum. Das ist eine grobe Summe der Vergleichsdateien ohne Unterpakete und keine Downloadmessung. Für den zusätzlichen installierten Platz zunächst mit **0,7 bis 1 GB** planen. Tatsächliche Imagegröße, Platz nach Installation, Speicher im Betrieb und übertragene Daten bei Erstinstallation und Update in Paket 4 messen. Das Update trägt die Bibliotheken im Image mit. Wiederverwendete Schichten können den tatsächlichen Download verkleinern.

Direkte und indirekte Bibliotheksversionen sowie benötigte Datenstände festschreiben. Keine Aktualisierung zur Laufzeit. Neue Pakete und Sicherheitskorrekturen kommen mit einem Kern-Release. Gemeinsam einmal pro Quartal prüfen und passende Updates für das nächste reguläre Release bündeln. Keine Pflicht zu einem vierteljährlichen Release. Sicherheitsmeldungen laufend bewerten. Eine außerplanmäßige Bibliotheksaktualisierung ist vorgesehen, wenn eine Sicherheitslücke über die in der Abschottung tatsächlich möglichen Eingaben erreichbar ist. Bis zur Korrektur bei Bedarf die betroffene Fähigkeit sperren und den Grund zeigen. Jede Entscheidung mit geprüfter Version, Erreichbarkeit und nächstem Prüftermin festhalten.

### 9.11 Aufnahmeprüfung vor dem Imagebau und im fertigen Image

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

Die Tabellen ordnen ausschließlich Fähigkeiten und Zuständigkeiten zu. Fachliche Entscheidungen stehen in den verlinkten Aufgaben. Jeder der 13 technischen Prisma-Fälle hat einen Ort. Es gibt dafür keine neuen 1.x-Funktionspakete.

### Prisma

| Issue | Bedarf | Weg | Was genügt oder noch fehlt |
|---|---|---|---|
| [#74](https://github.com/Levtos/prisma/issues/74) | Arbeitsbasis | K∗ | Projektarbeit zu Rollen, Freigaben und Betriebsregeln. |
| [#106](https://github.com/Levtos/prisma/issues/106) | KI-Zugang | K | 2.0, Pakete 1 und 6. Schreibzugriff über CLI und MCP, gemeinsamer Prüfweg, Schutz und Notbremse. |
| [#137](https://github.com/Levtos/prisma/issues/137) | Zurückgestellte Architektur | K | 2.0, Pakete 0 und 7. Offene Architekturpunkte gegen ihre Auslöser prüfen, erfüllte Punkte abschließen und den Rest mit begründetem Abschlussvorschlag zur Schließung vorlegen. |
| [#151](https://github.com/Levtos/prisma/issues/151) | Bedienprüfung | K | 2.0, UX-Grundpaket und Paket 6. Gemeinsame Bedienprüfung für Navigation, Formulare und Schutz vor Verlust. |
| [#250](https://github.com/Levtos/prisma/issues/250) | Kennung ändern | K | 2.0, UX-Grundpaket mit Paket 2. Identität, Historie und alle Verweise beim Umbenennen konsistent halten. |
| [#258](https://github.com/Levtos/prisma/issues/258) | Stockende Übernahme | K | 2.0, Voraussetzung für Paket 2. Kopien im Schreiber, Statusabruf und Verzögerung messen und beheben. |
| [#259](https://github.com/Levtos/prisma/issues/259) | Titelschlüssel | E | Geräteprofil und Umwandler für einen stabilen Schlüssel. |
| [#263](https://github.com/Levtos/prisma/issues/263) | Wirkungsbeleg | K | Gemeinsamer Sendeweg von Kaleido und Traber gemäß [Zuständigkeitsentscheidung](https://github.com/levtos/cosmo/issues/2#issuecomment-7477859002). Der Wirkungsbeleg braucht dort den Bezug zur echten Ausführung. |
| [#266](https://github.com/Levtos/prisma/issues/266) | Sonnenmodell | E | Vertragsbauplan mit Zeitplan, Formel, Datumsregel und Tabelle. Bedienrahmen unter #295. |
| [#268](https://github.com/Levtos/prisma/issues/268) | Zusätzliche Titelquelle | E | Geräteprofil und Quellenwahl mit vorhandenem Katalogdienst. |
| [#269](https://github.com/Levtos/prisma/issues/269) | Folgen bis zum Speichern | K | 2.0, Voraussetzung für Paket 2. Bestätigte Zustandsfolgen bis zum Abschluss für sämtliche Arten sichern. |
| [#273](https://github.com/Levtos/prisma/issues/273) | Cover und Bildarchiv | K | 2.0, Paket 2. Gemeinsamer lokaler Binäreingang. Dauerhafte Bildablage und Beschaffung bleiben außerhalb der Werkzeuge bei den zuständigen Medien- und Quelldiensten. |
| [#274](https://github.com/Levtos/prisma/issues/274) | Bildschirmreferenz | K | 2.0, Paket 2. Begrenzter Eingang über HA oder Traber, Berechtigung und kurzlebige Referenz. |
| [#275](https://github.com/Levtos/prisma/issues/275) | Raum dunkel | E | Quellenwahl, Kennlinie, Zeitregel und Vorlage. |
| [#276](https://github.com/Levtos/prisma/issues/276) | Lichtgruppen | E | Gruppenauswertung mit Güte je Mitglied und Vertragsvorlage. |
| [#277](https://github.com/Levtos/prisma/issues/277) | Licht und Rollo | E | Geräteprofil und Bauplan mit bestehender Ziel- und Beobachtungszuordnung. |
| [#278](https://github.com/Levtos/prisma/issues/278) | Flur und Tür | E | Ereignismuster, Ablauf und Zeitregel. |
| [#279](https://github.com/Levtos/prisma/issues/279) | Pause | E | Umwandler und Quellenwahl. |
| [#280](https://github.com/Levtos/prisma/issues/280) | Anlässe | E | Datumsregel, manuelle Eingabe und Ablauf. |
| [#281](https://github.com/Levtos/prisma/issues/281) | Tasten | E | Geräteprofil und Ereignismuster auf dem vorhandenen geordneten Eingang. |
| [#282](https://github.com/Levtos/prisma/issues/282) | Simulationsrahmen | E | Zeitregel, Datumsregel und Auswahl. Die weitere Nutzung liegt bei Luma. |
| [#283](https://github.com/Levtos/prisma/issues/283) | Homeoffice und Arbeitslicht | E | Ablauf, manuelle Eingabe, Quellenwahl und Ereignismuster. |
| [#284](https://github.com/Levtos/prisma/issues/284) | Sammlung für Luma | K | 2.0, Pakete 2 und 5. Sammelbedarf mit Binäreingang aus #273 und #274 sowie mehreren Bauplänen. Plugin-Anteile bleiben bei Luma. |
| [#285](https://github.com/Levtos/prisma/issues/285) | Führendes Medium | E | Quellenwahl, Ablauf und Profil. |
| [#286](https://github.com/Levtos/prisma/issues/286) | Schlaf und Wecken | E | Ablauf, Ereignismuster, Zeitplan und Datumsregel mit vorhandenem Befehlsweg. |
| [#287](https://github.com/Levtos/prisma/issues/287) | Somnus-Prüfung | K∗ | Projektarbeit zur Gegenprüfung. Der zugehörige Vertragsbedarf steht unter #286. |
| [#288](https://github.com/Levtos/prisma/issues/288) | Frisch ganz offen | E | Gruppenauswertung mit Güte je Mitglied und zusätzlichem Ausgabefeld. |
| [#289](https://github.com/Levtos/prisma/issues/289) | Sammlung für Umbra | K | 2.0, Paket 5 für die Prisma-Anschlüsse. Der projektübergreifende Rückkanal gehört zu [Kaleido #24](https://github.com/Levtos/kaleido/issues/24). |
| [#290](https://github.com/Levtos/prisma/issues/290) | Rechner und Schlaf nach Neustart | E | Geräteprofil, Auswahl, Zeitregel und Diagnose mit dem vorhandenen Wiederanlauf. |
| [#294](https://github.com/Levtos/prisma/issues/294) | Import, Vorschau, Verlauf | K | 2.0, UX-Grundpaket und Paket 6. Gemeinsame Datei-, Vorschau- und Verlaufsansichten. |
| [#295](https://github.com/Levtos/prisma/issues/295) | Handybedienung | K | 2.0, UX-Grundpaket. Mobile Navigation, Dialoge und Abnahme auf drei Breiten. |
| [#297](https://github.com/Levtos/prisma/issues/297) | Sechs Tagesarten | E | Datumsregel, Datenlisten, Tabelle und Umzugsregel. |

### Luma

| Issue | Bedarf | Weg | Was genügt oder noch fehlt |
|---|---|---|---|
| [#1](https://github.com/Levtos/luma/issues/1) | Aufbau | K | Aufbau des Plugins und eigener Zustand. |
| [#3](https://github.com/Levtos/luma/issues/3) | Qualität und Einrichtung | K | Einrichtung und Umgang mit gelieferten Qualitäten. |
| [#4](https://github.com/Levtos/luma/issues/4) | Lichtwunsch | K | Bildung der Lichtwünsche. |
| [#5](https://github.com/Levtos/luma/issues/5) | Vorrang und Sperren | K | Vorrang und Sperren im Plugin. |
| [#6](https://github.com/Levtos/luma/issues/6) | Senden und Ausnahmen | K | Sendeweg und Ausführungszustand. |
| [#7](https://github.com/Levtos/luma/issues/7) | Einmessen | K | Durchführung der Messung. Prisma kann Datensätze aufnehmen. |
| [#8](https://github.com/Levtos/luma/issues/8) | Raumtaster | K | Bedienung und lokale Zustandsführung. |
| [#9](https://github.com/Levtos/luma/issues/9) | Modi | K | Umsetzung der Modi in Lichtwünsche. |
| [#10](https://github.com/Levtos/luma/issues/10) | Flur und Bad | K | Verarbeitung der gelieferten Fakten im Plugin. |
| [#11](https://github.com/Levtos/luma/issues/11) | Medien | K | Verwendung von Medienzuständen im Plugin. |
| [#12](https://github.com/Levtos/luma/issues/12) | Umschalten und Merken | K | Bedienung und eigene Fachdaten mit Kaleido #27. |
| [#13](https://github.com/Levtos/luma/issues/13) | Farben | K | Farbverarbeitung des Plugins. |
| [#14](https://github.com/Levtos/luma/issues/14) | Bildberechnung | K | Bildauswertung in Luma auf dem Eingang aus Prisma-Paket 2. |
| [#15](https://github.com/Levtos/luma/issues/15) | Ordner und Anlässe | K | Ablage und Bedienung durch Luma und Kaleido. |
| [#16](https://github.com/Levtos/luma/issues/16) | Fernsehbild | K | Weiterverarbeitung des lokalen Eingangs aus Prisma-Paket 2. |
| [#17](https://github.com/Levtos/luma/issues/17) | Rechnerbild | K | Anbindung der Bildquelle und Nutzung des Eingangs aus Prisma-Paket 2. |
| [#18](https://github.com/Levtos/luma/issues/18) | Nachtweg | K | Ablauf im Licht-Plugin. |
| [#19](https://github.com/Levtos/luma/issues/19) | Wecklicht | K | Zusammenspiel von Luma und Somnus. |
| [#20](https://github.com/Levtos/luma/issues/20) | Simulation | K | Aufzeichnung und Wiedergabe durch Luma. |
| [#21](https://github.com/Levtos/luma/issues/21) | Probelauf | K | Probelauf der eigenen Plugin-Ausgaben. |
| [#22](https://github.com/Levtos/luma/issues/22) | Übernahme | K | Umzug in das Datenmodell des Plugins. |
| [#23](https://github.com/Levtos/luma/issues/23) | Beta und Rückweg | K | Betriebsfreigabe und Rückweg des Plugins. |

### Somnus

Zum Stichtag keine offenen Issues. Der UX-Pull-Request ist keine weitere Aufgabe dieser Abfrage. Die Bedarfe zum Wecken und ihrer Gegenprüfung stehen oben unter Prisma #286 und #287.

### Kaleido

| Issue | Bedarf | Weg | Was genügt oder noch fehlt |
|---|---|---|---|
| [#27](https://github.com/Levtos/kaleido/issues/27) | Fachdaten | K | Eigene Tabellen, gemeinsamer Abschluss mit Plugin-Zustand und Speicherwechsel gehören in Kaleido. |

## 11. Kernarbeit, Reihenfolge und Abnahme

### Wo der feste Kern endet

Die [Paketgrenzen](architecture/b25/grenzen.md) bleiben erhalten. Der Kern definiert Anschlüsse und verwaltet Reihenfolge, Zeit, Herkunft, Budget und Zustandswechsel. Die Speicherung verwaltet Zeilen und Quittungen. Die Verwaltung prüft Beschreibungen und bereitet Pläne vor. Die App verbindet Ausführer und Transporte. Eine Erweiterung importiert kein Kernpaket und keine andere Erweiterung. Abhängigkeiten verwenden die geprüften Anschlüsse. Aktuelle interne Programmmodule sind keine öffentliche Python-Bibliothek.

### Arbeitspakete für den späteren Entwurf

Größe als grobe Zahl zusammenhängender, einzeln prüfbarer Änderungen einschließlich Tests und Dokumentation. S entspricht etwa 1–2, M 3–5, L 6–9, XL mindestens 10. Das ist eine Schätzung des Zuschnitts, kein Zeitversprechen. Der erste vollständige Weg durch alle Schichten kommt vor der Breite.

| Folge | Größe | Ergebnis, das sich getrennt prüfen lässt |
|---|---|---|
| 0. Entscheidungen und Nachweise | M | Neues ADR, sprachneutraler Anschluss, Referenzfälle, Bedrohungsgrenzen, Messaufbau und Beleg für durchsetzbare Prozessgrenzen auf dem HA-Ziel. Vor großem Ausbau klären. |
| 1. Ein vollständiger Vertragsbauplan | XL | Den Typ mit 24 Phasen aus einer Datei neben dem mit zwölf einlesen, als eigenen Typ finden und mit Quellen verbinden. Durchgängiger Weg über Datei, Maske, CLI und MCP mit automatischem Probelauf, Lesererwartungen, Schutz, Aktivierung, erster erklärter Antwort, Tests, Rücksprung, Export und erneutem Import. Zunächst genügt eine schlichte Übergangsmaske. Alle sieben Nachweise zuerst an diesem Bauplan. |
| UX-Grundpaket für 2.0 | XL | Eigenes frühes Paket nach dem ersten vollständigen Weg und vor den endgültigen Werkzeugseiten. [UX-Lastenheft](ux/lastenheft-prisma-ux.md) mit #151, #250, #294 und #295. Navigation, mobile Ansichten, Theme, Grundbausteine, gemeinsamer Formularbaustein, Vergleich und Versionsansicht. Die Übergangsmaske wird ersetzt. |
| 2. Speicherung, Wechsel und Eingänge | L | Vorab #258 und #269 nachweisen. Rückverweise, begrenzte Vorbereitung, gemeinsame Übernahme, Identitätswechsel, Konflikt- und Wiederanlaufbeleg. Keine Gesamtkopie im Schreiber für einen lokalen Wechsel. Lokaler, kurzlebiger Bild- und Binäreingang für #273 und #274. |
| 3. Bestehende Auswertung erweitern | XL | [runtime.py](../src/core_contracts/runtime.py) und [declarative.py](../src/core_contracts/declarative.py) gezielt um neue Baupläne, geordnete Ergebnisannahme, Zeit, Zustand, Kosten und Wiederholung ergänzen. Ein Neubau erfordert zuerst einen reproduzierbar gemessenen Grund und den Nachweis, warum eine Erweiterung nicht genügt. |
| 4. Python und Paketbasis | XL | Gemeinsame Isolation mit Kaleido #12, warme Arbeiter, Neustart und Grenztests. Alle 78 Kandidaten je Ziel prüfen. Image, Download, Installation, RAM sowie Kalt- und Warmstart messen. |
| 5. Breite des Werkzeugkastens | XL | Die übrigen Werkzeugarten in Gruppen für Eingänge, Rechnen, Zeit, Einrichtung, Diagnose und Umzug ergänzen. Vorlagen, sieben Nachweise je Art, Profile und Erwartungen der Leser sowie die Prisma-Anteile aus #284 und #289. |
| 6. Werkzeugseiten und Zugang | L | Sämtliche Bildschirme aus Kapitel 5 auf dem UX-Grundpaket. Parität zwischen App, CLI und MCP, „Wartet auf dich“, KI-Protokoll, Notbremse, Schlüsselwechsel und moderierte Bedienprobe. |
| 7. Ablösung der Sonderfälle | XL | Alle festen 1.3.0-Zweige nach Kapitel 8 vergleichen und nach erfolgreichem Wechsel abschalten. Entfernung im nächsten regulären Kern-Release vormerken. Architekturprüfung #137 abschließen. |
| 8. Betriebsnachweis | L plus Beobachtungszeit | Belastung, Fehler, Versionswechsel, Wiederherstellung, Nachweisliste je Issue und sechs Monate Beobachtung nach gesonderter Betriebsfreigabe. |

### Abhängigkeiten außerhalb von Prisma

| Was Kaleido liefert | Welches Prisma-Paket darauf wartet | Was bis dahin gilt |
|---|---|---|
| Kaleido-SDK für die Meldung gelesener Verträge, Felder, Typen und Werte | Paket 1 für den ersten Vergleich mit echten Plugin-Meldungen, Paket 5 für alle Leserprofile | Bei einem bekannten Plugin ohne Meldung gilt „Unvollständig beurteilbar“. Benni kann nach sichtbarer Begründung aktivieren. Unbekannte HA-Leser allein ändern bei gleichem Typ und Wertebereich die Prüfstufe nicht. |
| Gemeinsamer Formularbaustein im Kaleido UI Kit | UX-Grundpaket und Paket 6 für die endgültigen automatischen Masken | Paket 1 nutzt die schlichte Übergangsmaske. Die gemeinsame Maskenabnahme bleibt offen. |
| Vollständige Spiegelung der Prisma-Oberfläche in [Kaleido](https://github.com/Levtos/kaleido/issues/16) | Paket 6 für die gleichwertige Bedienung an beiden Einstiegen | Der direkte Prisma-Zugang bleibt verfügbar. Die Abnahme der Spiegelung wartet. |
| Gemeinsame Isolationsschicht aus [Kaleido #12](https://github.com/Levtos/kaleido/issues/12) | Paket 4 für die abgeschotteten Python-Arbeiter | Ohne geprüfte Schicht bleibt Python gesperrt. YAML und die übrigen Verträge laufen weiter. |

Für 2.0 soll Kaleido die gemeinsame Isolationsschicht verantworten und als eigenes Paket in [Levtos/kaleido](https://github.com/Levtos/kaleido) versionieren. Beide Apps binden beim Imagebau eine festgelegte, geprüfte Paketversion ein und betreiben ihre Prozesse unabhängig. Prisma ändert dafür keinen Kaleido-Code.

### Wann das Ziel nachgewiesen ist

**Drei verpflichtende Abnahmefälle.** Jeweils auf demselben unveränderten Image ohne Prisma-Release, Neubau der Oberfläche oder Bearbeitung des Kerncodes. Die Uhr läuft für jeden Fall von „Datei wählen“ bis zur ersten erklärten Antwort am konkreten Vertrag. Ziel **höchstens zehn Minuten pro Fall**. Die vorbereitete Datei, passende vorhandene Quellen und die mitgelieferten Bibliotheken sind der Ausgangspunkt. Zuordnung, Prüfzeit, Vorschau, nötige Freigabe und Aktivierung zählen mit. Es darf keinen vorab eingerichteten Zieleinsatz geben.

| Fall | Was neu hinzukommt | Nachweis an der ersten Antwort |
|---|---|---|
| 1. Tagesphase mit 24 statt 12 Phasen | Ein vollständiger Bauplan aus einer Datei wird ein neuer auswählbarer Typ. | Beide Verträge liefern nebeneinander erklärte Antworten. Der bisherige Leser erhält unverändert den alten Wertebereich. Die nächste Grenze wird ohne neue Messung ausgewertet. Das Überschreiben des alten Bereichs als Gegenprobe ist geschützt. |
| 2. Zusätzlicher Medienzustand | Eine Datei definiert einen weiteren Vertrag, der aus vorhandenen Quellen einen neuen Medienzustand ableitet. | Der neue Zustand, die entscheidenden Quellen, Güte und Version sind erklärt. Bestehende Verträge bleiben unverändert. Ein fehlender entscheidender Eingang ist nachvollziehbar. |
| 3. Eigenes Python-Werkzeug | Eine Datei ergänzt etwa eine Taupunktrechnung. Ein Bauplan kann sie sofort aus der Auswahl verwenden. | Vor der Verwendung „0 Verträge betroffen“. Danach zeigt der Vertrag Eingänge, Einheit, Werkzeugfassung und Ergebnis. Eine absichtlich fehlerhafte Probe lässt den Kern und unabhängige Werte weiterlaufen. |

**Wiederholbarkeit der Bedienung.** Alle drei Fälle einzeln protokollieren. Zusätzlich zehn Durchläufe mit vorbereiteten Dateien, je fünf mit YAML und Python, davon mindestens die Hälfte ohne technische Hilfsmittel in der App. Ziel in wenigstens neun Fällen höchstens zehn Minuten, bei einfachen Vorlagen fünf. Jeden Ausreißer einschließlich Wartezeit und Ursache berichten. Entwicklungszeit eines neuen Algorithmus getrennt nennen.

**Größe und Reaktionszeit.** Kleinen Referenzbestand, 1.000 Fassungen mit 500 Verträgen sowie das Doppelte mit identischer lokaler Änderung vergleichen. Ausweisen, wie viele Verträge direkt und über andere betroffen sind. Kleine Änderung bedeutet ein Werkzeug, ein Verbraucher, höchstens zehn Folgewerte und kleine Beispiele. Je 100 Vorgänge messen, 95 von 100 sollen die Ziele der Eingangstabelle erreichen. Listenöffnung bis zur ersten bedienbaren Auswahl, Speichern bis zur Quittung, Vorschau bis zur vollständigen Folgenliste und Wechsel ab Bestätigung messen. Längere Wiederholungen getrennt mit Fortschritt und Abbruch. Bei gleichem betroffenen Ausschnitt darf der Aufwand im Schreiber nicht mit dem ganzen Bestand wachsen. Eine Änderung an allen Nutzern darf entsprechend länger dauern.

**Schutz geht vor Tempo.** Gegen denselben Haushalt ohne laufende Probe vergleichen. Kalter Start, Ereignisschwall, langsame Datenbank, verlorene Verbindung, volles Laufwerk, klemmendes Werkzeug, gleichzeitiger Import und Fristablauf gehören in den Versuch. Schreiberwartezeit, Rückstand, längste Fristverspätung, Prozessspitzen, HA-Reaktionszeiten und tatsächliche Ausfälle offenlegen. Ein verfehltes Zeitziel führt zur Untersuchung. Ein durch Prisma blockiertes HA, unkontrolliertes Speicherwachstum, eine verlorene bestätigte Änderung, eine doppelte Aktion oder ein fälschlich als frisch ausgegebener Wert sperrt die Betriebsfreigabe.

**Was die Freigabe sperrt.** Nur Fehler bei Korrektheit oder Stabilität sperren die Freigabe. Dazu zählen fehlende Pflichtfunktionen, verletzte Zugriffs- und Isolationsgrenzen sowie die oben genannten Ausfälle. Ein verfehltes Zeit- oder Größenziel allein löst eine Untersuchung aus und sperrt kein Release. Das gilt ausdrücklich für zehn Minuten je Beispiel, Sekundenwerte, 9 von 10 und 95 von 100 Versuchen. Die drei Beispiele müssen funktional bestehen. Die sechsmonatige Beobachtung misst das Ziel im Betrieb und ist keine Wartefrist für die Veröffentlichung.

**Langer Betrieb.** Zuerst mindestens sieben Tage Dauerlast und ein beschleunigtes Kalenderjahr mit Zeitwechseln, Lücken und wiederholten Neustarts. Anschließend auf der freigegebenen Version sechs echte Kalendermonate beobachten. Täglich Bereitschaft, Fehler je Ausführer, unerwartete Neustarts, Datenlücken, Speichertrend, Warteschlangen, Fristen, Wiederholungen und Rückwege zusammenfassen. Kein ausuferndes Dauerprotokoll privater Werte. Fehlende Beobachtungszeit ist kein grüner Nachweis.

Ein absichtlich fehlerhafter Testfall mit korrekt isolierter Ausgabe ist ein bestandener Schutztest. Echte Werkzeugfehler, fehlerhafte Eingangsdaten, HA-Ausfälle und Prisma-Fehler getrennt zählen und sichtbar lassen. Jede unerwartete Fehlfunktion im abgenommenen Umfang bricht den Nachweis „fehlerfrei“ für den betroffenen Stand ab. Nach Korrektur beginnt dessen Zeitraum neu. Kernwechsel beginnen einen neuen Versionsnachweis. Ein regulärer Werkzeugwechsel ohne Fehler unterbricht die Beobachtung des Kerns nicht. Sicherheitskorrekturen haben Vorrang vor einer langen Statistik.
