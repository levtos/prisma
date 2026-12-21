# Prisma 2.0 · Design zu #303

## 1. Verständnisprotokoll

### Das baust du

Du liest Werkzeuge aus YAML- oder Python-Dateien ein, setzt sie in einem Bauplan zusammen und wählst für deinen Vertrag die passenden Quellen aus.
Wie ein Anspitzer in der Schublade wartet ein unbenutztes Werkzeug auf seinen Einsatz – du siehst „0 Verträge betroffen“.

### So fühlt es sich für Benni an

Du nutzt die neue Oberfläche auch auf dem Handy und kannst dieselben Schritte über CLI und MCP ausführen.
Mit „Auswirkungen zeigen“ siehst du vor dem Wechsel, wer andere Antworten bekommt.
Du kannst jede erhaltene Fassung wieder wählen und vor dem Rücksprung prüfen, was sich ändert.

### Das passiert im Hintergrund

Bei Grün darf die KI selbst aktivieren, wenn die Änderung ungeschützt ist und dein Limit noch nicht erreicht ist.
Geschützte Änderungen brauchen deinen Klick und mit der Notbremse sperrst du den Zugang sofort.
Prisma ersetzt die festen Regeln aus 1.3.0 erst, wenn du mit denselben Eingaben genau dieselben Antworten bekommst.
Bei der Abnahme probierst du drei Beispiele aus – einen Tag mit 24 Phasen neben deinem bisherigen Tag mit zwölf, einen neuen Medienzustand und ein eigenes Python-Werkzeug für den Taupunkt.

### Was es NICHT ist

Du brauchst für neue Werkzeuge kein Release und Prisma übernimmt keine Fachregeln von Plugins wie Luma, Somnus oder Fabula.
Prisma schaltet keine Geräte, beobachtet keinen Dateiordner und ändert beim Rücksprung keine früheren Antworten.

### Abweichungen vom Lastenheft

Nach deiner Entscheidung im Review sperrt ein fehlender Nachweis auf deinem Gerät nur Python und lässt 2.0 mit YAML zu (§5 und §7).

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
    return {"outputs": {"result": 2 * call["inputs"]["value"]["value"]}, "used": ["value"]}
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
| `pending_change(id)` | origin, immutable_request, displayed_effects, displayed_ranges, display_revision, status, probe_id optional. Nur der Plan läuft ab | leer starten, keine alten Freigaben übernehmen |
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

Eingang `{request_id, base_revision, edit_no?, target, source?, selection?, pending_id?, display_revision?, plan_id?, plan_digest?, reason?, dry_run?}`. Antwort `{revision, verdict, issues:[{code,path,message}], effects, pending_id?, display_revision?, plan_id?, plan_digest?, expires_at?, receipt_id?}`. 403 bei fehlendem Recht, 409 bei geänderter Basis, 422 bei fachlichem Fehler, 429 mit nächster Zeit bei ausgeschöpftem Limit. Lange Vergleiche liefern 202 mit Auftragskennung für Fortschritt und Abbruch. `--dry-run` bzw. `dry_run:true` erzwingt die volle Vorschau ohne Änderung von Entwurf, Wahrheit, Befehlen oder KI-Zähler. Auch ungespeicherte Eingabe funktioniert über einen unveränderlichen Prüfschnappschuss (draft_id optional). Einzeltests ersetzen nie die Vorschau.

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

### „Wartet auf dich“ bleibt bestehen

Die Karte bleibt, bis du annimmst oder ablehnst oder die KI ihre Vorlage zurückzieht. Sie speichert die gezeigte Auswahl, den genauen Inhalt und den Vergleichsstand unabhängig vom Ablauf oder der Bereinigung einer Probe. Nur ein einzelner Plan gilt 15 Minuten. Bei seiner Bereinigung wird der optionale Verweis der Karte geleert. Es gibt keinen automatischen Start.

Dein authentifizierter Klick übermittelt Kartennummer und angezeigte Revision (`pending_id`, `display_revision`). Prisma prüft den hinterlegten Urheber und bindet deine Bestätigung an genau diese Ansicht. Ist der Plan abgelaufen oder bereits bereinigt, plant Prisma mit demselben Inhalt und derselben Auswahl auf dem aktuellen Stand automatisch neu, einschließlich aller Tests, Rechte, Schutz- und Leserprüfungen. Kein fremder Schlüssel wird übernommen. Bei identischen Folgen und Wertebereichen aktiviert derselbe Klick den frischen Plan, sofern T14 es zulässt. Verglichen werden die vollständigen sortierten Wirkungen einschließlich betroffener Plätze, Leser, Rückwege, Schutz und Prüfbefund sowie alle Typen, Einheiten und erlaubten Werte. Neue Zeitstempel und Plan-IDs allein sind kein Unterschied.

Bei einer Abweichung bleibt alles unverändert aktiv. Die Karte zeigt vorher und nachher, erhöht ihre Anzeigerevision und verlangt einen neuen Klick. Fehler sperren weiter. Widerruf entwertet die Freigabe, löscht aber keine Karte. Vor dem Commit Kartenstatus und Anzeigerevision erneut prüfen, Annahme mit Quittung atomar speichern. Gleichzeitige Ablehnung, Rückzug oder ein veralteter Klick dürfen keinen zweiten Wechsel auslösen.

### Geordneter Abschluss

Der Schreiber prüft im selben Transaktionskontext zuerst Zugang und vorhandene `request_id`. Gleicher Urheber und identischer Anfragedigest ergeben denselben Beleg, andere Nutzlast einen Konflikt. Danach Revisionskopf und Rechtezeile sperren, Zeit, Plan, Rollen, Schutz, Empfänger und Budget erneut lesen. Aktuelle betroffene Kanten und Platzmengen indexgestützt exakt vergleichen. Ein anderer Platz bei gleicher Anzahl ergibt `activation_effects_conflict`. Strukturänderung erzwingt eine neue Vorschau. Bei Karten vergleicht Prisma diese automatisch wie oben beschrieben. Direkte Aufrufe mit abgelaufenem Plan bleiben gesperrt. Bewegliche Zähler allein invalidieren nichts. Den geprüften Zustandsoperator auf den jüngsten kompatiblen Stand anwenden, bei veränderter Wirkung abbrechen.

