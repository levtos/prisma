# Nachweise zu Lastenheft Kapitel 10 (Stand Paket 8)

Je Aufgabe aus dem [Lastenheft §10](lastenheft-prisma-2.0-werkzeugkasten.md#10-abgleich-mit-den-offenen-aufgaben):
Zuständigkeit, Fall, Ergebnis und offene Fremdanteile. Grundlage ist der Zuschnitt
des Lastenhefts; spätere Entscheidungen in den Aufgaben haben Vorrang. Nichts wird
dadurch geschlossen.

**Commit und Lauf.** Alle automatischen Fälle laufen in der CI des Pull Requests zu
Paket 8. Commit und Lauf stehen im Abschlussbericht in
[#312](https://github.com/Levtos/prisma/issues/312).

**Ergebnisse.** *bestanden*: der Fall läuft automatisch und ist grün. *teilweise*:
ein Teil ist nachgewiesen, der Rest steht in der letzten Spalte. *offen*: kein
Nachweis in diesem Repo.

**Für alle Zeilen gilt:** Geprüft wird mit erfundenen Daten. Die Bindung echter
Quellen im Haushalt und die Betriebsfreigabe liegen bei Benni. Die sieben Tage
Dauerlast und sechs Monate Beobachtung laufen erst im Betrieb
([Werkzeuge](operations.md#tagesberichte-für-dauerlast-und-beobachtung)).

## Prisma: als Erweiterung lösbar (17)

Fall jeweils `tests/test_acceptance_variants.py`, Variante mit der Nummer der
Aufgabe: ein eigenes Werkzeug und ein Bauplan kommen nur als Dateien, antworten,
erklären sich, wechseln die Fassung und werden zurückgenommen. Zuständig: Prisma.

| Aufgabe | Variante | Ergebnis | Offene Fremdanteile |
|---|---|---|---|
| [#259](https://github.com/Levtos/prisma/issues/259) | stabiler Schlüssel aus Schreibweisen | bestanden | Inhalte der Kartusche |
| [#266](https://github.com/Levtos/prisma/issues/266) | Jahrestabelle und Formel | bestanden | eigene Stützpunkte |
| [#268](https://github.com/Levtos/prisma/issues/268) | Quellenwahl Katalog vor Gerät | bestanden | echter Katalog und Gerät |
| [#275](https://github.com/Levtos/prisma/issues/275) | eigene Hell-Dunkel-Grenzen | bestanden | eigene Grenzwerte |
| [#276](https://github.com/Levtos/prisma/issues/276) | „irgendeine Lampe an“ mit Lücke | bestanden | Lampengruppe |
| [#277](https://github.com/Levtos/prisma/issues/277) | Stellung in drei Stufen | bestanden | Nutzung in Luma |
| [#278](https://github.com/Levtos/prisma/issues/278) | Tür, dann Bewegung | bestanden | Melder |
| [#279](https://github.com/Levtos/prisma/issues/279) | Wiedergabewort zu Pause | bestanden | Player |
| [#280](https://github.com/Levtos/prisma/issues/280) | neuer fester Anlass | bestanden | eigene Anlässe |
| [#281](https://github.com/Levtos/prisma/issues/281) | dreifacher Tastendruck | bestanden | Taster |
| [#282](https://github.com/Levtos/prisma/issues/282) | Zeitfenster nach Minute | bestanden | Nutzung in Luma |
| [#283](https://github.com/Levtos/prisma/issues/283) | Arbeit beim Andocken | bestanden | Quellen |
| [#285](https://github.com/Levtos/prisma/issues/285) | führendes Gerät | bestanden | Player |
| [#286](https://github.com/Levtos/prisma/issues/286) | Einschlafen mit eigener Frist | bestanden | Befehlsweg in Somnus |
| [#288](https://github.com/Levtos/prisma/issues/288) | offene Fenster zählen | bestanden | Fensterkontakte |
| [#290](https://github.com/Levtos/prisma/issues/290) | Mindestdauer samt Neustart | bestanden | Beobachtung im Betrieb |
| [#297](https://github.com/Levtos/prisma/issues/297) | sechs Tagesarten aus Liste | bestanden | eigene Listen; Umzug deckt die Werkzeugprüfung ab |

## Prisma: Kerncode (13)

| Aufgabe | Zuständig | Fall | Ergebnis | Offene Fremdanteile |
|---|---|---|---|---|
| [#106](https://github.com/Levtos/prisma/issues/106) KI-Zugang | Prisma | `test_toolbox_matrix.py` N4, `test_mcp_read.py`, `test_extension_access.py` | bestanden | Freigabe des Zugangs im Betrieb |
| [#137](https://github.com/Levtos/prisma/issues/137) zurückgestellte Architektur | Prisma | [Abschlussprüfung aus Paket 7](https://github.com/Levtos/prisma/issues/137) | teilweise | Vorschlag liegt Benni vor |
| [#151](https://github.com/Levtos/prisma/issues/151) Bedienprüfung | Prisma | Browser-Prüfungen `frontend/browser/` | teilweise | moderierte Bedienprobe |
| [#250](https://github.com/Levtos/prisma/issues/250) Kennung ändern | Prisma | `identity.test.tsx`, `ux-matrix.spec.ts`, [UX-Abnahme](ux/abnahme/teil-1/README.md) | teilweise | in der UX-Abnahme als abweichend vermerkt |
| [#258](https://github.com/Levtos/prisma/issues/258) stockende Übernahme | Prisma | [Messwerte](messwerte-2.0-paket-9.md) | teilweise | Messung im echten Haushalt |
| [#263](https://github.com/Levtos/prisma/issues/263) Wirkungsbeleg | Kaleido, Traber | keiner in Prisma | offen | gemeinsamer Sendeweg dort |
| [#269](https://github.com/Levtos/prisma/issues/269) Folgen bis zum Speichern | Prisma | `test_activation_effects.py` | bestanden | keine |
| [#273](https://github.com/Levtos/prisma/issues/273) Cover | Prisma, Medien- und Quelldienste | `test_binary_input.py` (Eingang, nicht angeschlossen) | teilweise | Ablage und Beschaffung der Bilder |
| [#274](https://github.com/Levtos/prisma/issues/274) Bildschirmreferenz | Prisma, Traber | `test_binary_input.py` (Eingang, nicht angeschlossen) | teilweise | Aufnahme am Gerät über Traber |
| [#284](https://github.com/Levtos/prisma/issues/284) Sammlung Luma | Prisma, Luma | `test_readers.py` | teilweise | Plugin-Anteile in Luma |
| [#289](https://github.com/Levtos/prisma/issues/289) Sammlung Umbra | Prisma, Kaleido | `test_readers.py` | teilweise | Rückkanal [Kaleido #24](https://github.com/Levtos/kaleido/issues/24) |
| [#294](https://github.com/Levtos/prisma/issues/294) Import, Vorschau, Verlauf | Prisma | `paket-6.spec.ts`, `activation-lifecycle.spec.ts` | teilweise | Abnahme der Befunde durch Benni |
| [#295](https://github.com/Levtos/prisma/issues/295) Handy | Prisma | Browser-Prüfungen bei 360, 768 und 1280 px | teilweise | iPhone in HA-App und Browser |

## Prisma: Projektarbeit (2)

| Aufgabe | Zuständig | Ergebnis |
|---|---|---|
| [#74](https://github.com/Levtos/prisma/issues/74) Arbeitsbasis | Projekt | offen, kein Codefall |
| [#287](https://github.com/Levtos/prisma/issues/287) Somnus-Prüfung | Projekt | offen, kein Codefall; Vertragsbedarf siehe #286 |

## Luma (22)

Alle zuständig: Luma. Kein Prisma-Release nötig.

| Aufgaben | Prisma-Anteil | Fall | Ergebnis | Offene Fremdanteile |
|---|---|---|---|---|
| [#14](https://github.com/Levtos/luma/issues/14), [#16](https://github.com/Levtos/luma/issues/16), [#17](https://github.com/Levtos/luma/issues/17) Bilder | lokaler Bildeingang | `test_binary_input.py` | teilweise | Auswertung und Quelle in Luma |
| [#7](https://github.com/Levtos/luma/issues/7) Einmessen | Datensätze aufnehmen | keiner eigens | offen | Messung in Luma |
| [#19](https://github.com/Levtos/luma/issues/19) Wecklicht | Weckfakten | `test_somnus.py`, `test_wake_port.py` | teilweise | Zusammenspiel Luma und Somnus |
| [#12](https://github.com/Levtos/luma/issues/12) Umschalten und Merken | keiner | – | offen | Luma und [Kaleido #27](https://github.com/Levtos/kaleido/issues/27) |
| [#1](https://github.com/Levtos/luma/issues/1), [#3](https://github.com/Levtos/luma/issues/3), [#4](https://github.com/Levtos/luma/issues/4), [#5](https://github.com/Levtos/luma/issues/5), [#6](https://github.com/Levtos/luma/issues/6), [#8](https://github.com/Levtos/luma/issues/8), [#9](https://github.com/Levtos/luma/issues/9), [#10](https://github.com/Levtos/luma/issues/10), [#11](https://github.com/Levtos/luma/issues/11), [#13](https://github.com/Levtos/luma/issues/13), [#15](https://github.com/Levtos/luma/issues/15), [#18](https://github.com/Levtos/luma/issues/18), [#20](https://github.com/Levtos/luma/issues/20), [#21](https://github.com/Levtos/luma/issues/21), [#22](https://github.com/Levtos/luma/issues/22), [#23](https://github.com/Levtos/luma/issues/23) | gelieferte Fakten, sonst keiner | `test_readers.py` für die erwarteten Antworten | offen | Umsetzung in Luma |

## Kaleido (1)

| Aufgabe | Zuständig | Ergebnis | Offene Fremdanteile |
|---|---|---|---|
| [#27](https://github.com/Levtos/kaleido/issues/27) Fachdaten | Kaleido | offen | Tabellen und Speicherwechsel in Kaleido |

Somnus hatte zum Stichtag keine offene Aufgabe.
