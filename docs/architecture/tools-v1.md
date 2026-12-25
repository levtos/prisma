# Werkzeuge v1 · Arten, Fassungen und Leser

[Design §6 und §7](../design-prisma-2.0.md) · [Python-Ausführer](python-worker.md)

Paket 5 (#311), erweitert um die Spielwiese (#346).

## Datei

Ein Werkzeug ist eine Datei mit `kind: tool`, `category`, `id`, `version`, Texten, Ein- und
Ausgaben, `spec` und Beispielen. Python-Werkzeuge behalten ihr Kopfformat mit `# --- prisma`.
Jede Datei läuft vor dem Speichern durch ihre Beispiele. Eine falsche Erwartung sperrt sie.

Mitgeliefert sind fertige Werkzeuge je Art unter `src/core_contracts/library/tools/` und
Rezepte unter `library/recipes/`, alle mit erfundenen Daten. Ihre Kennungen samt Fassung sind
reserviert: Gleiche Kennung mit anderem Inhalt ergibt `version_conflict`.

## Arten

| Einbau | Arten |
|---|---|
| Schritt in `compute.steps` | accumulator, aggregate, calculation, calendar, composite, data_list, formula, lookup, manual_input, pattern, plausibility, selection, state_machine, timer, transform, window |
| Anschluss in `attach` | device_profile, migration, output_profile, problem, setup_check, view |
| Vorbelegung neuer Verträge (`bindings[].template`) | template |

Ein Schritt nennt `use: <id>@<Fassung>`, `take: <Ausgabe>` und `with:`. Zustandsbehaftete
Arten behalten ihren Stand im Vertrag. Eine Lücke zählt nie als Zeit.

## Was ein Bauplan nimmt und liefert

| Typ | Beispiel | Bemerkung |
|---|---|---|
| `number`, `integer` | Temperatur, Anzahl | mit Grenzen und Einheit |
| `boolean`, `text`, `instant` | offen, Titel, Beginn | |
| `list` | Termine, Mitglieder, Phasen | höchstens 256 KiB als Eingang, 64 KiB als Antwort |
| `object` | alle Angaben einer Lampe | Angaben liest `field(lampe, "brightness")` |
| `event` | Tastendruck | `{id, at, value}` |

Jede Quelle und jede Antwort eines Vertrags lässt sich wählen. Kataloge erreichst du über die
Verträge, die sie benutzen. Ein **Ereignis** erhält seine Kennung aus Quelle, Zeitpunkt und
Wert. Zwei gleiche Tastendrücke haben deshalb verschiedene Kennungen. Derselbe Druck zählt nach
einem Neustart oder Ausfall nicht noch einmal. Ein erreichbarer, noch nie gedrückter Taster
liefert „noch nichts“. Meldet sich der Taster nicht, ist die Antwort unbekannt. Ein Taster über
MQTT muss die Zeit des Drucks mitschicken.

Ausdrücke kennen dafür `field`, `item`, `count`, `has`, `moment`, `known`, `either`, `later`,
`part` und `lower`. Schleifen und eigene Funktionen gibt es im Ausdruck nicht; dafür ist
Python da.

## Werkzeuge aus Werkzeugen

`category: composite` rechnet mit Schritten wie ein Bauplan. Ein Schritt darf ein anderes
Werkzeug benutzen, auch wieder ein zusammengesetztes:

```yaml
requires: {tool: 1}
spec:
  steps:
    inside: {use: shovel@1, take: middle, with: {one: one, two: two}}
    warmer: {expr: "inside - outside"}
```

- `with` füllt Eingänge **und Einstellungen** des Werkzeugs, mit einem Namen oder einem
  Ausdruck. Fehlt ein so übergebener Wert, ist die Antwort unbekannt. Der Vorgabewert springt
  nicht still ein. Dieselbe Einstellung in `with` und `settings` lehnt Prisma ab.
- Jede Stufe nennt eine feste Fassung. Der Vertrag hält die ganze Kette in `lock`.
- Kreise (`tool_cycle`) und mehr als 8 Stufen lehnt Prisma beim Prüfen ab. Eine Kette umfasst höchstens
  32 Werkzeuge.
- Die Vorschau einer neuen Fassung nennt alle Werkzeuge und Verträge darüber. Du wählst, welche
  mitgehen. Die Dateien dazwischen ändert Prisma dafür nicht.
- Python-Werkzeuge rufen selbst keine anderen auf. Sie sind ein Schritt in der Kette.

## Eigenes Gedächtnis

`spec.keep` nennt bis zu 16 Angaben mit Typ und Anfangswert, `spec.remember` sagt, welcher
Schritt sie danach setzt. Alles zusammen darf 16 KiB groß sein. Das Gedächtnis gehört zum
Vertrag und zur Stelle in der Kette, übersteht Neustart und Ausfall und beginnt neu, wenn sich
Regel oder Quellen der Stelle ändern. `wake` nennt den Schritt mit dem nächsten Rechentermin.

## Neu anlegen, ausprobieren, benutzen

| Aufruf | Wirkung |
|---|---|
| `create` mit `start` oder `copy` | Entwurf aus einer erklärten Startdatei oder aus Vorhandenem. Eine Kopie erhält eine freie Kennung |
| `trial` (nur du) | rechnet mit aktuellen Werten oder bis zu 7 vergangenen Tagen, höchstens 5.000 Schritte und 20 Sekunden. Schreibt nichts |
| `usable` | alle Quellen, Antworten und Werkzeuge mit Typ. Den jetzigen Wert siehst nur du, ein KI-Zugang nicht |

Ein unfertiger Text darf im Entwurf bleiben. Fehler nennen die Stelle, zum Beispiel
`port_mismatch:<Schritt>` oder `bounds_required:<Ausgabe>`. `incomplete_requires` heißt: Unter
`requires` fehlt `formula: 1` oder `tool: 1`. Geänderte Dateien schreibt Prisma als lesbares
YAML. Ist eine Fassungsnummer schon vergeben, nimmt der Entwurf die nächste freie.

## Mitgelieferte Regeln als Vorlage

`day_phase`, `day_kind` und `room_dark` liegen als Bauplan bei, ihre Rechnung als lesbare
Werkzeuge. Sie werden nie von selbst aktiv. Die festen Zweige bleiben, bis du umstellst.

Die Seite „Tagesphase“ erkennt jeden Bauplan, der eine Liste `phases` liefert. Jeder Eintrag
braucht `name` und `start`; `end`, `main` (morning, day, evening, night) und `date` sind
freiwillig.

Fünf Beispiele, die nur aus Dateien bestehen: [docs/playground](../playground/README.md).

## Rechentakt

Ein Bauplan kann Messwerte bremsen, die sehr oft kommen:

```yaml
schedule: {"on": [input_change, settings_change, start_up], min_interval_s: 10, max_wait_s: 30}
```

- Der erste Wert rechnet sofort. Bis `min_interval_s` nach dem Beginn dieser Rechnung wartet
  jeder weitere Wert. Zum festen Termin zählt nur der jüngste. Neue Werte verschieben ihn nicht.
- `max_wait_s` gilt nur unter Last: Dann darf ein Wert länger warten, höchstens so lange.
  Ohne Angabe bleibt es auch unter Last beim Mindestabstand.
- Es warten nur Zahlen gleicher Güte. Ein Wechsel von Güte, Text, Zeitpunkt oder Ja/Nein, ein
  Ereignis und eine eigene Fälligkeit rechnen sofort. Läuft die Antwort vorher ab, rechnet
  Prisma rechtzeitig neu.
- Eine Python-Antwort gehört zu den Eingängen, mit denen sie bestellt wurde. Neuere Werte
  kommen zum nächsten Termin dran.
- Zähler, Summen, Ereignisse, Zeitglieder und alles andere mit Gedächtnis lehnen den Takt mit
  `pace_remembers` ab. Dort zählt jeder Wert.

Ohne Angabe rechnet jeder Wert sofort. Mitgelieferte Baupläne und feste Vorlagen haben keinen
Takt. Die Termine stehen nur im Arbeitsspeicher, denn ein Neustart rechnet ohnehin.

## Fassungen

Der Bauplan hält die Quelltexte seiner Werkzeuge in `lock`. Damit ist eine Definition ohne
weitere Ablage lauffähig und wandert mit einem Export der Konfiguration mit. Der Digest bindet
die Originalbytes und die sortierte Liste der gesperrten Fassungen.

Eine neue Werkzeugfassung ändert zunächst nichts. Die Vorschau zeigt alle Verträge, die eine
andere Fassung derselben Kennung nutzen; du wählst, welche wechseln. Gewechselte Verträge
laufen unter `blueprint.<id>.<variant>`, die übrigen bleiben unverändert. Zurück auf die
Fassungen der Datei heißt zurück auf den schlichten Typ.

Gemerkter Stand wandert beim Wechsel mit, wenn Regeln und Quellen des Schritts gleich
bleiben; sonst beginnt er neu. Kein Verlauf belegt, was ein Werkzeug vor dem Zeitfenster
wusste. Der Vergleich meldet deshalb bei merkenden Schritten `tool_state_unknown` und ist
„unvollständig beurteilbar“: Du übernimmst mit einem Klick, eine KI legt dir die Karte vor.

`migration` trägt Einstellungen beim Versionswechsel eines Bauplans in beide Richtungen.
`export` liefert den Bauplan samt seinen Werkzeugen, `import` prüft jeden Digest.

## Leser

`readers` (nur du, nicht CLI oder MCP) hält fest, welches Plugin welchen Vertrag liest. Die
Erwartung je Feld nennt Typ, Einheit, Grenzen, Auswahlwerte, Frist und `empty`.

- Die neue Antwortmenge passt nicht: `incompatible_reader`, der Wechsel ist gesperrt.
- Keine oder eine veraltete Meldung: „unvollständig beurteilbar“. Du kannst übernehmen, eine
  KI legt dir die Karte vor.
- Ändern sich Erwartungen zwischen Vorschau und Wechsel, ist der Plan hinfällig.

Heute ist die eingetragene Liste die einzige Quelle. Die SDK-Meldung aus Kaleido #33 wird als
weiterer Eintrag in `slots.READERS` eingesteckt und muss nur `rules.readers.Report` liefern.
Der Rückkanal zum Plugin gehört zu Kaleido #24.

## Python-Schritte im laufenden Vertrag

Eine Auswertung wartet nie auf den Rechenprozess. Sie vermerkt Eingaben und Digest, `tool_runs`
rechnet außerhalb des Schreibers und schreibt genau für diese Eingaben zurück. Bis dahin gilt die
letzte gültige Antwort unverändert mit ihrer echten Zeit weiter, höchstens 30 Sekunden. Danach und
bei einem Vertrag ohne frühere Antwort meldet er `unknown` mit `calculation_pending`. Fällt eine
Quelle aus, ist die Antwort sofort unbekannt. Überholte Antworten werden verworfen. Schlägt
die Rechnung fehl, folgt frühestens nach einer Minute ein neuer Versuch. Ohne verfügbaren
Ausführer lässt sich ein solcher Vertrag nicht aktivieren.

## Nachweise

`dev/playground_smoke.py` spielt die fünf Abnahmefälle aus #346 in CI auf dem fertigen Image,
`tests/test_playground_cases.py` dieselben Fälle ohne Container.

`tests/test_toolbox_matrix.py` führt 22 Arten und den Bauplan durch N1 bis N7 (161 Nachweise).
`test_readers.py`, `test_tool_runs.py`, `test_extension_moving.py` und
`test_extension_views.py` decken Leserprofile, Python-Schritte, Umzug und Rechte ab.

## Antworten wie ein fester Vertrag (`evidence: tracked`)

Paket 7 (#316). Zwei Angaben erlauben einem Bauplan dieselbe Antwort wie eine fest eingebaute
Vorlage. Ohne sie bleibt jeder Bauplan und jedes Werkzeug, wie es war.

| Angabe | Wirkung |
|---|---|
| `evidence: tracked` im Bauplan | Die Antwort übernimmt Status, Güte, Gründe, Belege und Herkunft der Angaben, die sie entschieden haben. Überbrückte Werte zählen. Jede Ausgabe hat einen eigenen Status. |
| `arithmetic: binary64` im `spec` von `calculation` und `formula` | Rechnet in Gleitkommazahlen und genau in der geschriebenen Reihenfolge. Dazu kommen `exp`, `ln`, `sin`, `cos`, `radians`, `mod`, `min`, `max` und `sum(a, b, c)`. |

Mit `evidence: tracked` gilt:

- Nur Rechnungen sind erlaubt: kein Speicher, kein Zeitplan, keine Voraussetzungen, kein `problem`.
- Zahlen brauchen keine Grenzen, Einstellungen schon.
- Bei `and` entscheidet das erste bekannte Nein allein, bei `or` das erste bekannte Ja.
- Eine Ausgabe darf mit `required: false` fehlen und mit `origin` sagen, dass sie berechnet ist.
- Scheitert eine Rechnung, meldet der Vertrag `evaluation_error`, wie jede feste Vorlage.
- `fixture: true` übernimmt das Kennzeichen „Testdaten“, das einige Vorlagen aus 1.3.0 setzen.
- Der Verlauf bekommt nur dann eine neue Zeile, wenn sich etwas ändert.
