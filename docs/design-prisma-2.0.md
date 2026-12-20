# Prisma 2.0 · Design zu #303

## 1. Verständnisprotokoll

### Das baust du

Du kannst einen Tag mit 24 Phasen aus einer Datei anlegen. Dein Tag mit zwölf Phasen läuft weiter.

### So fühlt es sich für Benni an

Du wählst die Quellen aus. Du siehst vor dem Wechsel, wer andere Antworten bekäme. Du kannst beide Antworten öffnen und nachlesen, warum gerade diese Phase gilt. Du kannst später eine frühere Fassung wählen.

### Das passiert im Hintergrund

Prisma probiert deine Änderung getrennt aus. Speichern allein ändert noch keine Antwort. Erst beim Wechsel übernimmt Prisma die geprüfte Auswahl zusammen. Eine fehlerhafte Rechnung darf das Haus nicht ausbremsen.

### Was es NICHT ist

Prisma schaltet keine Geräte. Es beobachtet keinen Dateiordner. Ein Rücksprung schreibt deine Geschichte nicht um.

### Abweichungen vom Lastenheft

keine

## Lesepfad

2. [Gespeicherte Erweiterungen und getrennte Ausführung](adr/0037-gespeicherte-erweiterungen.md)
3. Datei, Anschluss und Speicherung
4. Prüfung und Wechsel
5. Schutz auf dem Ziel
6. Baufolge
7. Nachweise und Last
8. Bibliotheken und Aufnahme

Es gelten das [Lastenheft 2.0](lastenheft-prisma-2.0-werkzeugkasten.md) und nachrangig das [UX-Lastenheft](ux/lastenheft-prisma-ux.md). Alle folgenden technischen Festlegungen sind Entwurf für das Review.

## 3. Austausch und Datenhaltung

### Referenz für `interface: 1`

UTF-8, ein YAML-1.2-Dokument im JSON-Grundschema, nur eindeutige Textschlüssel. Vor Aufbau im Ereignisleser auf 1 MiB, Tiefe 32, 16384 Knoten, je Liste 1024 Elemente begrenzen. Tags, Aliase, Anker, Merge, implizite Datumswerte, fremde Felder und entfernte Verweise ablehnen. Gleicher Parser für alle Eingänge. Kennungen folgen `[a-z][a-z0-9_]{0,63}`, Versionen sind positive ganze Zahlen. Jeder Fehler liefert Code, JSON Pointer und deutsche Hilfe.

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
    fraction: {expr: "elapsed(start, now) / elapsed(start, end)"}
    phase: {expr: "1 + floor(fraction * 24)"}
    next_change: {expr: "interpolate_time(start, end, phase / 24)"}
    progress: {expr: "round(fraction * 100, digits)"}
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

Die Reihenfolge der Schlüssel ist beliebig. Der Übersetzer sortiert Schritte nach Abhängigkeiten, prüft die Wachen in Listenfolge und bindet `return` an gleichnamige Ausgaben. Brüche bleiben hier bis zur Ausgabe rational, `floor` rundet ab, `round` zur nächsten Zahl mit gerader letzter Stelle bei Gleichstand. `interpolate_time` rundet die nächste Grenze auf die erste erreichbare UTC-Mikrosekunde auf. So springt die Uhr auch bei ungerader Spanne weiter. Vor Beginn unbekannt mit Frist am Beginn. Ab Ende keine Frist. Die Folge verwendet beim zweiten Neustart die aktuelle Uhr, keinen nachgeholten alten Wert.

### Werkzeugdatei

`kind: tool` verlangt zusätzlich `category` aus §3 des Lastenhefts. Dieselben Blöcke gelten für YAML-Werkzeuge. Ein leerer Zustand ist `{}`, ein rein aufgerufenes Werkzeug hat `schedule: {}`. Der Kopf einer UTF-8-Datei beginnt in Zeile eins. Bis zur zweiten Markierung exakt ein Präfix `# ` entfernen, fehlenden Abschluss ablehnen. Alles danach bleibt beim Einlesen Text.

```python
# --- prisma
# kind: tool
# category: calculation
# id: double_value
# interface: 1
# version: 1
# origin: local
# text: {name: "Verdoppeln", description: "Du erhältst das Doppelte.", help: "Wähle eine Zahl.", diagnosis: "Du erhältst {result}.", unavailable: "Prüfe deine Zahl."}
# inputs:
#   value: {type: integer, minimum: 0, maximum: 10, required: true, quality: valid, label: "Zahl", help: "Wähle null bis zehn."}
# settings: {}
# outputs:
#   result: {type: integer, minimum: 0, maximum: 20, label: "Ergebnis", help: "Hier siehst du das Doppelte."}
# requires: {python: 1}
# cost: small
# compute: {entry: evaluate}
# state: {}
# schedule: {}
# tests:
#   cases:
#     - {case: normal, input: {value: 3}, expect: {status: valid, result: 6}}
#     - {case: boundary, input: {value: 10}, expect: {status: valid, result: 20}}
#     - {case: missing, input: {value: null}, expect: {status: unknown, reason: input_unavailable}}
# --- end
def evaluate(call):
    return {"outputs": {"result": 2 * call["inputs"]["value"]["value"]},
            "used": ["value"]}
```

