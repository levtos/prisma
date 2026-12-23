# Prisma 2.0 · Abnahme Teil 2

Gebaute Oberfläche neben den freigegebenen Bildern, für [#323](https://github.com/Levtos/prisma/issues/323) (Teil von [#303](https://github.com/Levtos/prisma/issues/303)). Jedes Bild zeigt dieselbe Ansicht bei 1280, 768 und 360 px. Alle Werte gehören zu einem erfundenen Haushalt.

**Ergebnis:** 14 von 85 Vorlagen sind erfüllt, 71 weichen mit Grund ab, keine fehlt.

„Abweichend“ heißt: Aufbau und Aussehen folgen der Vorlage, aber etwas Sichtbares ist mit Absicht anders. Meist zeigt das Bild einen Wert, den Prisma nicht kennt, oder es fehlt ein Weg, den es heute schon gibt.

## Gilt für alle Ansichten

- „Entwurf · Beispielwerte“, „Alle Vorlagen“ und der Eintrag Somnus gehören nur zum Klickmodell und fehlen.
- Prisma nutzt die Systemschrift. Buchstaben können deshalb etwas anders aussehen.
- Namen, Uhrzeiten und Werte stammen aus dem Beispielhaus. Andere Namen allein gelten nicht als Abweichung.
- Der Weg zurück heißt nach der Seite, zu der er führt.
- Datum und Uhrzeit in Eingabefeldern stellt Firefox dar. Die Bilder stammen aus einem englischen Firefox.

## So wurde geprüft

- Firefox, gebaute Oberfläche: jede Ansicht bei 360, 768 und 1280 px, im schmalen Home-Assistant-Rahmen und in niedriger Fensterhöhe. Nichts lässt sich seitlich schieben.
- Hauptseiten zusätzlich hell und nur mit der Tastatur (`frontend/browser/ux-teil-2.spec.ts`).
- Großer Haushalt mit 104 Verträgen: `frontend/browser/ux-grosser-haushalt.spec.ts`.
- Nicht geprüft: ein echter Home-Assistant-Supervisor mit Ingress. Das bleibt beim Test auf der Anlage.

## Quellen

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Meine Quellen | [Dunkel](bilder/quellen.webp) · [Hell](bilder/quellen-hell.webp) · [Vorlage](../../mockups/bilder/quellen.webp) | abweichend | Zeigt alle Quellen des Beispielhauses, also mehr Zeilen. Der Satz beim Kalender nennt seinen echten Zustand. |
| Fenster in der Küche | [Dunkel](bilder/quelle.webp) · [Hell](bilder/quelle-hell.webp) · [Vorlage](../../mockups/bilder/quelle.webp) | abweichend | Die Art heißt wie in Prisma („Kontaktsensoren“). Der Satz unter „Verbindung ändern“ ist allgemein, weil dort jedes passende Gerät wählbar ist. |
| Quelle hinzufügen | [Dunkel](bilder/hinzu.webp) · [Vorlage](../../mockups/bilder/hinzu.webp) | erfüllt | – |
| Gerät suchen | [Dunkel](bilder/geraet.webp) · [Vorlage](../../mockups/bilder/geraet.webp) | abweichend | Jede Zeile nennt Gerät, Art, Raum und Wert. Das bisher verbundene Gerät ist gekennzeichnet. |
| Von Hand eintragen | [Dunkel](bilder/angabe.webp) · [Vorlage](../../mockups/bilder/angabe.webp) | abweichend | Das Feld heißt wie die Quelle mit Einheit. Beginn und Ende sind leer. Darunter stehen die bisherige Angabe und wer sie nutzt. |
| Ohne Ende verwenden? | [Dunkel](bilder/dauerhaft.webp) · [Vorlage](../../mockups/bilder/dauerhaft.webp) | abweichend | Als Rückfrage ohne Kreuz. „Abbrechen“ schließt sie. |
| Angabe zurücknehmen? | [Dunkel](bilder/zurueck.webp) · [Vorlage](../../mockups/bilder/zurueck.webp) | abweichend | Der Satz nennt die Quelle beim Namen. Als Rückfrage ohne Kreuz. „Abbrechen“ schließt sie. |
| Andere Art verwenden | [Dunkel](bilder/umziehen.webp) · [Vorlage](../../mockups/bilder/umziehen.webp) | abweichend | Das vorhandene Umzugsformular mit allen Angaben statt der kurzen Fassung. Sonst fiele eine Prüfung weg. |
| Verknüpfung | [Dunkel](bilder/verknuepfung.webp) · [Vorlage](../../mockups/bilder/verknuepfung.webp) | abweichend | Zusätzlich „Alle Einstellungen“. „Prüfen“ ist gesperrt, bis du etwas geändert hast, und sagt das daneben. |
| Benötigte Quellen | [Dunkel](bilder/abhaengig.webp) · [Vorlage](../../mockups/bilder/abhaengig.webp) | abweichend | Zusätzlich „Alle Einstellungen“. „Prüfen“ ist gesperrt, bis du etwas geändert hast, und sagt das daneben. |
| Quelle bearbeiten | [Dunkel](bilder/pflege.webp) · [Vorlage](../../mockups/bilder/pflege.webp) | abweichend | Die Art lässt sich hier nicht ändern; darunter steht der Weg dafür. Zusätzlich „Alle Einstellungen“. „Prüfen“ ist gesperrt, bis du etwas geändert hast, und sagt das daneben. |
| Verbindung entfernen? | [Dunkel](bilder/trennen.webp) · [Vorlage](../../mockups/bilder/trennen.webp) | abweichend | Öffnet über der Verknüpfung und nennt die betroffenen Verträge. Als Rückfrage ohne Kreuz. „Abbrechen“ schließt sie. |
| Aktualität | [Dunkel](bilder/aktualitaet.webp) · [Hell](bilder/aktualitaet-hell.webp) · [Vorlage](../../mockups/bilder/aktualitaet.webp) | abweichend | Zusätzlich „Temperaturen“ aus dem Beispielhaus und „Alle Fristen und Arten“, damit Arten weiter anlegbar sind. |
| Art bestätigen | [Dunkel](bilder/typ.webp) · [Vorlage](../../mockups/bilder/typ.webp) | abweichend | Nennt die Quelle und den Vorschlag. „Prüfen“ geht erst nach einer Auswahl. |
| Gemeinsame Frist | [Dunkel](bilder/frist-regel.webp) · [Vorlage](../../mockups/bilder/frist-regel.webp) | abweichend | Versuche und Pause stehen hier nur zum Lesen unter „Erneut nachfragen“, mit Link zum Vertrag ([Zwischenprüfung](https://github.com/Levtos/prisma/issues/323#issuecomment-7989821380)). Zusätzlich „Wie gilt die Meldung?“. |
| Nur in der Küche | [Dunkel](bilder/einzeln.webp) · [Vorlage](../../mockups/bilder/einzeln.webp) | abweichend | Wie „Gemeinsame Frist“: Versuche und Pause nur zum Lesen, zusätzlich „Wie gilt die Meldung?“. Der Titel nennt die Quelle. |
| Gleiche Regeln verbinden | [Dunkel](bilder/buendeln.webp) · [Vorlage](../../mockups/bilder/buendeln.webp) | abweichend | Fragt nach dem Namen der gemeinsamen Frist statt nach Zahlen, weil die Zeiten schon gleich sind. Nachfragen nur zum Lesen. |

## Kataloge

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Kataloge | [Dunkel](bilder/katalog.webp) · [Hell](bilder/katalog-hell.webp) · [Vorlage](../../mockups/bilder/katalog.webp) | erfüllt | – |
| Wolkengarten | [Dunkel](bilder/eintrag.webp) · [Vorlage](../../mockups/bilder/eintrag.webp) | abweichend | Unter dem Titel steht der Katalog. „Prüfen“ ist gesperrt, bis du etwas geändert hast, und sagt das daneben. |
| Haupteintrag wählen | [Dunkel](bilder/variante.webp) · [Vorlage](../../mockups/bilder/variante.webp) | erfüllt | – |
| Gemeinsam ändern | [Dunkel](bilder/gruppe.webp) · [Vorlage](../../mockups/bilder/gruppe.webp) | abweichend | Zusätzlich ein Suchfeld, weil echte Kataloge viele Einträge haben. |
| Zwei Einträge ändern | [Dunkel](bilder/beispiel-auswahl.webp) · [Vorlage](../../mockups/bilder/beispiel-auswahl.webp) | abweichend | Nennt die echte Zahl der betroffenen Verträge statt eines festen Satzes. |
| Wertelisten | [Dunkel](bilder/werte.webp) · [Vorlage](../../mockups/bilder/werte.webp) | abweichend | Die Felder heißen je Wert, zum Beispiel „„calm“ bedeutet“. Rechts stehen die echten Nutzer (hier keine), „Neue Fassung“ und „Alle Einstellungen“. |
| Klassen verwalten | [Dunkel](bilder/klassen.webp) · [Vorlage](../../mockups/bilder/klassen.webp) | abweichend | Rechts stehen die echten Nutzer (hier keine), „Neue Fassung“ und „Alle Einstellungen“. „Prüfen“ ist gesperrt, bis du etwas geändert hast, und sagt das daneben. |
| Katalog · Änderungen | [Dunkel](bilder/katalogstand.webp) · [Vorlage](../../mockups/bilder/katalogstand.webp) | abweichend | Zählt die geänderten Einträge, nicht die Klassen. |

## Mailbox

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Mailbox · Kalender | [Dunkel](bilder/kalender.webp) · [Hell](bilder/kalender-hell.webp) · [Vorlage](../../mockups/bilder/kalender.webp) | abweichend | „Reicht der Kalender?“ statt „Andere Beispiele ansehen“, zusätzlich „Alle Einstellungen“. Jeder Kalender zeigt seinen echten Stand. |
| Hauptkalender | [Dunkel](bilder/kalenderquelle.webp) · [Vorlage](../../mockups/bilder/kalenderquelle.webp) | abweichend | „Prüfen“ ist gesperrt, bis du etwas geändert hast, und sagt das daneben. |
| Tag wählen | [Dunkel](bilder/kalendertag.webp) · [Vorlage](../../mockups/bilder/kalendertag.webp) | abweichend | Der Untertitel lautet „So zählt Prisma diesen Tag“. Die Gründe sind Sätze, keine Links. |
| Reicht der Kalender? | [Dunkel](bilder/kalenderstatus.webp) · [Vorlage](../../mockups/bilder/kalenderstatus.webp) | abweichend | Zeigt den echten Zustand jedes Kalenders statt vier Beispiele. |
| Wörter für „Urlaub“ | [Dunkel](bilder/urlaub.webp) · [Vorlage](../../mockups/bilder/urlaub.webp) | abweichend | „Prüfen“ ist gesperrt, bis du etwas geändert hast, und sagt das daneben. |
| Wörter für „Krank“ | [Dunkel](bilder/krank.webp) · [Vorlage](../../mockups/bilder/krank.webp) | abweichend | „Prüfen“ ist gesperrt, bis du etwas geändert hast, und sagt das daneben. |
| Wörter für „Abwesend“ | [Dunkel](bilder/abwesend.webp) · [Vorlage](../../mockups/bilder/abwesend.webp) | abweichend | „Prüfen“ ist gesperrt, bis du etwas geändert hast, und sagt das daneben. |
| Letztes Wort entfernen? | [Dunkel](bilder/wort-loeschen.webp) · [Vorlage](../../mockups/bilder/wort-loeschen.webp) | abweichend | Als Rückfrage ohne Kreuz. „Abbrechen“ schließt sie. |
| Wohin gehört „Auszeit“? | [Dunkel](bilder/altwort.webp) · [Vorlage](../../mockups/bilder/altwort.webp) | abweichend | „Prüfen“ ist gesperrt, bis du etwas geändert hast, und sagt das daneben. |

## Entwürfe und Versionen

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Änderungen · Entwürfe | [Dunkel](bilder/entwuerfe.webp) · [Hell](bilder/entwuerfe-hell.webp) · [Vorlage](../../mockups/bilder/entwuerfe.webp) | abweichend | „KI-Aktivierungen“ hat noch keinen Weg (Paket 6, #309). Zusätzlich „Alle Einstellungen“. Die Entwürfe sind die des Beispielhauses. |
| Längere Wartezeit | [Dunkel](bilder/entwurf.webp) · [Vorlage](../../mockups/bilder/entwurf.webp) | abweichend | Statt eines einzelnen Feldes die Liste der echten Änderungen. „Auf aktuellen Stand bringen“ ist gesperrt und sagt warum. Zusätzlich „Alle Einstellungen“. |
| Entwurf anlegen | [Dunkel](bilder/kopie.webp) · [Vorlage](../../mockups/bilder/kopie.webp) | abweichend | Das Feld heißt „Name (freiwillig)“ und ist vorausgefüllt. Öffnet über dem Entwurf. |
| Du hast noch Eingaben | [Dunkel](bilder/verlassen.webp) · [Vorlage](../../mockups/bilder/verlassen.webp) | erfüllt | – |
| Im Entwurf speichern? | [Dunkel](bilder/entwurfdiff.webp) · [Vorlage](../../mockups/bilder/entwurfdiff.webp) | erfüllt | – |
| Dein Entwurf ist gespeichert | [Dunkel](bilder/gespeichert.webp) · [Vorlage](../../mockups/bilder/gespeichert.webp) | abweichend | Nennt, was geändert wurde, statt einer festen Zahl. |
| Entwurf übernehmen? | [Dunkel](bilder/uebernahme.webp) · [Vorlage](../../mockups/bilder/uebernahme.webp) | abweichend | Öffnet über dem Entwurf und ist breiter, weil es bei großen Entwürfen alle Folgen und Bestätigungen zeigt. |
| Welche Zeit soll gelten? | [Dunkel](bilder/konflikt.webp) · [Vorlage](../../mockups/bilder/konflikt.webp) | abweichend | Nichts ist vorausgewählt, damit du bewusst entscheidest. Zusätzlich „Alle Einstellungen“. |
| Alte Entwürfe löschen? | [Dunkel](bilder/aufraeumen.webp) · [Vorlage](../../mockups/bilder/aufraeumen.webp) | abweichend | Die Zeilen nennen die Grundlage, nur überholte Entwürfe sind vorausgewählt, der Lösch-Knopf ist rot. |
| Versionen · Gesamtstände | [Dunkel](bilder/versionen.webp) · [Hell](bilder/versionen-hell.webp) · [Vorlage](../../mockups/bilder/versionen.webp) | abweichend | Die Zeilen führen zur ganzen Ansicht des Stands. Zusätzlich „Alle Einstellungen“. |
| Was ist anders? | [Dunkel](bilder/vergleich.webp) · [Vorlage](../../mockups/bilder/vergleich.webp) | erfüllt | – |
| Versionen · Werkzeuge | [Dunkel](bilder/stand-werkzeug.webp) · [Vorlage](../../mockups/bilder/stand-werkzeug.webp) | abweichend | Zeilen heißen „Fassung 1, 2, 3“ ohne Datum, denn ein Datum ist nicht gespeichert. |
| Versionen · Baupläne | [Dunkel](bilder/stand-bauplan.webp) · [Vorlage](../../mockups/bilder/stand-bauplan.webp) | abweichend | Zeilen heißen „Fassung 1, 2, 3“ ohne Datum, denn ein Datum ist nicht gespeichert. |
| Versionen · Verträge | [Dunkel](bilder/stand-vertrag.webp) · [Vorlage](../../mockups/bilder/stand-vertrag.webp) | abweichend | Zusätzlich „Frühere Antworten ansehen“. Rechts steht der echte Unterschied zu jetzt. |
| Wechsel zurück prüfen | [Dunkel](bilder/rueckweg.webp) · [Vorlage](../../mockups/bilder/rueckweg.webp) | erfüllt | – |

## Dateien und Aufträge

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Dateien | [Dunkel](bilder/dateien.webp) · [Hell](bilder/dateien-hell.webp) · [Vorlage](../../mockups/bilder/dateien.webp) | erfüllt | – |
| Sicherung prüfen | [Dunkel](bilder/sichern.webp) · [Vorlage](../../mockups/bilder/sichern.webp) | abweichend | Zusätzlich „Messwerte und Verlauf sind nicht dabei.“ |
| Datei einlesen | [Dunkel](bilder/einlesen.webp) · [Vorlage](../../mockups/bilder/einlesen.webp) | abweichend | Zeigt Raum und Gruppe aus der Datei und bisher. Kein Versprechen über eigene Fristen und Klassen. Eine zweite Karte trägt die Knöpfe und den Rest der Datei. Zusätzlich „Für Fachleute“. |
| Aufträge | [Dunkel](bilder/auftraege.webp) · [Hell](bilder/auftraege-hell.webp) · [Vorlage](../../mockups/bilder/auftraege.webp) | abweichend | Aufträge heißen nach ihrer Art. Prisma meldet keinen Anteil („184 von 365“) und keine Uhrzeit bei unklarem Ausgang. Zusätzlich „Aktualisieren“. |
| Jahresprüfung läuft | [Dunkel](bilder/auftrag.webp) · [Vorlage](../../mockups/bilder/auftrag.webp) | abweichend | Ohne Fortschrittsbalken und Tageszähler, weil Prisma keinen Anteil meldet. Stattdessen die vergangene Zeit. |
| Prüfung abbrechen? | [Dunkel](bilder/stopp.webp) · [Vorlage](../../mockups/bilder/stopp.webp) | erfüllt | – |

## Einstellungen

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Einstellungen | [Dunkel](bilder/einstellungen.webp) · [Hell](bilder/einstellungen-hell.webp) · [Vorlage](../../mockups/bilder/einstellungen.webp) | erfüllt | – |
| Wie geht es Prisma? | [Dunkel](bilder/status.webp) · [Hell](bilder/status-hell.webp) · [Vorlage](../../mockups/bilder/status.webp) | abweichend | Die Zeile nennt den echten Befund, die Version ist die echte. Zusätzlich „Alle Einzelheiten“. |
| Ausgabe pausiert | [Dunkel](bilder/pause.webp) · [Vorlage](../../mockups/bilder/pause.webp) | abweichend | Zusätzlich der Hinweis zur Pause, der überall oben steht, und „Ausgabe anhalten oder fortsetzen“. |
| Prisma einrichten | [Dunkel](bilder/einrichten.webp) · [Vorlage](../../mockups/bilder/einrichten.webp) | abweichend | Zusätzlich „Einrichtungsassistent öffnen“ und „Alle Einzelheiten“. |
| Wo liegen deine Angaben? | [Dunkel](bilder/ablage.webp) · [Vorlage](../../mockups/bilder/ablage.webp) | erfüllt | – |
| Ist alles bereit? | [Dunkel](bilder/anbindung.webp) · [Vorlage](../../mockups/bilder/anbindung.webp) | erfüllt | – |
| Anbindung ersetzen? | [Dunkel](bilder/ersetzen.webp) · [Vorlage](../../mockups/bilder/ersetzen.webp) | abweichend | Prisma kann die Anbindung nicht selbst ersetzen. Das Fenster sagt, was zuerst in Home Assistant zu tun ist. |
| Verbindungen | [Dunkel](bilder/verbindung.webp) · [Vorlage](../../mockups/bilder/verbindung.webp) | abweichend | Zusätzlich „Alle Einzelheiten“. |
| Personen | [Dunkel](bilder/personen.webp) · [Hell](bilder/personen-hell.webp) · [Vorlage](../../mockups/bilder/personen.webp) | abweichend | Bild und Figur gelten nur in diesem Browser, der Knopf heißt darum „Übernehmen“. Im Beispielhaus gibt es eine Person. |
| Eigenes Bild für Mika | [Dunkel](bilder/bild.webp) · [Vorlage](../../mockups/bilder/bild.webp) | abweichend | Echte Dateiauswahl statt „Beispiel wählen“, höchstens 200 KB. |
| Aussehen | [Dunkel](bilder/darstellung.webp) · [Vorlage](../../mockups/bilder/darstellung.webp) | abweichend | Die Vorschau nennt die echte Uhrzeit und zeigt einen Beispielhinweis. Darunter steht, dass die Wahl nur in diesem Browser gilt. |
| Wann soll ich Bescheid sagen? | [Dunkel](bilder/meldungen.webp) · [Vorlage](../../mockups/bilder/meldungen.webp) | abweichend | Prisma kennt keine Entwarnung und keine Höchstzahl je Grund. Darum stehen die Einstellungen da, die es gibt. |
| Wie lange bleiben deine Werte? | [Dunkel](bilder/aufbewahrung.webp) · [Vorlage](../../mockups/bilder/aufbewahrung.webp) | abweichend | Zusätzlich „Für Fachleute“. |
| Ältere Werte verlieren? | [Dunkel](bilder/verlust.webp) · [Vorlage](../../mockups/bilder/verlust.webp) | erfüllt | – |

## Expertenbereich

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Expertenbereich | [Dunkel](bilder/experten.webp) · [Hell](bilder/experten-hell.webp) · [Vorlage](../../mockups/bilder/experten.webp) | abweichend | Zusätzlich der Satz, dass der Bereich keine weiteren Rechte gibt. |
| Vorlagen | [Dunkel](bilder/vorlagen.webp) · [Hell](bilder/vorlagen-hell.webp) · [Vorlage](../../mockups/bilder/vorlagen.webp) | abweichend | Zeigt alle mitgelieferten Vorlagen mit ihren Fragen, zusätzlich „Vorlagen verwalten und ergänzen“ und „Eingebaute Vorlagen“. Die eigene Vorlage hat keinen offenen Entwurf. |
| Öffnung | [Dunkel](bilder/vorlage.webp) · [Vorlage](../../mockups/bilder/vorlage.webp) | abweichend | „Fassung 1“ statt eines Datums. Mitgelieferte Vorlagen haben kein „Neue Fassung prüfen“ und „Verträge umstellen“. „Wird benutzt für“ steht als eigener Abschnitt. Zusätzlich „Alle Einzelheiten“. |
| Wie wechselt der Schlafzustand? | [Dunkel](bilder/ablauf.webp) · [Vorlage](../../mockups/bilder/ablauf.webp) | abweichend | Zeigt die vier echten Zustände mit den Gründen aus den Regeln. Sätze, die Prisma nicht belegen kann, fehlen. |
| Was gehört zusammen? | [Dunkel](bilder/zusammenhang.webp) · [Hell](bilder/zusammenhang-hell.webp) · [Vorlage](../../mockups/bilder/zusammenhang.webp) | abweichend | Mit „Anfangen bei“ und der ganzen echten Kette. „Entwurf ansehen“ erscheint nur mit offenem Entwurf. |
| Fehlersuche | [Dunkel](bilder/diagnose.webp) · [Hell](bilder/diagnose-hell.webp) · [Vorlage](../../mockups/bilder/diagnose.webp) | abweichend | Der Grund ist der echte. „Ablauf neu starten“ erscheint nur, wenn es geht. Zusätzlich „Alle Einzelheiten“. |
| Was war damals bekannt? | [Dunkel](bilder/nachweis.webp) · [Vorlage](../../mockups/bilder/nachweis.webp) | abweichend | Zeigt die echten Einträge des Verlaufs. Die Beispiele für alte und beschädigte Nachweise gibt es so nicht. |
| Weckplan neu starten? | [Dunkel](bilder/eingriff.webp) · [Vorlage](../../mockups/bilder/eingriff.webp) | abweichend | Die vorhandene Rückfrage mit betroffenen Verträgen, Grund und Häkchen bleibt, damit keine Sicherung wegfällt. |
| Wie viel Zeit bleibt? | [Dunkel](bilder/wiederanlauf.webp) · [Vorlage](../../mockups/bilder/wiederanlauf.webp) | abweichend | Mit Auswahl des Vertrags und echten Zeiten. |
| Protokoll | [Dunkel](bilder/protokoll.webp) · [Hell](bilder/protokoll-hell.webp) · [Vorlage](../../mockups/bilder/protokoll.webp) | abweichend | Echte Einträge mit „Von: …“ oder „Wer, wurde nicht erfasst.“ Zusätzlich „Alle Einzelheiten“. |
| Einträge übertragen | [Dunkel](bilder/uebertragen.webp) · [Vorlage](../../mockups/bilder/uebertragen.webp) | abweichend | Ein Satz sagt, was mit gleichen Namen wirklich geschieht. Ohne Wahl und Häkchen, die es nicht gibt. „Klassen“ statt „Datei wählen“. |
| Katalogpflege | [Dunkel](bilder/katalogpflege.webp) · [Hell](bilder/katalogpflege-hell.webp) · [Vorlage](../../mockups/bilder/katalogpflege.webp) | abweichend | Die Zeilen sind Ansichten ohne vorab gezählte Funde und ohne Häkchen. |
| Eintrag entfernen? | [Dunkel](bilder/bereinigen.webp) · [Vorlage](../../mockups/bilder/bereinigen.webp) | abweichend | Zuerst die vorhandene Auswahl, darüber die Rückfrage. Sie nennt zusätzlich die Zähler, die zurückgesetzt werden. |
| Bereich leeren? | [Dunkel](bilder/leeren.webp) · [Vorlage](../../mockups/bilder/leeren.webp) | abweichend | Zuerst die vorhandene Auswahl, darüber die Rückfrage. Sie nennt zusätzlich die Zähler, die zurückgesetzt werden. |
| Betrieb | [Dunkel](bilder/betrieb.webp) · [Hell](bilder/betrieb-hell.webp) · [Vorlage](../../mockups/bilder/betrieb.webp) | abweichend | Ohne „Start“, „Bei hoher Last“ und „Pause ansehen“, weil Prisma dafür nichts hat. Die Einstellung wird aus einer Liste gewählt. |
| Beim nächsten Start | [Dunkel](bilder/neustart.webp) · [Vorlage](../../mockups/bilder/neustart.webp) | erfüllt | – |
