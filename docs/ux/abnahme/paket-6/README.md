# Paket 6 · Werkzeugseiten und Zugang – Abnahmebilder

Prisma 2.0, Paket 6 (#309, Teil von #303). Jedes Bild zeigt nebeneinander 1280, 768 und 360 Pixel Breite, so wie die
[freigegebenen Vorlagen](../../mockups/README.md). Die Daten sind erfunden.

**Ergebnis:** von 27 Vorlagen sind **8 erfüllt, 19 weichen mit Grund ab, keine fehlt.**

## Gilt für alle Ansichten

- **Nur in der Vorlage:** die Fußzeile „Entwurf · Beispielwerte“ und „Alle Vorlagen“ sowie „Somnus“ in der Modulleiste.
  Ein zweites Modul gibt es noch nicht.
- **Schrift:** Die App nutzt die Schrift des Geräts, wie in Teil 1 und 2.
- **Namen und Werte** kommen aus den gespeicherten Daten. Andere Beispielnamen als in der Vorlage zählen nicht als
  Abweichung. Der Zurück-Link heißt nach seinem Ziel.
- **Zwei feste Zugänge:** „Kommandozeile“ und „KI-Verbindung“. „Werkstatt“ und „Lesebuch“ in den Vorlagen sind
  Beispielnamen (entschieden in #309).
- **Datum und Uhrzeit** zeichnet Firefox selbst.

## So wurde geprüft

`frontend/browser/paket-6.spec.ts` läuft mit Firefox gegen den gebauten Stand:

- jede Ansicht mit 360, 768 und 1280 px,
- im schmalen Home-Assistant-Rahmen und bei niedriger Fensterhöhe,
- die Hauptseiten auch hell und nur mit der Tastatur.

Technische Formulare und gemeinsame Personen haben dort zusätzlich Verhaltensprüfungen. Die Vorlage wurde je Ansicht
neben das gebaute Bild gelegt.

## Entscheidungen (8)

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Wartet auf dich | [Dunkel](bilder/wartet.webp) · [Hell](bilder/wartet-hell.webp) · [Vorlage](../../mockups/bilder/wartet.webp) | erfüllt | |
| Prüfung fehlgeschlagen | [Dunkel](bilder/fehlgeschlagen.webp) · [Vorlage](../../mockups/bilder/fehlgeschlagen.webp) | abweichend | „Folgen ansehen“ und „Nur ausprobieren“ fehlen: Ist die Datei ungültig, gibt es nichts zu berechnen. „Ablehnen“ bleibt, sonst bliebe die Vorbereitung liegen. |
| Ein Teil ist noch unklar | [Dunkel](bilder/luecke.webp) · [Vorlage](../../mockups/bilder/luecke.webp) | abweichend | Prisma nennt keine Stunden der Lücke: Es weiß nur, dass frühere Werte fehlen. Zusätzlich „Ablehnen“ mit seiner Folge in einem Satz. |
| Alle Prüfungen bestanden | [Dunkel](bilder/schutz.webp) · [Vorlage](../../mockups/bilder/schutz.webp) | abweichend | Zusätzlich „Ablehnen“. |
| Die KI darf selbst wechseln | [Dunkel](bilder/freie-ki.webp) · [Vorlage](../../mockups/bilder/freie-ki.webp) | abweichend | Die Karte steht auf der bestehenden Seite „Änderungen“ mit ihren Reitern und Entwürfen. |
| Die KI hat ihr Limit erreicht | [Dunkel](bilder/limit.webp) · [Vorlage](../../mockups/bilder/limit.webp) | abweichend | Zusätzlich „Ablehnen“. |
| KI-Aktivierungen | [Dunkel](bilder/ki.webp) · [Hell](bilder/ki-hell.webp) · [Vorlage](../../mockups/bilder/ki.webp) | erfüllt | |
| Durch KI-Zugang | [Dunkel](bilder/ki-detail.webp) · [Vorlage](../../mockups/bilder/ki-detail.webp) | abweichend | Die Zeile „Heizung und Erinnerung“ fehlt: Der gespeicherte Eintrag kennt nur die gewechselten Verträge. Wer mitliest, steht beim Vertrag. Alt und neu wird aus den gespeicherten Fassungen berechnet; sonst steht dort „Fassung 3 → 4“ mit Vergleich. |

## Werkzeuge (11)

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Werkzeuge | [Dunkel](bilder/werkzeuge.webp) · [Hell](bilder/werkzeuge-hell.webp) · [Vorlage](../../mockups/bilder/werkzeuge.webp) | abweichend | Das Suchfeld heißt „Werkzeug suchen“: Es durchsucht alle Werkzeuge, nicht nur Tagesphasen. |
| Bauplan aus Datei | [Dunkel](bilder/werkdatei.webp) · [Vorlage](../../mockups/bilder/werkdatei.webp) | erfüllt | |
| Editor | [Dunkel](bilder/editor.webp) · [Hell](bilder/editor-hell.webp) · [Vorlage](../../mockups/bilder/editor.webp) | abweichend | Felder sind die Startwerte aus dem Bauplan. Zusätzlich „Was ändert sich für andere?“ und „Als Datei sichern“, damit beide Wege erreichbar bleiben. |
| Bauplan speichern | [Dunkel](bilder/bauentwurf.webp) · [Vorlage](../../mockups/bilder/bauentwurf.webp) | erfüllt | |
| Schritte und Tests | [Dunkel](bilder/schritte.webp) · [Vorlage](../../mockups/bilder/schritte.webp) | abweichend | Echte Baupläne haben mehr als drei Angaben und eine Probe. Alle Teile bleiben änderbar, nach den drei Fragen gegliedert und zum Aufklappen. |
| Tagesphase ausprobieren | [Dunkel](bilder/maske.webp) · [Hell](bilder/maske-hell.webp) · [Vorlage](../../mockups/bilder/maske.webp) | abweichend | Felder kommen aus dem Bauplan. Eine Quelle wählst du erst beim Vertrag, nicht in der Probe. Der Knopf nennt den Bauplan, nicht eine feste Uhrzeit. |
| Weitere Eingaben | [Dunkel](bilder/felder.webp) · [Vorlage](../../mockups/bilder/felder.webp) | abweichend | Felder kommen aus dem Bauplan. „Eine weitere Angabe ergänzen“ erscheint nur, wenn eine freiwillige Angabe fehlt. |
| Warum gerade diese Antwort? | [Dunkel](bilder/werkgrund.webp) · [Vorlage](../../mockups/bilder/werkgrund.webp) | abweichend | Die Seite sagt je Schritt, womit er rechnet. Werte je Schritt liefert der Server nicht; die Antwort steht auf der Probe. Die Formel steht unter „Für Fachleute“. |
| Auswirkungen zeigen | [Dunkel](bilder/folgen.webp) · [Hell](bilder/folgen-hell.webp) · [Vorlage](../../mockups/bilder/folgen.webp) | abweichend | Zusätzlich „Was ändert sich für andere?“. |
| Wer soll wechseln? | [Dunkel](bilder/umstellen.webp) · [Vorlage](../../mockups/bilder/umstellen.webp) | abweichend | Zusätzlich „Einen neuen Vertrag anlegen“. „Auswahl prüfen“ ist erst mit einer Auswahl bedienbar. |
| Was ändert sich für andere? | [Dunkel](bilder/ketten.webp) · [Vorlage](../../mockups/bilder/ketten.webp) | abweichend | Die Reihenfolge einer Kette kennt der Server nicht; darum „Fenster → Heizung, Erinnerung“. Die betroffenen Verträge stehen direkt in der Zeile. Die Lücke hat keine Uhrzeit, weil Prisma sie nicht kennt. |

## Zugänge (8)

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Zugänge | [Dunkel](bilder/zugaenge.webp) · [Hell](bilder/zugaenge-hell.webp) · [Vorlage](../../mockups/bilder/zugaenge.webp) | abweichend | Zusätzlich „Für Fachleute“: Die Schlüssel für Anbindungen (Lesen, Verwalten, Zuliefern) bleiben erreichbar. |
| Ein Zugang | [Dunkel](bilder/zugang.webp) · [Vorlage](../../mockups/bilder/zugang.webp) | abweichend | Zusätzlich „Rechte ändern“: Sonst ließe sich nach „Nur bereitstellen“ nur mit neuem Schlüssel wieder mehr erlauben. |
| Notbremse | [Dunkel](bilder/notbremse.webp) · [Vorlage](../../mockups/bilder/notbremse.webp) | erfüllt | |
| Nur bereitstellen | [Dunkel](bilder/bereit.webp) · [Vorlage](../../mockups/bilder/bereit.webp) | erfüllt | |
| Zugang gesperrt | [Dunkel](bilder/gesperrt-ki.webp) · [Vorlage](../../mockups/bilder/gesperrt-ki.webp) | erfüllt | |
| Schlüssel erneuern | [Dunkel](bilder/erneuern.webp) · [Vorlage](../../mockups/bilder/erneuern.webp) | abweichend | Du wählst, ob der bisherige Schlüssel noch 5 oder 15 Minuten gilt (Vorgabe: sofort nicht mehr). Das Fenster schließt über „Abbrechen“, ohne ×. |
| Neuen Schlüssel sichern | [Dunkel](bilder/einmal.webp) · [Vorlage](../../mockups/bilder/einmal.webp) | abweichend | Statt des Hinweises der Vorlage steht dort das verdeckte Schlüsselfeld mit „Anzeigen“ und „Kopieren“. |
| Grenze für die KI | [Dunkel](bilder/grenze.webp) · [Vorlage](../../mockups/bilder/grenze.webp) | erfüllt | |

## Reste aus UX Teil 2 (Teil A)

| Ansicht | Geprüft durch |
| --- | --- |
| Vertragsliste nach Räumen | `vertraege`, `gross-vertraege` und `ux-grosser-haushalt.spec.ts` |
| Meine Quellen mit über 100 Quellen | `quellen`, `gross-quellen` und `ux-grosser-haushalt.spec.ts` |
| Andere Art verwenden | `umziehen` |
| Bereinigen und Bereich leeren | `bereinigen`, `leeren` |
| Ablauf neu starten | `ablauf-neu` |
| Personen für den ganzen Haushalt | `personen`, `bild`, Übernahme in `paket-6.spec.ts`, `tests/test_person_looks.py` |
| Wortlaut und Zeiten bei Meldungen | Tests der betroffenen Seiten (Meldungen, Aufträge, Aktualisieren) |

## Offen, hängt an Kaleido

Formularbaustein und Spiegelung aus Kaleido #33 gibt es noch nicht. Prisma nutzt bis dahin eigene Feldgruppen
(`features/extensions/FieldGroups.tsx`). Sobald Kaleido die Bausteine liefert, werden sie dort ersetzt.