Pflichtwerte fehlen vor Eintritt in die Funktion bereits im Kern als Fehlerfall. Tests erben feste Uhr (ohne Zeitbezug Unix-Epoche), gültige Güte für gesetzte Werte und Vorgaben. `null` simuliert fehlenden Eingang. Der Testadapter vergleicht benannte Erwartungen nach Kernprüfung. Fehlende Normal-, Grenz- oder Fehlerprobe sperrt, ebenso fehlende Folge mit Frist, Neustart und Lücke bei Zustand.

### Sprachneutraler Vertrag

Lokaler JSON Schema 2020-12 Dialekt für Nutzdaten. Zulässig sind `type`, `properties`, `required`, `additionalProperties: false`, `items`, `minItems/maxItems`, `minLength/maxLength`, `minimum/maximum`, `enum`, `const`, `format`, `$defs` und azyklische lokale `$ref`. Keine implizite Konvertierung. Objektfelder geschlossen, Listen und Texte mit Obergrenze, Ganzzahlen innerhalb ±(2^53−1), Zahlen endlich binary64. Dezimaltexte mit festem Maßstab und Präzision, Punkt, ohne Exponent, führende Zusatznullen oder negatives Nullzeichen. `instant` als RFC3339 mit Offset, normalisiert UTC mit sechs Nachkommastellen, `date` als gültiges YYYY-MM-DD, `duration` als ganze Mikrosekunden. Auswahl über eindeutige gleichartige Werte. Fehlend über abwesenden Schlüssel oder Status ohne Wert, leer nur bei erlaubter Länge null. Null im Initialzustand bedeutet ungesetzt.

Der Compiler trennt Bedienmetadaten und semantische Zusätze (Einheit, Bezug, Maßstab, Rundung, Toleranz, Bereich) von der Struktur. `range` erlaubt in v1 das Intervall `(now,end]` mit gebundenem Eingang. Einheitengleichheit vor Vergleich, explizite Umwandlung sonst. Standard exakt, tolerierte Zahlen nur mit erklärter absoluter Abweichung. Lokale Bezeichnungen und Hilfe für jedes sichtbare Feld, Platzhalter nur für benannte Werte. Fehlende Maske oder Diagnose sperrt die Freigabe.

```ebnf
expr    = conjunction, { "or", conjunction } ;
conjunction = test, { "and", test } ;
test    = sum, [ ("=="|"!="|"<"|"<="|">"|">="|"in"), sum ] ;
sum     = product, { ("+"|"-"), product } ;
product = unary, { ("*"|"/"), unary } ;
unary   = ("-"|"not"), unary | atom ;
atom    = literal | name, [ "(", [expr, {",", expr}], ")" ] | "(", expr, ")" ;
```

JSON-Literale nur skalar ohne null. Namen wie Kennungen, reservierte Wörter ausgeschlossen. Linksassoziativ, Leerraum trennt Token, längster Treffer. `require` und `expr` verwenden dieselbe Grammatik. Nur deklarierte Symbole und versionierte Operationen. `elapsed` liefert Mikrosekunden, weitere feste Operationen wie `contains`, `concat`, `lookup`, `select` auf typisierten Argumenten. Langform `{op: "lt", args: [{ref: start}, {ref: end}]}` entspricht `start < end`. Kein Attributzugriff, keine Schleifen im Text. Baum und Original speichern. Vorab Summe der Knotenkosten inklusive maximaler Listenlängen und verschachtelter Aufrufe auf 100000 Einzelschritte begrenzen, zur Laufzeit mitzählen. Division durch null und Überlauf ergeben `evaluation_error`.

### Aufruf v1

Ein Auftrag pro Kind, zwei unidirektionale Rohre. Vier Byte Länge in Netzwerkreihenfolge vor UTF-8-JSON, vor Allokation prüfen (Auftrag bis 2 MiB, Antwort bis 256 KiB). Keine Objektserialisierung der Laufzeit. Vertrauenswürdiger Starter bindet Quelltext und Manifest nach Digest. `evaluate(call)` erhält nur die Nutzlast.

```text
call = {interface, run_id, generation, sequence, now, zone,
        inputs: {role: {status, quality, reason, value?, unit?, observed_at,
                         received_at, evidence_ids, sequence}},
        settings, state, versions: [{id, version, digest}], budget}
result = {outputs: {name: value}, used: [role], state?, next_due?, details?}
       | {error: {code, used: [role]}}
```

Der Adapter ordnet Antworten über seinen Kanal dem Lauf zu. Er verwirft veraltete Generationen, Zusatzbytes, fremde Felder und unbekannte Fehler. Der Kern prüft Größe, Typen, Grenzen, Einheit, zulässige Zukunftsfrist und Zustandsfelder vor Übernahme. Er berechnet Güte und Herkunft je Ausgabe aus dem Entscheidungsbaum, bei undurchsichtiger Rechnung aus allen übergebenen Eingängen. `used` darf nichts davon entfernen. Keine abgeleitete neue Messzeit. Ein anderer Ausführer muss dieselben Vektoren bestehen und erhält eine eigene Implementierung für dieselbe fachliche Schnittstelle.

### PostgreSQL und Weg von 1.3.0

Neue Tabellen im bestehenden Schema, UUID als Schlüssel, Zähler bigint, Zeiten timestamptz, strukturierte Nutzlasten jsonb. Klammern nennen Schlüssel. FK auf stabile IDs, Löschregel RESTRICT für lebende Abhängigkeiten. Große Texte getrennt abfragen.