Nur betroffene Bindungen, Rückindex, Zustände, Fristen, inverse Schritte, Protokoll, KI-Buchung und Quittung gemeinsam mit genau einer Revision schreiben. Keine Gesamtkopie, externe Arbeit oder Netzwartezeit in der Transaktion. Vor Commit bleibt alles alt. Danach einen unveränderlichen Generationszeiger tauschen, bis zur ersten Rechnung mit neuesten Messungen ausstehend anzeigen. Alte Ergebnisse verwerfen. Nach Absturz aus Revision und Beleg rekonstruieren, Ausgabe über eindeutige Ereignisnummer deduplizieren. Bei Verbindungsverlust zuerst `receipt` abfragen.

### Rückweg und Schutz

Freie Wahl v3 → v1 → v2 erzeugt je einen neuen geprüften Wechsel. Gesamtstände dienen dem Vergleich. Unveränderte Plätze mit gleicher Identität und Semantik behalten, sonst geprüften Umzug samt Gegenrichtung verwenden. Keine alte Uhr, abgelaufenen Fristen oder verbrauchten Ereignisse wiederbeleben. Ohne Rückweg normalen Sprung sperren, Verlust je Platz zeigen und nur getrennte geschützte Neueinrichtung anbieten. Aus einer Fassung entsteht ein eigener Entwurf mit nächster freier Nummer. Nur du löschst nach sichtbarer Verweis- und Verlustprüfung und sicherer Umstellung aller Nutzer. Keine automatische Löschung von Fassungen oder benötigten Rückwegen. Bei Platzdruck warnen, abgelaufene Probedaten getrennt bereinigen.

Schreibzugang anfangs aus. CLI und MCP mit eigenen aufgabenbezogenen Schlüsseln, einmalige Anzeige, geschützter lokaler Transport, Ablage im Systemschlüsselspeicher, serverseitig nur Prüfwert. Keine Weitergabe, Argumente, Logs oder Exporte. Rotation mit ausdrücklich gewählter Überlappung bis maximal 15 Minuten. Sperre sofort für alle Zugriffe, „nur bereitstellen“ entzieht auch offenen Aufträgen den Wechsel. Leseschlüssel bleiben lesend.

Nur du verwaltest Rechte, Schutz, Notbremse und Limit. Tatsächliche direkte und indirekte Wirkung einschließlich Import, Kopie und Rücknahme prüfen. Änderungen an eingebauten Typen, gelieferten Werkzeugen und deren Umzügen, markierten Objekten, Feldentfernung, Typ- oder Bereichswechsel, sonstiger Bedeutungsbruch ohne vollständigen Umzug, fehlender sicherer Rückweg und Löschen benutzter Fassungen schützen den ganzen Plan. Unveränderte Nutzung allein ist frei. Schutz kann keine harte Sperre aufheben.

Unter derselben Installationssperre erfolgreiche KI-Belege der letzten 60 Minuten zählen, linke Grenze offen. Standard 20 über alle Schlüssel und Transporte einschließlich Rücknahmen. Ein Gruppenwechsel zählt einmal. Rotation, Parallelität und Neustart ändern nichts. Bei vollem Fenster Vorlage mit frühestem freien Zeitpunkt behalten, nie automatisch starten. Probe und dein Eingriff bleiben möglich. „Durch KI-Zugang“ zeigt Schlüsselname, Zeitpunkt, Verträge, Fassungen vorher und nachher, Grund und Quittung. Vorbereitung und deine Freigabe getrennt zeigen. Keine Eingabedaten oder Programme protokollieren.

## 5. Nachweis der Isolation auf dem HA-Ziel

