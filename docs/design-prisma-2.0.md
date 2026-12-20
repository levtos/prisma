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