| Relation | Inhalt und Invariante | Übernahme |
|---|---|---|
| `draft(id)` | owner, base_revision, base_version, edit_no, source, errors. Update nur mit passendem edit_no | vorhandene Entwürfe im alten Format referenzieren, erst bei Bearbeitung verlustfrei übersetzen |
| `version(id)` | kind, logical_id, version_no eindeutig als Tripel, source text, tree, schema, origin, digest, manifest. Keine Updates | unveränderte Bestandsbeschreibung als interne Referenz mit Format 1.3.0 erfassen, feste Zweige weiter betreiben |
| `binding(contract_id, port)` | version_id, settings, sources, generation, state_ref, row_version | bestehende Identitäten, Bindungen und Speicherplätze übernehmen, keine erneute Initialisierung |
| `probe(id)` | draft_id, edit_no, snapshot, selection, effects, reader_digest, verdict, principal, expires_at, plan_digest | leer starten, keine erfundenen Verlaufsdaten |
| `change_receipt(request_id)` | actor, request_digest, revision eindeutig, old_refs, new_refs, inverse, effects, reason, committed_at, ai. Index auf ai und Zeit | bisherigen Revisionskopf fortsetzen, alte Historie lesbar lassen, keine rückwirkenden KI-Buchungen |
| `dependency(target_id, owner_id, port, kind)` | Rückindex auch für Leser, Zustand und Rückwege, zusätzlicher Index ab owner_id | aus vorhandenen expliziten Referenzen aufbauen, gegen Vorwärtslauf vergleichen, fehlende Meldungen offen lassen |

Versionstext bytegetreu erhalten, für Prüfsummen SHA-256 über längengerahmte Originalbytes und kanonisch sortiertes Sperrmanifest der transitiven Fassungen. Gleiche Kennung und Nummer mit anderem Inhalt sperren. Zyklen, Doppelziele und unbekannte Pflichtmerkmale vorab verwerfen. Vorzustand ist die einzige erlaubte Rückkante.

Migration additiv unter exklusiver Migrationssperre. In wiederaufnehmbaren Blöcken nach stabiler ID füllen, Fortschritt mit jedem Block sichern, bei stillstehendem Schreiber Rest abgleichen. Anzahl, Zuordnung, Zustandsfingerabdruck, Fristen und Reihenfolge gegen Ausgangsstand prüfen, erst dann Speicherrevision freigeben. Bei Fehler alten Stand unverändert weiterverwenden. Vor erstem neuen Schreiben alten Startpfad sperren. Danach Rückweg gemäß ADR 0037. Keine historische Quittung als lebenden FK auf löschbaren Text modellieren, Kennung und Digest als Beleg erhalten.

## 4. Von „Auswirkungen zeigen“ bis zur Quittung

### Ein Dienst für alle Zugänge

Die Verwaltung handelt `extensions.v1` zusätzlich zu `X-Authoring-Protocol: 2` aus. Bestehende Vorbedingungen bleiben. Unbekannte Pflichtmerkmale scheitern vor Verarbeitung. App und `prisma extension <action>` senden `POST /management/extensions/v1/{action}`, MCP `extension_<action>` übersetzt in denselben Aufruf. Kein eigener Datenbankzugriff oder Serverpfad.

| Recht | action | Rückgabe |
|---|---|---|
| read | list, show, uses, explain, query, receipt | Seite mit Cursor, freigegebene Projektion oder eigene Quittung. query bindet Parameter einer gespeicherten Sicht |
| draft | create, edit, import, export | Entwurfsnummer und Zähler oder geprüftes Paket ohne lokale Bindungen |
| prepare | check, test, simulate, replay, preview, stage | Befund, Vergleich oder gespeicherte Vorlage zur Entscheidung |
| switch | activate, rollback | bestehende oder neue Quittung, sonst begründete Sperre |

Eingang `{request_id, base_revision, edit_no?, target, source?, selection?, plan_id?, plan_digest?, reason?, dry_run?}`. Antwort `{revision, verdict, issues:[{code,path,message}], effects, plan_id?, plan_digest?, expires_at?, receipt_id?}`. 403 bei fehlendem Recht, 409 bei geänderter Basis, 422 bei fachlichem Fehler, 429 mit nächster Zeit bei ausgeschöpftem Limit. Lange Vergleiche liefern 202 mit Auftragskennung für Fortschritt und Abbruch. `--dry-run` bzw. `dry_run:true` erzwingt die volle Vorschau ohne Änderung von Entwurf, Wahrheit, Befehlen oder KI-Zähler. Auch ungespeicherte Eingabe funktioniert über einen unveränderlichen Prüfschnappschuss (draft_id optional). Einzeltests ersetzen nie die Vorschau.

### Vorbereitung außerhalb des Schreibers