[Kaleido #12](https://github.com/Levtos/kaleido/blob/main/docs/worker-isolation.md) beschreibt unter Linux `RLIMIT_AS` vor dem Import, RSS-Stichproben und Überwachung durch den Elternprozess für vertrauenswürdige Plugins. Die HA-Abnahme ist offen. Die Messungen belegen weder cgroup-Delegation noch eine Sandbox für fremden Text. [Kaleido #33](https://github.com/Levtos/kaleido/issues/33) soll die gemeinsame Basis als versioniertes Paket bereitstellen und um gruppenweiten Abbruch, Profilgrenzen, frische Kinder und die Schutzprüfungen für Prisma ergänzen. Beide Apps binden die geprüfte Fassung mit Prüfsumme ein und betreiben eigene Prozesse. Prisma prüft die fachlichen Ergebnisse. Dieser Entwurf ändert keinen Kaleido-Code.

### Startprotokoll

1. Im unveränderten HA-App-Profil mit AppArmor ohne zusätzliche Privilegien die höchste nachgewiesene Stufe wählen. Die Diagnose zeigt **Voll**, **Grundschutz** oder **Python gesperrt**, dazu Profil, getestete Mechanismen, letzten Prüfbefund und Grund für die Auswahl. Der Wächter bleibt außerhalb der Arbeitsgruppe.
   - **Grundschutz** funktioniert ohne cgroups. Je Rechnung ein frisches Kind in eigener Prozessgruppe. `RLIMIT_CPU`, `RLIMIT_NPROC`, `RLIMIT_FSIZE` und `RLIMIT_CORE` setzen und rücklesen. Prozesslimit auf die eigene unprivilegierte Identität abstimmen. `RLIMIT_DATA` oder `RLIMIT_AS` anhand des gemessenen Bibliotheksprofils setzen. Der Elternwächter misst zusätzlich regelmäßig die RSS der ganzen Gruppe und beendet sie bei Überschreitung. Eine fehlende Messung ist kein Beleg für freie Reserve.
   - **Voll** ergänzt den Grundschutz bei wirksamer Delegation um eine eigene [cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html). Schreibbarkeit und Rücklesewerte für `memory.max`, `memory.swap.max=0`, `memory.oom.group=1`, `pids.max`, `cpu.max` sowie Gruppenabbruch über `cgroup.kill` prüfen. Fehlende Delegation führt zur Prüfung des Grundschutzes.
   - Beide Stufen nutzen seccomp und Landlock, soweit auf dem Ziel verfügbar. Fehlt nur einer der beiden Mechanismen, muss das verbleibende Profil einschließlich AppArmor dieselben Gegenproben bestehen. Fehlen beide oder scheitert eine erforderliche Gegenprobe, bleibt Python gesperrt. Bis zum Zielnachweis gilt dieselbe Sperre nur für Python. YAML und die übrigen Verträge laufen weiter.
2. Vertrauenswürdige Basis bereits begrenzt starten. Eigene unprivilegierte UID und GID, Zusatzgruppen und Fähigkeiten entfernen, leere Umgebung mit festen Einthread-Einstellungen, kein Benutzerpfad. Geerbte Handles schließen, nur eigene Rohre für den Auftrag lassen. `no_new_privs` setzen. Keine Beschreibungen, Daten oder Programme des Haushalts in der Basis. Nur das unveränderliche Bibliotheksprofil laden. Einthreadigkeit vor Erzeugen eines Kindes belegen. Bei unsicherem nativen Fork frischen isolierten Prozess verwenden.
3. Vor fremdem Text Kind an einer Startbarriere in eigene begrenzte Gruppe übernehmen, Zugehörigkeit prüfen. [Landlock](https://docs.kernel.org/userspace-api/landlock.html) per ABI-Abfrage testen, bei Nutzung mindestens ABI 3 einschließlich Truncate. Alle vom Ziel unterstützten Dateirechte behandeln, nur Lesen und Verzeichnissuche auf benötigten unveränderlichen Laufzeitpfaden erlauben. Keine Schreibfreigabe. Arbeitsdaten ausschließlich im begrenzten RAM, Dateigröße und Core-Dumps auf null. Keine offenen Verweise auf App, Geräte, Prozessdaten oder fremde Dateien.
4. Bei verfügbarer Unterstützung architekturgebundenen [seccomp](https://docs.kernel.org/userspace-api/seccomp_filter.html)-Filter im Kind laden. Standard verweigern, fremde ABI beenden. Nur geprüfte Laufzeitaufrufe für Speicher ohne neue ausführbare Seiten, Signale, Synchronisation, Ende und benötigtes Lesen zulassen. Öffnen nur lesend unter Landlock, ohne Landlock nach dem Vorladen keine neuen Dateien öffnen, Schreiben nur auf Antwortrohr. Kein Netz einschließlich lokaler Sockets, Prozess- oder Threadstart, exec, ptrace, Mount, Gerätezugriff oder io_uring. Erst nach bestätigter Schutzwirkung und geprüften Grenzen Auftrag freigeben. Dieselbe Grenze für Syntaxprüfung, Beispiele, Importtests und Live-Rechnung. Keine Installation oder Nachladung.
5. Ein aktiver Auftrag je Installation. Kleine Klasse zunächst 1 CPU-Sekunde, 3 Sekunden Gesamtfrist ab Einreihung einschließlich Kaltstart, 128 MiB je Prozess, 256 KiB Ausgabe. Ein Prozess je Kindgruppe, Basis separat begrenzen und gemeinsam unter das reservierte Gesamtbudget stellen. Beide Stufen begrenzen die CPU-Zeit mit `RLIMIT_CPU`. Voll ergänzt ein CPU-Kontingent von einem Kern und die Messung über `cpu.stat`. Externer monotoner Timer, Bytezähler vor Dekodierung. Große Klasse nur nach Reservebeleg, versuchsweise 512 MiB und 10 Sekunden gesamt, seltener geplant. Kein Anheben durch das Werkzeug.
6. Bei Überschreitung ganze Arbeitsgruppe stoppen, Rohre schließen, Kinder einsammeln, leere Prozessgruppe und unter Voll zusätzlich `populated=0` prüfen. Speicherfreigabe in beiden Stufen prüfen. Bei unklarem Aufräumen sperren. Jede Rechnung in frischem Kind. Basis nach 500 Aufträgen, anhaltendem Speicheranstieg, Grenzfehler oder Imagewechsel ersetzen. Ungenutzte Profile zuerst freigeben. Keine globale Änderung, Dateien, Eingaben oder Zufallszustände übernehmen. Systemuhr und Zufall sind keine zulässigen Fachquellen. Wiederholungen mit unerklärter Differenz sperren.

### Gegenproben und Betrieb

Beim Start und nach Imagewechsel harmlose Testdatei außerhalb der Freigabe, Schreibversuch, lokale Verbindung, zweiter Thread, CPU-Schleife, Wartefall, RAM- und Ausgabeüberschreitung getrennt prüfen. Erwartete Verweigerung bzw. Stopp samt Prozessgruppenprüfung, unversehrtem Wächter, laufender YAML-Antwort und anschließend sauberem Folgeauftrag belegen. Zwei widersprüchliche Eingaben und eine veränderte Modulvariable dürfen einander nicht beeinflussen. Bei Ausfall sofort Annahme schließen, Generation verwerfen, betroffene Verwendungen auflisten. „Python ist gesperrt. Du kannst deine anderen Verträge weiter nutzen.“ Ein fehlender Zielnachweis sperrt ausschließlich Python.

Einzelfehler ergeben nur dort unbekannt. Drei gleichartige Fehler je Verwendung in fünf Minuten pausieren eine Minute. Danach eine Probe, bei Fehler Pause bis höchstens 30 Minuten verdoppeln. Erfolg oder geprüfter Wechsel löscht die Serie. Sperre und Restzeit dauerhaft halten. Gezielte Wiederprüfung unter denselben Grenzen. Unter Last zuerst Wiederholungen und Vorschauen pausieren, dann teure Hintergrundwerte begrenzen. Keine Flut unveränderter Meldungen. Quittungen, laufende Antworten und Fristen haben Vorrang.

## 6. Baufolge nach dem Design-Go

Alle Pfade relativ zu `src/core_contracts/`, außer `frontend/`, `tests/`, `docs/` und `wuschel/`. Neue Dateinamen sind Vorschläge für den Bau. Reihenfolge verbindlich von oben nach unten. Die b25-Importgrenzen gelten. Nur die Verdrahtung kennt konkrete Ausführer, Erweiterungen kennen weder Kernimporte noch einander. Nach jedem Paket gezielte Modul- und Vertragstests, Importgrenzen und CI mit Zuordnung zur Revision festhalten. Keine eigene Zwischenversion 1.4.0. Nach jedem Paket folgt ein Checkpoint in #303.

### 0 · Entscheidungen und Nachweise (M)

Nach Review und Go ADR-Status klären, `docs/architecture/extensions-v1.md`, `tests/fixtures/extensions/` und `tests/isolation/` anlegen. Schema, Fehlerkatalog, Bedrohungsmodell, Prüfuhr und gemeinsame Vektoren aus §3 festschreiben. Paket 0 liefert eine reine Selbstprüfung im ersten 2.0-Beta-Image auf deinem HA. Sie erfasst Kernel, Architektur, AppArmor, cgroup-Schreibbarkeit, Landlock-ABI und seccomp. Nur eingebaute Prüfroutinen, kein fremder Text, keine Aktivierung und keine Änderung der HA-Konfiguration. Einziger Ausgang ist der Bericht mit verfügbaren, fehlenden und ungeklärten Fähigkeiten. Berichtsausgabe mit simulierten Profilen testen. Der Bericht bestimmt den Umfang von Paket 4 und gibt selbst kein Python frei.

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

**Umsetzung zu #303.** Der Vertragsknoten besitzt die Plätze. Jeder Platz nennt Einsatz, Schritt und optionales Mitglied. Die Verträglichkeitsprüfung berücksichtigt Quellen, Wachen, Zeitplan und die für den Schritt wirksame Rechnung. Bei verbundener Auswertung gilt die früheste Endfrist der Vorgänger. Unabhängige Zweige erhalten ihre eigene Frist.

Für die Wiederholung ordnet die Veröffentlichungsnummer die Auswertungen. Der Verlauf verweist auf Rohbelege und veröffentlichte Vorgängerfelder. Die Prüfuhr, die Ereigniskennung und der belegte Ausgangszustand ergänzen diese Verweise. Beide Fassungen rechnen in getrennten Zuständen bis zur selben festgehaltenen Veröffentlichungsnummer. Ohne belegten Zusammenhang bleibt auch bei passenden Einzelwerten eine Lücke. Die Nachweise stehen in [Auswertung](../tests/test_blueprint_evaluation.py), [Zeit und Qualität](../tests/test_blueprint_time.py) und [Wiederholung](../tests/test_blueprint_replay.py).

### 4 · Python und Paketbasis (XL)

Nach 3 gemäß Bericht aus 0. `wuschel/Dockerfile`, Architektur-Locks, `adapters/python_worker.py` und `wiring.py` verbinden §3 mit der versionierten Schicht aus Kaleido #33. Grundschutz und bei Delegation Voll im fertigen Image prüfen. Je Bibliotheksprofil Kaltstart, warme Basis, virtuellen Speicher einschließlich nativer Reservierungen und RSS messen. Daraus Grenzen ableiten. Die Startwerte in §5 sind Messziele. Profilwechsel, Absturz und Grenzentzug testen. Abschlussbericht mit Stufe, Gegenproben, allen 78 Entscheidungen aus §8, Reserve, Download und Installation. Ohne belegte Schicht Python gesperrt ausweisen, übrige Pakete fortführen.

**Umsetzung zu #315.** Die gemeinsame Schicht aus Kaleido #33 gibt es noch nicht. `prisma_worker` ist deshalb ein eigenes Paket ohne Wissen über Prisma und lässt sich hinter seinem Socket ersetzen. Der Wächter läuft unter eigener Identität neben der App. Aufbau, Gegenproben, Messwerte und alle 78 Entscheidungen stehen im [Bericht zum Python-Ausführer](architecture/python-worker.md).

### 5 · Breite (XL)

Nach 4. `rules/`, `slots.py`, `validation.py`, `authoring.py`, `portable.py` und `tests/fixtures/extensions/` pro Gruppe aus §7 erweitern. Vorlagen, Ausgabeprofile, Erwartungen aller Leser über #33, Prisma-Anschlüsse #284 und #289. Pluginlogik bei Luma, Rückkanal bei Kaleido #24. Abschluss mit vollständiger Matrix einschließlich realer Leserprofile und Umzugstests.

### 6 · Werkzeugseiten und Zugang (L)

Nach 5 und UX. `frontend/src/features/extensions/`, `security.py`, `api.py`, `mcp_tools.py` und CLI vervollständigen. Werkzeuge, Editor, automatische Maske, Folgen, Warum, Versionen, „Wartet auf dich“, KI-Aktivierungen und Zugänge aus Lastenheft §5. Formularbaustein und vollständige Spiegelung einschließlich Dialogen, Rechten und Rückweg aus #33. Direkte Nutzung bleibt möglich. Abschluss mit Rechteparität, Notbremse, Rotation und moderierter Bedienprobe beider Einstiege. Kein bloßer Link als Spiegelnachweis.

### 7 · Ablösung (XL)

Nach 6. `extensions/`, `declarative.py`, `wiring.py`, `tests/equivalence/` und `docs/architecture/b25/grenzen.md` je Zweig nach §7 umstellen. Abschluss mit exakter Gleichheit, einem Erzeuger, geprüfter Rückrichtung und Architekturprüfung #137. Entfernung abgeschalteter Zweige im nächsten regulären Kern-Release vormerken.

### 8 · Betrieb (L plus Beobachtung)

Nach 7. `tests/load/` und `docs/operations.md` um Messläufe, Wiederherstellung, Versionswechsel und datensparsame Tagesberichte erweitern. Je Issue aus Lastenheft §10 Zuständigkeit, Fall, Commit, Lauf, Ergebnis und offene Fremdanteile festhalten. Technischer Abschluss nach Stabilitäts- und Korrektheitsnachweisen aus §7. Sechs Monate erst nach gesonderter Betriebsfreigabe beobachten.

## 7. Teststrategie und Freigabe

### 161 einzeln adressierbare Nachweise

`tests/fixtures/extensions/<kind>/<case>` enthält Fassungen, Eingaben, Uhr, erwarteten Pfad und Gegenfall. Der Sammler erzeugt das kartesische Produkt folgender Zeilen mit N1 bis N7. Pro Zelle eine eindeutige ID, Commit, Image, Testlauf, erwartetes und tatsächliches Ergebnis sowie bereinigter Beleg. Menge gegen feste Sollmenge prüfen. Fehlende, doppelte, übersprungene oder nur teilweise bestandene Zellen gesondert ausweisen.

| Gruppe | Zeilen und jeweiliger Prüfstein |
|---|---|
| Bauplan | contract_blueprint – 24 Phasen aus §3 |
| Eingänge | device_profile – mehrdeutige Rolle, manual_input – abgelaufene Vorgabe, data_list – doppelter Eintrag, transform – Minuten in Sekunden, plausibility – Sprung kann Güte nur senken |
| Rechnen | calculation – Taupunkt, formula – Einheitenfehler, lookup – Randpunkt, aggregate – entscheidendes Nein mit Lücke, selection – Vorrang trotz Nein |
| Zeit | pattern – doppelter Tastendruck, timer – unterbrochene Dauer, calendar – gleichzeitige Anlässe, state_machine – konkurrierende Frist, window – Mindestabdeckung, accumulator – doppelte Ereignisnummer |
| Einrichtung | template – zweite Belegung, setup_check – fehlende Pflichtrolle, output_profile – unbekannter Auswahlwert |
| Diagnose und Umzug | problem – fehlende Meldung, view – gespeicherte Trefferliste, migration – Stunden in Minuten und zurück |

1. **N1** Im Bauplan und über Vorlage im Vertrag einsetzen. Für den Bauplan selbst einen Vertrag bilden. Sicht an Diagnose und Umzug an Wechsel binden.
2. **N2** Version, aufgelöste Eingänge, Weg, Ergebnis und Ablehnung erklären. Aufbau, Treffer- oder Änderungsliste als fachliches Ergebnis vergleichen.
3. **N3** Über die erzeugte App-Maske anlegen, bearbeiten, probieren und wechseln. Ohne Hilfe keine Freigabe.
4. **N4** Jeweils vollständig per CLI und MCP finden, lesen, anlegen, ändern, prüfen, aktivieren und zurücknehmen. Gleiche Wirkung und gleiche Verweigerung nachweisen.
5. **N5** Alle Beispiele automatisch vor Wechsel ausführen. Absichtlich falsche Erwartung sperrt ohne Wirkung.
6. **N6** Zwei parallele Fassungen und gezielter Wechsel v3 → v1 → v2. Abgewählte Nutzer unverändert.
7. **N7** Export und Import in leeren sowie kollidierenden Bestand. Identische Wiedereinfuhr unschädlich, abweichender Inhalt blockiert. Mit anderen Bindungen Bedeutung vergleichen.

Damit 22 × 7 plus 7 für den Bauplan. Das Transportpaket zählt nicht mit.

### Querschnittstests

- Fünf Status `valid`, `held`, `unknown`, `unresolved`, `not_applicable` gegen Wert, Beleg, Alter, Güte und Grund prüfen. Falsch und Zahl null bleiben Werte. Gehalten bis ausschließlich `held_until`, Höchstalter erst bei Überschreitung verletzt. Teilbeleg, Vorrang, Konflikt und fehlende Kalenderdaten gegen belegte leere Liste prüfen.
- Prüfuhr mit Fenstern [Beginn, Ende), Ereignis vor gleichzeitiger Frist, doppelter Nachricht, überholter Generation und Neustart. Ortszeit Europe/Berlin mit Frühjahrslücke (automatisch nächster gültiger Zeitpunkt), doppelter Stunde (erstes Vorkommen), manueller Ablehnung bzw. eindeutiger Auswahl, Schaltjahr, Monats- und Jahresende.
- T14 mit gleichem Ja/Nein-Bereich, unbekanntem HA-Leser, veralteter SDK-Meldung, Verlaufslücke und zusätzlichem Testfehler prüfen. Planwechsel, falsche Rolle, Widerruf, Rotation, Sperre, Schutz nach Vorschau, gemischte Gruppe, parallele Nummer 20 und 21, Rücknahme, Neustart, Probe bei vollem Limit und Abbruch beiderseits des Commit prüfen.
- Karte über Nacht, Neustart und Probenbereinigung erhalten. Unmittelbar vor und ab Minute 15 mit Prüfuhr klicken. Ab Ablauf alten Plan direkt abweisen, über die Karte automatisch neu planen. Gleiche Folgen und Bereiche ergeben mit einem Klick genau eine Quittung. Jeweils nur einen Platz bei gleicher Anzahl oder nur einen noch ungenutzten Auswahlwert ändern. Differenz und zweiten Klick verlangen. Neue Fehlprobe, Widerruf, Ablehnung, Rückzug und konkurrierende Klicks gegenprüfen.
- UX an beiden Einstiegen bei 360, 768 und 1280 × 720 einschließlich schmalem HA-Rahmen. Alle Seiten und Dialoge aus UX §12 mit langen Namen und Bildschirmtastatur aufnehmen. Kein seitliches Scrollen der Seite oder Mauszwang. iPhone-Prüfung durch Benni in HA-App und Browser gesondert dokumentieren. Moderiert aus Sicht einer zehnjährigen Person ohne Vorsagen Phase erklären, Grenze testen, fehlende Quelle korrigieren, Verträge unterscheiden, Probe vom Wechsel unterscheiden und zurücknehmen.

### Drei Abnahmen auf demselben unveränderten Image

Jeweils vorbereitete Datei, vorhandene Quellen, kein Zieleinsatz. Von „Datei wählen“ über Zuordnung, Probe, Vorschau, Freigabe und Aktivierung bis zur ersten erklärten Antwort messen. Kein Kern- oder Frontendbau dazwischen.

1. §6 Paket 1 einschließlich selbsttätiger Grenze und geschütztem Versuch, den alten Bereich zu überschreiben.
2. Zusätzlicher Medienzustand mit synthetischen Eingängen. Entscheidende Quellen, Güte und Fassung zeigen. Einen entscheidenden Eingang entfernen und Ausfall erklären. Bestehende Antworten bleiben gleich.
3. Python-Taupunktwerkzeug erst ohne Nutzer, dann im Bauplan wählen. Eingänge, Einheit, Fassung und Ergebnis zeigen. Fehlerprobe isoliert, unabhängige Antworten laufen weiter.

Ziel je zehn Minuten. Zusätzlich zehn Durchläufe, je fünf YAML und Python, mindestens fünf allein in der App. Ziel neun von zehn in zehn Minuten, einfache Vorlagen fünf Minuten. Wartezeiten und Ausreißer begründen, Entwicklung separat messen.

### Gleichheit vor Ablösung

Für Rechner, Ressourcen, Gruppen, Raumhelligkeit, Flur, Arbeitslicht, Medien, Tagesphase, Kalender und Schlaf jeden festen Zweig aus 1.3.0 einem Ersatz und Rückweg zuordnen. Originalstand und Kandidat getrennt aus demselben Ausgangszustand mit identischer Uhr, Eingangsfolge und Neustartpunkten ausführen. Bestandstests **und** aufgezeichnete echte Fälle im geschützten Vergleich, niemals private Inhalte in GitHub. Nach jedem Schritt Werte, Qualität, Gründe, Herkunft, Zustand, Fristen, Reihenfolge und Wiederanlauf exakt vergleichen. Keine Toleranz oder weggefilterten Unterschiede. Fehlende Fälle oder Abweichung sperren diesen Ersatz. Nur ein Erzeuger veröffentlicht. Geschützter Wechsel, festen Zweig abschalten, Rückweg über gleichwertige Bauplanfassung prüfen.

### Last und langer Betrieb

Kleinbestand, 1000 Fassungen mit 500 Verträgen und 2000 mit 1000 vergleichen. Je 100 gleiche lokale Änderungen an einem Werkzeug mit einem Verbraucher, höchstens zehn Folgewerte und kleine Beispiele. Direkte und indirekte Nutzer, gelesene Zeilen, Kopien und Schreiberzeit erfassen. Gleicher Ausschnitt darf im Schreiber nicht mit dem Bestand wachsen. Gesondert alle Nutzer wechseln. Ziel für 95 von 100 Läufen bis bedienbarer Liste zwei Sekunden, bis Speicherquittung unter einer Sekunde, vollständige Vorschau fünf Sekunden, Umschalten ab Bestätigung zwei Sekunden. Zusätzlicher App-Start höchstens fünf Sekunden. Lange Wiederholungen getrennt mit Fortschritt und Abbruch messen.

Mit und ohne Probe im gleichen Testhaushalt Kaltstart, Schwall, langsame Datenbank, Verbindungsverlust, volles Laufwerk, klemmendes Werkzeug, Import bei Fristablauf, Update und Wiederherstellung fahren. Austauschbare Messung alle zwei Sekunden, Mindestabstand zehn Sekunden. Erste sofort, dann jüngste am festen Termin ohne Verschiebung. Zähler und Ereignisse vollständig geordnet oder sichtbare Lücke. Warteschlangen, Schreiberwartezeit, größte Fristverspätung, Prozessspitzen, HA-Reaktionszeit und Ausfälle erfassen. Bei gefährdeter HA-Reserve Last zuerst stoppen.

Mindestens sieben Tage Dauerlast und ein beschleunigtes Kalenderjahr mit Lücken und Neustarts. Danach sechs echte Monate ab Betriebsfreigabe, keine Wartefrist für Veröffentlichung. Täglich Bereitschaft, Fehler je Ausführer, Neustarts, Datenlücken, Speichertrend, Warteschlangen, Fristen, Wiederholungen und Rückwege zusammenfassen. Werkzeug-, Eingangs-, HA- und Prisma-Fehler trennen. Korrekt isolierte Fehlerprobe zählt als Erfolg. Fehlende Zeit bleibt offen. Unerwartete Fehlfunktion beendet den Nachweis für diesen Stand. Nach Korrektur oder Kernwechsel neu beginnen, regulärer fehlerfreier Werkzeugwechsel unterbricht den Kernnachweis nicht.

**Nur Korrektheit und Stabilität sperren.** Fehlende Pflichtfunktion im freigegebenen Umfang, verletzte Isolation oder Rechte, blockiertes HA, unkontrolliertes Wachstum, verlorene Bestätigung, doppelte Aktion oder falsche Frische sperren die Freigabe. Verfehlte Zeit-, Größen- und Quotenziele untersuchen und berichten.

Für beide Stufen den Schutztest aus §5 durchführen. Fehlende Delegation bei bestandenem Grundschutz, jeweils nur einen fehlenden Filter, beide fehlenden Filter und eine gescheiterte Gegenprobe getrennt simulieren. Diagnose, Gruppenabbruch und unabhängige YAML-Antwort prüfen. Ohne Zielnachweis sperrt Prisma nur Python. Das sperrt 2.0 nicht. Die dritte Abnahme, die fünf Python-Durchläufe und alle weiteren Python-Nachweise bleiben dann ausdrücklich offen, bis sie auf einem nachgewiesenen Profil bestehen. Die Gesamtquote wird erst mit allen zehn Durchläufen ausgewiesen. Eine Ausführung trotz Sperre ist ein Isolationsfehler.

## 8. Bibliotheken und Aufnahmeprüfung

Referenzstand aus Lastenheft §9.1–9.8, einschließlich der dort angegebenen Zwecke und Lizenzhinweise. Die Fassungen sind Prüfkandidaten, keine geprüften Locks. 52 A als Erstauswahl, 24 B mit Zusatzprüfung, 2 C in diesen Versionen inkompatibel. Auch A muss alle allgemeinen Prüfungen bestehen. Zusätzlich nur freigegebene Standardbibliothek. Ausschlüsse aus §9.9 gelten auch bei transitiver Installation für die direkte Nutzung.

U bezeichnet plattformunabhängige Pakete, N passende native Dateien, Q Quellbau, ? fehlenden Beleg und – unpassende Python-Anforderung. Zweite Angabe nur Planung. Maßgeblich bleibt `wuschel/config.yaml`.

### 9.1 Zeit und Kalender

| Kandidat laut Lastenheft | Datei amd64 / aarch64 | Entscheidung und Zusatzprüfung |
|---|---|---|
| python-dateutil 4.0.0 | U/U | A |
| tzdata 2026.6 | U/U | A · identisch zur Kernuhr |
| holidays 0.111 | U/U | A · Kalenderquelle bleibt maßgeblich |
| workalendar 17.0.0 | U/U | B · Kalenderdaten abgleichen |
| convertdate 2.4.1 | U/U | B · benötigt PyMeeus |
| lunardate 0.3.0 | U/U | B · Jahresbereich prüfen |
| isodate 0.7.2 | U/U | A |
| icalendar 7.3.3 | U/U | A · keine Terminabfrage |
| recurring-ical-events 3.10.3 | U/U | A · Anzahl begrenzen |
| croniter 8.0.0 | U/U | A · Suchhorizont |

### 9.2 Astronomie und Kalenderrechnung

| Kandidat laut Lastenheft | Datei amd64 / aarch64 | Entscheidung und Zusatzprüfung |
|---|---|---|
| astral 3.2 | U/U | A · Referenztage testen |
| ephem 4.2.1 | N/N | A |
| skyfield 1.55 | U/U | B · nur mit lokalen Datensätzen |
| sgp4 2.27 | N/N | A · Bahndaten als Eingang |
| jplephem 2.24 | U/U | B · Datenausschnitt mitliefern |
| pymeeus 0.5.12 | Q/Q | B · eigener Bau |
| suntime 1.3.2 | U/U | B · Polartag testen |
| astropy 8.0.3 | N/N | B · automatische Downloads aus |
| pyerfa 2.0.1.5 | N/N | A |
| pyluach 2.3.0 | U/U | A |

### 9.3 Mathematik und Statistik

| Kandidat laut Lastenheft | Datei amd64 / aarch64 | Entscheidung und Zusatzprüfung |
|---|---|---|
| numpy 2.5.5 | N/N | A · ein Rechenthread |
| scipy 1.18.1 | N/N | A · Teilmodule laden |
| pandas 3.1.2 | N/N | A · Zeilen begrenzen |
| sympy 1.14.0 | U/U | B · nur feste Ausdrücke |
| mpmath 1.4.1 | U/U | A · Stellen begrenzen |
| statsmodels 0.15.0 | N/N | B · kleine Fenster |
| scikit-learn 1.10.0 | N/N | B · keine Modelldateien |
| sortedcontainers 2.4.0 | U/U | A |
| uncertainties 3.2.3 | U/U | A |
| networkx 3.7 | U/U | A · Knotengrenze |

### 9.4 Signale, Farben und Bilder

| Kandidat laut Lastenheft | Datei amd64 / aarch64 | Entscheidung und Zusatzprüfung |
|---|---|---|
| PyWavelets 1.9.0 | N/N | A |
| filterpy 2.0.0 | U/U | B · Zustand im Kern |
| bottleneck 1.6.0 | N/N | A |
| ruptures 1.1.10 | –/– | C · verlangt Python unter 3.14 |
| rapidfuzz 4.0.1 | N/N | A · kein Identitätsbeweis |
| colorspacious 1.1.2 | U/U | B · NumPy-Verträglichkeit |
| webcolors 25.10.0 | U/U | A |
| colour-science 0.4.7 | U/U | B · Teilmodule |
| pillow 13.0.0 | N/N | B · Pixelgrenze |
| imageio 2.38.2 | U/U | B · nur lokale Speicherpuffer |

### 9.5 Einheiten und Geodaten

| Kandidat laut Lastenheft | Datei amd64 / aarch64 | Entscheidung und Zusatzprüfung |
|---|---|---|
| pint 0.26.2 | U/U | A |
| babel 2.18.0 | U/U | A · feste Sprache |
| geographiclib 2.1 | U/U | A |
| geopy 2.5.0 | U/U | A · ausschließlich Distanz |
| shapely 2.2.0 | N/N | A |
| pyproj 3.8.0 | N/N | B · lokale Gitter |
| haversine 2.9.0 | U/U | A |
| pycountry 26.2.16 | U/U | A |
| timezonefinder 8.2.5 | N/? | B · ARM-Bau und Datenlizenz prüfen |

### 9.6 Wetter, Energie und Stoffwerte

| Kandidat laut Lastenheft | Datei amd64 / aarch64 | Entscheidung und Zusatzprüfung |
|---|---|---|
| psychrolib 2.5.0 | Q/Q | B · Quellbau, Einheit fixieren |
| metpy 1.7.1 | U/U | B · nur Formeln |
| pvlib 0.16.2 | U/U | A · keine Wetterabfrage |
| windpowerlib 0.2.2 | U/U | B · lokale Kennlinie |
| pythermalcomfort 4.9.1 | U/U | B · Laufzeitübersetzung prüfen |
| psychrochart 0.11.1 | –/– | C · verlangt Python unter 3.14 |
| rainflow 3.3.0 | U/U | A |
| fluids 1.3.1 | U/U | A |
| CoolProp 8.1.0 | N/N | B · Referenzpunkte |

### 9.7 Formate und Prüfung

| Kandidat laut Lastenheft | Datei amd64 / aarch64 | Entscheidung und Zusatzprüfung |
|---|---|---|
| pyyaml 6.0.5 | N/N | A · sicherer Teilumfang |
| ruamel.yaml 0.19.1 | U/U | A · keine Objektkonstruktion |
| orjson 3.13.0 | N/N | A |
| msgpack 1.2.4 | N/N | A · keine Erweiterungshaken |
| cbor2 6.3.0 | N/N | A · Typen begrenzen |
| defusedxml 0.7.1 | U/U | A · Größenlimit bleibt |
| tomli-w 1.2.0 | U/U | A |
| jsonschema 4.26.0 | U/U | A · lokale Verweise |
| pydantic 2.14.4 | U/U | A · native Abhängigkeit prüfen |
| attrs 26.1.0 | U/U | A |

### 9.8 Abfragen, Vergleiche und Hilfen

| Kandidat laut Lastenheft | Datei amd64 / aarch64 | Entscheidung und Zusatzprüfung |
|---|---|---|
| jmespath 1.1.0 | U/U | A |
| jsonpointer 3.12 | U/U | A |
| jsonpatch 1.49 | U/U | A · zugelassene Pfade |
| deepdiff 9.3.0 | U/U | A · Vergleich begrenzen |
| more-itertools 11.2.1 | U/U | A |
| cachetools 8.0.5 | U/U | A · begrenzt und flüchtig |
| intervaltree 3.2.1 | U/U | A |
| python-slugify 8.0.4 | U/U | B · Transliteration prüfen |
| packaging 26.4 | U/U | A |
| referencing 0.37.0 | U/U | A · kein Nachladen |

### Prüfblatt je Paket × Architektur × Image-Digest

Aktuell amd64 mit normalem CPython 3.14.5 auf slim-bookworm, glibc 2.36. Bei Aufnahme von aarch64 dieselbe Matrix neu auf diesem Ziel ausführen. Kein Übertragen grüner Ergebnisse. 53 U/U und 20 N/N belegen laut Sichtung nur Direktdateien. Zwei Quellbauten, ein offener ARM-Beleg und zwei Konflikte separat führen.

1. In sauberer Kopie der Zielbasis Abhängigkeiten gemeinsam lösen. Wheel-Tags, Python-Grenzen, glibc und native Bibliotheken prüfen. Quellbauten nur in getrennter Bauumgebung. Pro Ziel Lock mit Hashes, Stückliste einschließlich indirekter Pakete, Lizenzdateien, eingebetteter Daten, Weitergabehinweisen und Geltungsbereich erzeugen. Unklare Lizenzen vor Aufnahme klären. Bei Konflikten kompatible Fassungen oder zwei fest gebaute Umgebungen untersuchen.
2. Im fertigen Image unter §5 ohne Netz auch beim Erstimport einzeln und mit der Fachgruppe testen. Je nach Gruppe Zeitwechsel, Polartag, lückenhafte Reihe, beschädigtes Bild, leere Geometrie, zwei Temperatureinheiten, fehlerhaftes Dokument oder leere Treffermenge. Datenstände für Bahnen, Feiertage und Zeitzonen festhalten. Keine stillen Datenupdates. Jede Zusatzbedingung der Tabelle mit eigenem Beleg.
3. Gegen dieselbe Basis einzeln samt Abhängigkeiten und zusätzlich zur gemeinsamen Auswahl messen. Geteilte Bestandteile einmal zählen. Komprimiertes Image, entpackter Platz, Erst- und Update-Download, Start mit leerem und vollem Kasten. 265 MB Direktdateien und 0,7 bis 1 GB zusätzlicher Platz sind Planung. Je 30 kalte und warme Versuche pro Paket und Ziel mit Mittelwert und p95 für Import und Rechnung, realer Prozess- und Gruppenspitze, anteilig geteiltem Speicher und HA-Reserve. Profilvergleich mit 0, 1, 13 und 30 Modulen ergänzen. Fehlende Werte bleiben unbekannt.
4. Ergebnis je Zeile mit Testfall, Lauf, Messwerten, Entscheidung und Alternative dokumentieren. Keine pauschale Vorladung. Bei Last zuerst Takt, Parallelität, Datenmenge oder Ladetechnik anpassen. Unbeherrschbares HA-Risiko, Inkompatibilität, unzulässige Weitergabe oder fehlende Isolation sperren die Fassung. Fehlendes Paket vor Wechsel erklären. Für ruptures gleitende Fenster und SciPy, für psychrochart Stoffwerte aus PsychroLib oder CoolProp je Beispiel auf Gleichwertigkeit prüfen. Kein stiller Austausch.
5. Werkzeuganforderungen gegen das sichtbare Image-Manifest prüfen. Quartalsweise Bestand prüfen, Änderungen mit Kern-Release und Vergleichsfällen bündeln. Sicherheitsmeldungen laufend auf Erreichbarkeit unter der Isolation prüfen, gegebenenfalls Fähigkeit sperren und erreichbare Lücken außerplanmäßig beheben. Keine Nachinstallation zur Laufzeit.