1. Rechte, Form, vollständige Rollen und Ressourcen prüfen. Fehlende Pflichtbindung sperrt. Bei gebundener ausgefallener Quelle deren Ausfall erklären. Fassungen einschließlich Ausführer fixieren. Rückindex in konsistentem Lesestand ablaufen, jeden Nutzer einmal zählen, alle Wege zeigen. Hinzufügen und Umstellen trennen. Alle betroffenen Verträge vorwählen, gekoppelte Gruppen nur gemeinsam abwählen. Jede neue Auswahl neu prüfen.
2. Alle Beispiele aller betroffenen Fassungen ausführen. Jetzt mit derselben Uhr, denselben Beobachtungen und isolierten Zustandskopien vergleichen. Ohne Nutzer „0 Verträge betroffen“ plus Beispieldaten, bei Erstanlage „Bisher keine Antwort“. Wiederholung aus vorhandenem Rohverlauf gemäß `raw_days` (1 bis 3650), ohne zweite Aufzeichnung. In Blöcken zu 256 Ereignissen beide Seiten in Annahmefolge fortschreiben. Nur belegte Startzustände, Reihenfolge, Versions- und Zeitbezüge ergänzen. Zusammenfassungen oder fehlende Bilder als Lücken mit Zeitraum ausweisen.
3. Je Zweig alt und neu mit Wert, Güte, Grund, Herkunft, Frist, Übergängen, Last und Feldänderungen zeigen. Beabsichtigte Unterschiede begründen. Leserregister nach Vertrag, Feld, Vertrags- und Leserversion mit Typ, Einheit, erlaubtem Bereich und Leerwertregel führen. SDK-Meldungen und HA-Ausgabeprofile gegen die gesamte mögliche Ausgabemenge prüfen. Inkompatible Leser geprüft umziehen oder am alten Vertrag belassen, sonst sperren. Standard ist ein neuer Vertrag daneben. Unbekannte HA-Leser bei gleichem Typ und Bereich nur erwähnen. Bereichserweiterung auch bei noch nie beobachtetem Wert schützen und Unsicherheit zeigen.
4. Sortierte Mengen für Versionen, Leser, betroffene Plätze samt Generation, Aktion, Ziel, Rückweg und explizit leere Mengen bilden. In nummerierten Blöcken mit je höchstens 256 Einträgen materialisieren. Pro Plan maximal 65536 Einträge und 16 MiB Metadaten als technische Startgrenze. Bei Überlauf vollständig ablehnen, keine automatische Teilung. Der Digest bindet Inhalt, Auswahl, Ausgangsrevision, Objektstände und Folgen an den authentifizierten Zugang für **15 Minuten**. Keine Rohhistorie im Plan.

| T14 in absteigender Priorität | Entscheidung in „Wartet auf dich“ |
|---|---|
| Fehlgeschlagen | Form-, Test-, Schutzfehler oder Konflikt. Niemand kann übernehmen. Fehler beheben und neu prüfen |
| Unvollständig beurteilbar | Verlauf, Zusatzangaben oder aktuelle Meldung eines bekannten Plugins fehlen. Du siehst die konkrete Lücke und kannst mit einem Klick übernehmen |
| Grün | Ungeschützt mit freigegebenem Schlüssel und Platz selbständig möglich. Geschützt nur mit deinem Klick |

Bei Übergabe an dich bindet der Dienst deine authentifizierte Bestätigung an genau die angezeigte Vorlage und ihren Urheber. Er validiert sie erneut. Keine Übertragung des Schlüssels. Änderung, Widerruf oder Ablauf entwertet die Bestätigung.

### Geordneter Abschluss

Der Schreiber prüft im selben Transaktionskontext zuerst Zugang und vorhandene `request_id`. Gleicher Urheber und identischer Anfragedigest ergeben denselben Beleg, andere Nutzlast einen Konflikt. Danach Revisionskopf und Rechtezeile sperren, Zeit, Plan, Rollen, Schutz, Empfänger und Budget erneut lesen. Aktuelle betroffene Kanten und Platzmengen indexgestützt exakt vergleichen. Ein anderer Platz bei gleicher Anzahl ergibt `activation_effects_conflict`. Strukturänderung erzwingt neue Vorschau. Bewegliche Zähler allein invalidieren nichts. Den geprüften Zustandsoperator auf den jüngsten kompatiblen Stand anwenden, bei veränderter Wirkung abbrechen.

Nur betroffene Bindungen, Rückindex, Zustände, Fristen, inverse Schritte, Protokoll, KI-Buchung und Quittung gemeinsam mit genau einer Revision schreiben. Keine Gesamtkopie, externe Arbeit oder Netzwartezeit in der Transaktion. Vor Commit bleibt alles alt. Danach einen unveränderlichen Generationszeiger tauschen, bis zur ersten Rechnung mit neuesten Messungen ausstehend anzeigen. Alte Ergebnisse verwerfen. Nach Absturz aus Revision und Beleg rekonstruieren, Ausgabe über eindeutige Ereignisnummer deduplizieren. Bei Verbindungsverlust zuerst `receipt` abfragen.

### Rückweg und Schutz

Freie Wahl v3 → v1 → v2 erzeugt je einen neuen geprüften Wechsel. Gesamtstände dienen dem Vergleich. Unveränderte Plätze mit gleicher Identität und Semantik behalten, sonst geprüften Umzug samt Gegenrichtung verwenden. Keine alte Uhr, abgelaufenen Fristen oder verbrauchten Ereignisse wiederbeleben. Ohne Rückweg normalen Sprung sperren, Verlust je Platz zeigen und nur getrennte geschützte Neueinrichtung anbieten. Aus einer Fassung entsteht ein eigener Entwurf mit nächster freier Nummer. Nur du löschst nach sichtbarer Verweis- und Verlustprüfung und sicherer Umstellung aller Nutzer. Keine automatische Löschung von Fassungen oder benötigten Rückwegen. Bei Platzdruck warnen, abgelaufene Probedaten getrennt bereinigen.

Schreibzugang anfangs aus. CLI und MCP mit eigenen aufgabenbezogenen Schlüsseln, einmalige Anzeige, geschützter lokaler Transport, Ablage im Systemschlüsselspeicher, serverseitig nur Prüfwert. Keine Weitergabe, Argumente, Logs oder Exporte. Rotation mit ausdrücklich gewählter Überlappung bis maximal 15 Minuten. Sperre sofort für alle Zugriffe, „nur bereitstellen“ entzieht auch offenen Aufträgen den Wechsel. Leseschlüssel bleiben lesend.

Nur du verwaltest Rechte, Schutz, Notbremse und Limit. Tatsächliche direkte und indirekte Wirkung einschließlich Import, Kopie und Rücknahme prüfen. Änderungen an eingebauten Typen, gelieferten Werkzeugen und deren Umzügen, markierten Objekten, Feldentfernung, Typ- oder Bereichswechsel, sonstiger Bedeutungsbruch ohne vollständigen Umzug, fehlender sicherer Rückweg und Löschen benutzter Fassungen schützen den ganzen Plan. Unveränderte Nutzung allein ist frei. Schutz kann keine harte Sperre aufheben.

Unter derselben Installationssperre erfolgreiche KI-Belege der letzten 60 Minuten zählen, linke Grenze offen. Standard 20 über alle Schlüssel und Transporte einschließlich Rücknahmen. Ein Gruppenwechsel zählt einmal. Rotation, Parallelität und Neustart ändern nichts. Bei vollem Fenster Vorlage mit frühestem freien Zeitpunkt behalten, nie automatisch starten. Probe und dein Eingriff bleiben möglich. „Durch KI-Zugang“ zeigt Schlüsselname, Zeitpunkt, Verträge, Fassungen vorher und nachher, Grund und Quittung. Vorbereitung und deine Freigabe getrennt zeigen. Keine Eingabedaten oder Programme protokollieren.

## 5. Nachweis der Isolation auf dem HA-Ziel

[Levtos/kaleido#33](https://github.com/Levtos/kaleido/issues/33) liefert aus #12 ein versioniertes Paket für Prozessgruppen, Kanalüberwachung, Messung, unabhängigen Wächter und Neustart. Im Image auf Version und Prüfsumme festlegen. Jede App betreibt ihre Prozesse selbst. Prisma ergänzt Profilwahl, restriktive Filter, Zustandsreinheit und Ergebnisprüfung. Keine Änderung in Kaleido. Das Folgende ist ein Prüfauftrag für Paket 0 und 4. Die Verfügbarkeit auf HA ist offen.

### Startprotokoll

1. Im unveränderten HA-App-Profil einschließlich AppArmor die tatsächliche Architektur, Image-, Kernel-, Paket- und Profilversion erfassen. Der Wächter bleibt außerhalb der Arbeitsgruppe. Vor jedem Start eine untergeordnete [cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html) im delegierten Teilbaum anlegen. Schreibbarkeit und Rücklesewerte für `memory.max`, `memory.swap.max=0`, `memory.oom.group=1`, `pids.max`, `cpu.max` sowie Gruppenabbruch über `cgroup.kill` prüfen. Ohne wirksame Delegation keine Freigabe dieses Entwurfs. Kein privilegierter Container. Adressraumgrenze oder nachträgliche RSS-Messung allein reichen nicht.
2. Vertrauenswürdige Basis bereits begrenzt starten. Eigene unprivilegierte UID und GID, Zusatzgruppen und Fähigkeiten entfernen, leere Umgebung mit festen Einthread-Einstellungen, kein Benutzerpfad. Geerbte Handles schließen, nur eigene Rohre für den Auftrag lassen. `no_new_privs` setzen. Keine Beschreibungen, Daten oder Programme des Haushalts in der Basis. Nur das unveränderliche Bibliotheksprofil laden. Einthreadigkeit vor Erzeugen eines Kindes belegen. Bei unsicherem nativen Fork frischen isolierten Prozess verwenden.
3. Vor fremdem Text Kind an einer Startbarriere in eigene begrenzte Gruppe übernehmen, Zugehörigkeit prüfen. [Landlock](https://docs.kernel.org/userspace-api/landlock.html) per ABI-Abfrage testen, für dieses Profil mindestens ABI 3 einschließlich Truncate. Alle vom Ziel unterstützten Dateirechte behandeln, nur Lesen und Verzeichnissuche auf benötigten unveränderlichen Laufzeitpfaden erlauben. Keine Schreibfreigabe. Arbeitsdaten ausschließlich im begrenzten RAM, Dateigröße und Core-Dumps auf null. Keine offenen Verweise auf App, Geräte, Prozessdaten oder fremde Dateien.
4. Architekturgebundenen [seccomp](https://docs.kernel.org/userspace-api/seccomp_filter.html)-Filter im Kind laden. Standard verweigern, fremde ABI beenden. Nur geprüfte Laufzeitaufrufe für Speicher ohne neue ausführbare Seiten, Signale, Synchronisation, Ende und benötigtes Lesen zulassen. Öffnen nur lesend unter Landlock, Schreiben nur auf Antwortrohr. Kein Netz einschließlich lokaler Sockets, Prozess- oder Threadstart, exec, ptrace, Mount, Gerätezugriff oder io_uring. Erst nach bestätigtem Filter und Grenzen Auftrag freigeben. Dieselbe Grenze für Syntaxprüfung, Beispiele, Importtests und Live-Rechnung. Keine Installation oder Nachladung.
5. Ein aktiver Auftrag je Installation. Kleine Klasse zunächst 1 CPU-Sekunde, 3 Sekunden Gesamtfrist ab Einreihung einschließlich Kaltstart, 128 MiB je Prozess, 256 KiB Ausgabe. Ein Prozess je Kindgruppe, Basis separat begrenzen und gemeinsam unter das reservierte Gesamtbudget stellen. CPU-Kontingent auf einen Kern, kumulativ per `cpu.stat` und `RLIMIT_CPU` begrenzen. Externer monotoner Timer, Bytezähler vor Dekodierung. Große Klasse nur nach Reservebeleg, versuchsweise 512 MiB und 10 Sekunden gesamt, seltener geplant. Kein Anheben durch das Werkzeug.
6. Bei Überschreitung ganze Arbeitsgruppe stoppen, Rohre schließen, Kinder einsammeln, `populated=0` und Speicherfreigabe prüfen. Bei unklarem Aufräumen sperren. Jede Rechnung in frischem Kind. Basis nach 500 Aufträgen, anhaltendem Speicheranstieg, Grenzfehler oder Imagewechsel ersetzen. Ungenutzte Profile zuerst freigeben. Keine globale Änderung, Dateien, Eingaben oder Zufallszustände übernehmen. Systemuhr und Zufall sind keine zulässigen Fachquellen. Wiederholungen mit unerklärter Differenz sperren.

### Gegenproben und Betrieb

Beim Start und nach Imagewechsel harmlose Testdatei außerhalb der Freigabe, Schreibversuch, lokale Verbindung, zweiter Thread, CPU-Schleife, Wartefall, RAM- und Ausgabeüberschreitung getrennt prüfen. Erwartete Verweigerung bzw. Stopp samt Gruppenzähler, unversehrtem Wächter, laufender YAML-Antwort und anschließend sauberem Folgeauftrag belegen. Zwei widersprüchliche Eingaben und eine veränderte Modulvariable dürfen einander nicht beeinflussen. Bei Ausfall sofort Annahme schließen, Generation verwerfen, betroffene Verwendungen auflisten. „Python ist gesperrt. Du kannst deine anderen Verträge weiter nutzen.“ Fehlender Zielnachweis lässt 2.0 unvollständig.

Einzelfehler ergeben nur dort unbekannt. Drei gleichartige Fehler je Verwendung in fünf Minuten pausieren eine Minute. Danach eine Probe, bei Fehler Pause bis höchstens 30 Minuten verdoppeln. Erfolg oder geprüfter Wechsel löscht die Serie. Sperre und Restzeit dauerhaft halten. Gezielte Wiederprüfung unter denselben Grenzen. Unter Last zuerst Wiederholungen und Vorschauen pausieren, dann teure Hintergrundwerte begrenzen. Keine Flut unveränderter Meldungen. Quittungen, laufende Antworten und Fristen haben Vorrang.

## 6. Baufolge nach dem Design-Go

Alle Pfade relativ zu `src/core_contracts/`, außer `frontend/`, `tests/`, `docs/` und `wuschel/`. Neue Dateinamen sind Vorschläge für den Bau. Reihenfolge verbindlich von oben nach unten. Die b25-Importgrenzen gelten. Nur die Verdrahtung kennt konkrete Ausführer, Erweiterungen kennen weder Kernimporte noch einander. Nach jedem Paket gezielte Modul- und Vertragstests, Importgrenzen und CI mit Zuordnung zur Revision festhalten. Keine eigene Zwischenversion 1.4.0.

### 0 · Entscheidungen und Nachweise (M)

Nach Review und Go ADR-Status klären, `docs/architecture/extensions-v1.md`, `tests/fixtures/extensions/` und `tests/isolation/` anlegen. Schema, Fehlerkatalog, Bedrohungsmodell, Prüfuhr und gemeinsame Vektoren aus §3 festschreiben. Auf freigegebenem Testziel §5 einschließlich Ressourcenentzug belegen, Messbasis ohne Probe sichern. Mit Kaleido #33 Paketgrenze abstimmen. Fertig mit reproduzierbarem Zielprotokoll und negativen Kontrollen. Fehlender Schutz bleibt ein offener Befund vor großem Ausbau.

### 1 · Durchgängiger Bauplan (XL)

Nach 0. Erst die senkrechte Strecke für `contract_blueprint` und das erforderliche Formelprofil. Keine hart codierte Sonderbehandlung für 24. Änderungen in dieser Reihenfolge jeweils mit dem genannten Test einführen.

| Schritt und Dateien | Schnittstelle und Aufgabe | Nachweis in tests/ |
|---|---|---|
| 1a · `rules/blueprint.py`, `declarative_models.py` | `parse_blueprint(bytes) → source, model`, `compile_blueprint(model, registry) → tree, manifest`. Beispiel §3 als `fixtures/extensions/day_cycle_24.yaml`. Maskendaten durch denselben Compiler | `test_blueprint.py` prüft Baumgleichheit, Mehrfachschlüssel, Alias, ungültige Einheit, Kreis, Tiefe, fehlende Hilfe, nicht gebundene Namen |
| 1b · `schema.py`, `persistence.py`, `object_migration.py` | Tabellen §3 additiv, `save_draft(expected_edit_no)`, `freeze(manifest)`, `find_users(version_id)`. Getrennte Listenspalten ohne Quelltext | `test_extension_store.py` mit PostgreSQL aus leerem und 1.3.0-Stand, abgebrochenem Backfill, parallelem Bearbeiten, identischer und widersprüchlicher Wiedereinfuhr |
| 1c · `declarative.py`, `runtime.py`, `wiring.py` | generischen Typ registrieren, `evaluate(tree, call)` rein aufrufen, Kandidat über bestehenden Qualitätsweg. Eigene Bindungen für Beginn und Ende, Vorgabe für Stellen, Platz für letzte Phase, Frist an Generation binden | `test_blueprint_runtime.py` führt alle Fälle und Folge aus §3, zusätzlich vor Beginn, ungerade Dauer, geänderte Grenzen, unabhängige zwölf Phasen und verspätete Antwort aus |
| 1d · `management.py`, `authoring.py`, `security.py` | `prepare_change(snapshot, selection)`, `commit_change(plan, principal, request_id)` mit vollständigem §4 für diesen Typ. Leseradapter aus #33 an Testmeldung und echter SDK-Meldung prüfen | `test_blueprint_switch.py` prüft 0 Nutzer, gemeinsamen Erstwechsel, teilbare Auswahl, fehlende Meldung, Bereichsbruch, Platztausch bei gleicher Anzahl, Ablauf, Widerruf, verlorene Antwort und Rücksprung |
| 1e · `api.py`, `mcp_tools.py`, `tooling/extension_cli.py`, `portable.py` | Aktionen §4 auf denselben Dienst abbilden. Eigenes `extension_bundle` mit interface, manifest und entries aus Originaltexten, Prüfsummen, Hilfen, Beispielen, Abhängigkeiten und Umzügen. Keine Beobachtungen, Bindungen, Zustände, Protokolle, Binärdaten oder Schlüssel. Alte Paketart weist Code ab | `test_extension_transports.py` vergleicht normalisierte Ergebnisse und Rechte aller Wege. Paket in leerem Bestand mit anderen Quellen wiederholen, Konflikt und manipulierte Prüfsumme abweisen |
| 1f · `frontend/src/features/extensions/`, `frontend/src/App.tsx` | Übergangsmaske für Datei, Vorlagen und Felder, getrennte Tasten für Speichern, Auswirkungen und Aktivieren. Nach Freigabe Typ auswählbar, „Warum?“ mit Herkunft, Zwischenschritt, Fassung, Frist, Fehlerhilfe und Rückweg | `frontend/src/features/extensions/blueprint.test.tsx` plus Browserlauf von Datei bis Export, Abbruch lässt bisherige Antwort unverändert |

**Abschlussprobe.** Leere Registry neben bestehendem Zwölfertyp. Einlesen → „0 Verträge betroffen“ → als Typ freigeben → neuen Vertrag mit zwei Rollen anlegen → erneut prüfen → aktivieren. Bei 12:30 UTC Abschnitt 13 und 52 %, um 13 Uhr ohne Eingang Abschnitt 14. Den alten Leser ausdrücklich am alten Bereich prüfen. Zweite und dritte Fassung an getrennten Einsätzen testen und v3 → v1 → v2 vorführen. Dieselbe Belegfolge über App, CLI und MCP. Fertig mit sieben grünen Zellen der Bauplanzeile aus §7. Bis zur echten SDK-Meldung bleibt der Integrationsnachweis offen, bekannte Plugins ohne Meldung bleiben unvollständig beurteilbar.

### UX-Grundpaket · nach 1, vor den endgültigen Werkzeugseiten (XL)

`frontend/src/App.tsx`, `Workbench.tsx`, `index.css`, `components/` und `features/` integrieren den Formularbaustein aus Kaleido #33 mit zentralen Tokens gemäß control#17 und ADR 0001. Gemeinsames Feldmodell aus §3 für Hilfe, Einheit, Fehler am Feld und Fokus. Übergangsmaske ersetzen. Übersicht, Verträge, Quellen, Mailbox, Tagesphase, Änderungen und Einstellungen nach UX §§3–10 einschließlich Expertenbereich, Weckplanung und Jahresvorschau umsetzen. Unter 901 px Menüdialog, Überlauf unter „Mehr“, Zurück stellt Filter, Position und Fokus wieder her. Einzel- und Gruppenvergleich, Entwürfe, Gesamtstände und einzelne Fassungen trennen. Alte mehrdeutige Kalenderwörter lösen bis zu deiner Zuordnung weiter nur „frei“ aus. Keine Abwesenheit ableiten.

#250 über eigene Aktion „Kennung ändern“ mit Folgenliste, unveränderlicher interner Identität, kollisionsgeprüftem Alias, Historie, Verweisen und Übergang in `ha_projection.py`. Alte Projektion für bestehende Leser erhalten, keine doppelte Wahrheitsquelle. Interne Schlüssel und Rohdaten bleiben verborgen. UI und Testvertrag hier, gemeinsamer dauerhafter Identitätswechsel in 2. Browsermatrix aus UX §12 für #151 F01–F23, K01–K07, L01–L06, #294 U1–U3 und #295. Abschluss mit nachgewiesenen Dialogen, Abbruch, lokaler Rücknahme, Hell/Dunkel, Tastatur und wiederhergestelltem Fokus. Echten Umbenennungsdurchlauf in 2 erneut belegen.

### 2 · Speicherung, Wechsel und Eingänge (L)

Nach UX zuerst #258 durch Messung von Kopien, Statusabruf und Verzögerung sowie #269 durch Platztausch unmittelbar vor Commit für sämtliche Arten nachweisen. `persistence.py`, `object_migration.py`, `management.py`, `ha_projection.py` auf alle Rückkanten, Aliaswechsel und atomare Quittungen erweitern. `adapters/binary_input.py` nimmt für #273, #274 und #284 von HA oder Traber lokal autorisierte Quelle, Beobachtungsnummer, Zeit, Format, Größe und Ablauf an. Vor Übergabe komprimierte und entpackte Grenzen, Frische und Kapazität prüfen. Nur kurzlebige empfängergebundene Puffer, kein Pfad oder URL. Ablauf, Neustart und Widerruf entwerten sie. Keine Bilddaten in Historie, Export oder Log. Abschluss mit Konflikt-, Wiederanlauf-, Umbenennungs- und Lasttest ohne Gesamtkopie sowie Ablehnung beschädigter, doppelter, zu großer, alter und unberechtigter Eingänge.

### 3 · Auswertung (XL)

Nach 2 `runtime.py`, `declarative.py`, `quality.py` und Fristverwaltung erweitern. Kein Neubau ohne reproduzierbaren Grund. Platzschlüssel aus Vertrag, Einsatz, Schritt und Mitglied. Belegzeit, Beginn, Zustandsfassung, Semantik und Generation getrennt führen. Unveränderte Wirkung erhält absolute Fristen. Kürzung ab ursprünglichem Beleg, Verlängerung heilt keine Lücke. Bei neuer Deutung ohne Verträglichkeitsbeleg gezielt zurücksetzen. Eingänge gleicher Zeit vor Frist, Annahmefolge und Ereignis-ID dauerhaft sichern. Gruppen nur vollständig unter gemeinsamer Endfrist veröffentlichen. Abschluss mit Wiederanlauf- und Zeitvektoren §7, unabhängigen Zweigen und belegter Ablehnung später Ergebnisse.

### 4 · Python und Paketbasis (XL)

Nach 3 und versionierter Isolation aus Kaleido #33. `wuschel/Dockerfile`, Architektur-Locks, `adapters/python_worker.py`, `wiring.py` verbinden §3 mit §5. Profilwechsel, Kaltstart, warme Basis, Absturz und Grenzentzug im fertigen Image testen. Abschluss mit Zielbeleg, allen 78 Entscheidungen aus §8, Reserve-, Download- und Installationsbericht. Ohne Schicht bleibt Python gesperrt.

### 5 · Breite (XL)

Nach 4. `rules/`, `slots.py`, `validation.py`, `authoring.py`, `portable.py` und `tests/fixtures/extensions/` pro Gruppe aus §7 erweitern. Vorlagen, Ausgabeprofile, Erwartungen aller Leser über #33, Prisma-Anschlüsse #284 und #289. Pluginlogik bei Luma, Rückkanal bei Kaleido #24. Abschluss mit vollständiger Matrix einschließlich realer Leserprofile und Umzugstests.

### 6 · Werkzeugseiten und Zugang (L)

Nach 5 und UX. `frontend/src/features/extensions/`, `security.py`, `api.py`, `mcp_tools.py` und CLI vervollständigen. Werkzeuge, Editor, automatische Maske, Folgen, Warum, Versionen, „Wartet auf dich“, KI-Aktivierungen und Zugänge aus Lastenheft §5. Formularbaustein und vollständige Spiegelung einschließlich Dialogen, Rechten und Rückweg aus #33. Direkte Nutzung bleibt möglich. Abschluss mit Rechteparität, Notbremse, Rotation und moderierter Bedienprobe beider Einstiege. Kein bloßer Link als Spiegelnachweis.

### 7 · Ablösung (XL)

Nach 6. `extensions/`, `declarative.py`, `wiring.py`, `tests/equivalence/` und `docs/architecture/b25/grenzen.md` je Zweig nach §7 umstellen. Abschluss mit exakter Gleichheit, einem Erzeuger, geprüfter Rückrichtung und Architekturprüfung #137. Entfernung abgeschalteter Zweige im nächsten regulären Kern-Release vormerken.

### 8 · Betrieb (L plus Beobachtung)

Nach 7. `tests/load/` und `docs/operations.md` um Messläufe, Wiederherstellung, Versionswechsel und datensparsame Tagesberichte erweitern. Je Issue aus Lastenheft §10 Zuständigkeit, Fall, Commit, Lauf, Ergebnis und offene Fremdanteile festhalten. Technischer Abschluss nach Stabilitäts- und Korrektheitsnachweisen aus §7. Sechs Monate erst nach gesonderter Betriebsfreigabe beobachten.
