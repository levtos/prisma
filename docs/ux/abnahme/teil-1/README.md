# Prisma 2.0 · Abnahme Teil 1

Gebaute Oberfläche neben den freigegebenen Bildern, für [#322](https://github.com/Levtos/prisma/issues/322) (Teil von [#303](https://github.com/Levtos/prisma/issues/303)). Jedes Bild zeigt dieselbe Ansicht bei 1280, 768 und 360 px. Alle Werte gehören zu einem erfundenen Haushalt.

**Ergebnis:** 16 von 72 Vorlagen sind erfüllt, 56 weichen mit Grund ab, keine fehlt.

„Abweichend“ heißt: Aufbau und Aussehen folgen der Vorlage, aber etwas Sichtbares ist mit Absicht anders. Meist zeigt das Bild einen Wert, den Prisma nicht kennt, oder es fehlt ein Weg, den es heute schon gibt. Das [Review](https://github.com/Levtos/prisma/pull/321#issuecomment-7957626877) geht vor den Bildern.

## Gilt für alle Ansichten

- „Entwurf · Beispielwerte“, „Alle Vorlagen“ und der Eintrag Somnus gehören nur zum Klickmodell und fehlen.
- Prisma nutzt die Systemschrift und lädt keine Schrift nach. Buchstaben können deshalb etwas anders aussehen.
- Hinter dem Namen eines Vertrags steht kein „für die ganze Wohnung“, denn das weiß Prisma nicht.
- Beim Öffnen eines Fensters bekommt das erste Feld oder der Schließen-Knopf den Fokus. Der Rahmen erscheint nur bei Bedienung mit der Tastatur.
- Uhrzeiten in Eingabefeldern stellt Firefox dar. Die Bilder stammen aus einem englischen Firefox und zeigen dort AM und PM. Ein deutscher Firefox zeigt 24 Stunden.

## Bedienung

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Menü | [Dunkel](bilder/menue.webp) · [Vorlage](../../mockups/bilder/menue.webp) | abweichend | Somnus fehlt in der Liste. Prisma zeigt nur Module, die es wirklich gibt. |
| Mehr | [Dunkel](bilder/mehr.webp) · [Vorlage](../../mockups/bilder/mehr.webp) | erfüllt | – |
| Reihenfolge ändern | [Dunkel](bilder/anordnung.webp) · [Vorlage](../../mockups/bilder/anordnung.webp) | abweichend | Drei echte Blöcke mit Pfeilen, Ziehen und Breite statt des Knopfs „Tauschen“. |

## Zustände

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Willkommen bei Prisma | [Dunkel](bilder/leer.webp) · [Vorlage](../../mockups/bilder/leer.webp) | abweichend | Zusätzlich „Ersten Vertrag anlegen“ und „Sicherung laden“. Beides geht heute schon und bleibt erreichbar. |
| Verbindung wird geprüft | [Dunkel](bilder/laedt.webp) · [Vorlage](../../mockups/bilder/laedt.webp) | erfüllt | – |
| Keine Verbindung | [Dunkel](bilder/offline.webp) · [Vorlage](../../mockups/bilder/offline.webp) | abweichend | Zusätzlich „Letzten Stand ansehen“, damit die alten Antworten erreichbar bleiben. |
| Du darfst nur nachsehen | [Dunkel](bilder/gesperrt.webp) · [Vorlage](../../mockups/bilder/gesperrt.webp) | abweichend | Als Fenster über der Seite, auf der du gerade bist. Deine Eingabe bleibt dadurch sichtbar. |
| Dieses Feld kann ich nicht anzeigen | [Dunkel](bilder/feldfehler.webp) · [Vorlage](../../mockups/bilder/feldfehler.webp) | abweichend | Steht auf der Seite des betroffenen Vertrags mit seinen Reitern, nicht auf einer allgemeinen Seite. |
| Noch keine Messung | [Dunkel](bilder/messung.webp) · [Vorlage](../../mockups/bilder/messung.webp) | abweichend | Steht auf der Seite des betroffenen Vertrags mit seinen Reitern. |
| Dieser Vertrag ist ausgeschaltet | [Dunkel](bilder/ausgeschaltet.webp) · [Vorlage](../../mockups/bilder/ausgeschaltet.webp) | abweichend | Steht auf der Seite des Vertrags mit seinen Reitern. Der Zeitpunkt der letzten Antwort ist der echte. |
| Diese Frage gibt es erst im Entwurf | [Dunkel](bilder/entwurf-ohne.webp) · [Vorlage](../../mockups/bilder/entwurf-ohne.webp) | abweichend | Gibt es nur in der alten Entwurfs-Ablage. Darum stehen Entwurfsleiste und Reiter dabei. |
| Noch kein Kalender | [Dunkel](bilder/leer-kalender.webp) · [Vorlage](../../mockups/bilder/leer-kalender.webp) | abweichend | Der Titel bleibt „Kalender“, und „Urlaub, Krank und Abwesend“ bleibt erreichbar. |
| Nichts gefunden | [Dunkel](bilder/leer-suche.webp) · [Vorlage](../../mockups/bilder/leer-suche.webp) | abweichend | Kopf und Suche bleiben stehen, damit du die Suche gleich ändern kannst. |
| Die Uhrzeit fehlt | [Dunkel](bilder/quelle-fehlt.webp) · [Vorlage](../../mockups/bilder/quelle-fehlt.webp) | abweichend | Steht in „Zeiten ändern“. „Noch einmal versuchen“ statt „Beispiel ausprobieren“: Das Ausprobieren gehört zu Teil 2 (#323). |
| Letzten Vertrag entfernen? | [Dunkel](bilder/letzter.webp) · [Vorlage](../../mockups/bilder/letzter.webp) | abweichend | Als Rückfrage mit „Zurück“ und einem roten Knopf. So lässt sich der letzte Vertrag weiter entfernen. |
| Prisma speichert gerade | [Dunkel](bilder/wartend.webp) · [Vorlage](../../mockups/bilder/wartend.webp) | abweichend | Als Fenster über der Seite, mit den Änderungen darüber. „Auftrag ansehen“ erscheint nur, wenn es einen Auftrag gibt. Beim Speichern eines einzelnen Eintrags gibt es keinen. |

## Vorschau

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Änderungen prüfen | [Dunkel](bilder/pruefung.webp) · [Vorlage](../../mockups/bilder/pruefung.webp) | abweichend | Als Fenster über der Seite. Gezeigt werden die echten Unterschiede. |
| Alles bleibt wie bisher | [Dunkel](bilder/unveraendert.webp) · [Vorlage](../../mockups/bilder/unveraendert.webp) | abweichend | Als Fenster über der Versionsliste, mit den Nummern der beiden Stände. |
| Was ändert sich? | [Dunkel](bilder/unterschied.webp) · [Vorlage](../../mockups/bilder/unterschied.webp) | erfüllt | – |
| Der Stand hat sich geändert | [Dunkel](bilder/neuer-stand.webp) · [Vorlage](../../mockups/bilder/neuer-stand.webp) | abweichend | Als Fenster über der Seite, damit deine Eingabe sichtbar bleibt. |
| Fertig | [Dunkel](bilder/ergebnis.webp) · [Vorlage](../../mockups/bilder/ergebnis.webp) | abweichend | Als Karte auf der Seite, auf der du weitermachst. |
| Hat das Speichern geklappt? | [Dunkel](bilder/antwort.webp) · [Vorlage](../../mockups/bilder/antwort.webp) | abweichend | Als Fenster über der Seite, damit deine Eingabe sichtbar bleibt. |

## Übersicht

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Übersicht | [Dunkel](bilder/uebersicht.webp) · [Hell](bilder/uebersicht-hell.webp) · [Vorlage](../../mockups/bilder/uebersicht.webp) | abweichend | „Das betrifft: …“ nennt die Vertragsnamen ohne Artikel, weil Prisma das Geschlecht eigener Namen nicht kennt. Es nennt alle betroffenen Verträge. |
| Warum fehlt der Weckplan? | [Dunkel](bilder/grund.webp) · [Vorlage](../../mockups/bilder/grund.webp) | abweichend | Nennt alle betroffenen Verträge, nicht nur einen. |
| Welche Quelle meinst du? | [Dunkel](bilder/quelle-wahl.webp) · [Vorlage](../../mockups/bilder/quelle-wahl.webp) | erfüllt | – |
| Alle Ereignisse | [Dunkel](bilder/ereignisse.webp) · [Vorlage](../../mockups/bilder/ereignisse.webp) | erfüllt | – |

## Verträge

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Verträge | [Dunkel](bilder/vertraege.webp) · [Hell](bilder/vertraege-hell.webp) · [Vorlage](../../mockups/bilder/vertraege.webp) | abweichend | Zeigt alle Verträge des Beispielhauses. Der Schlafablauf im Hintergrund erscheint erst, wenn du suchst oder nach Vorlage filterst. Am Handy steht die Suche vor „Neuer Vertrag“ (Review). |
| Verträge filtern | [Dunkel](bilder/filter.webp) · [Vorlage](../../mockups/bilder/filter.webp) | abweichend | Zusätzlich Vorlage und Gruppieren, denn beides gibt es heute. Der Knopf nennt die Zahl der Treffer. |
| Neuer Vertrag | [Dunkel](bilder/neu.webp) · [Vorlage](../../mockups/bilder/neu.webp) | abweichend | Zusätzlich „Alles selbst einstellen“, damit der vollständige Weg erhalten bleibt. |
| Ohne Gerät beginnen | [Dunkel](bilder/ohne.webp) · [Vorlage](../../mockups/bilder/ohne.webp) | abweichend | Mit Suchfeld und zwei Gruppen („Fragen“ und „Weitere Vorlagen“), weil es viel mehr Vorlagen gibt als im Bild. |
| Was soll ich prüfen? | [Dunkel](bilder/eingang.webp) · [Vorlage](../../mockups/bilder/eingang.webp) | abweichend | Zusätzlich die Pflicht-Einstellungen der Vorlage und „Mehr einstellen“. Die Frage lautet wie später auf der Vertragsseite. |
| Neuen Vertrag prüfen | [Dunkel](bilder/neu-pruefen.webp) · [Vorlage](../../mockups/bilder/neu-pruefen.webp) | abweichend | Nennt zusätzlich die Einstellungen, die mitgespeichert werden. |

## Zustand und Verlauf

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Vertragsdetail · Zustand | [Dunkel](bilder/vertrag.webp) · [Hell](bilder/vertrag-hell.webp) · [Vorlage](../../mockups/bilder/vertrag.webp) | abweichend | Kein zweites „Warum?“ unter der Begründung (Review). „Wer nutzt das?“ zeigt die Antwort der Nutzer, weil Prisma ihren Zweck nicht kennt. Zusätzlich „Alle Einzelheiten“. |
| Warum ist ein Fenster offen? | [Dunkel](bilder/fenstergrund.webp) · [Vorlage](../../mockups/bilder/fenstergrund.webp) | abweichend | Die Regel steht so da, wie sie wirklich eingestellt ist. |
| Wer nutzt das? | [Dunkel](bilder/nutzer.webp) · [Vorlage](../../mockups/bilder/nutzer.webp) | abweichend | Zeigt die Antwort der Nutzer statt eines Zwecks. Den Zweck kennt Prisma nicht. |
| Ist jemand zu Hause? | [Dunkel](bilder/anwesenheit.webp) · [Vorlage](../../mockups/bilder/anwesenheit.webp) | abweichend | Zusätzlich Reiter, „Heute“, „Wer nutzt das?“, „Mehr“ und „Alle Einzelheiten“ wie bei jedem Vertrag. |
| Ist die Wohnungstür zu? | [Dunkel](bilder/tuer.webp) · [Vorlage](../../mockups/bilder/tuer.webp) | abweichend | Zusätzlich Reiter, „Heute“, „Wer nutzt das?“, „Mehr“ und „Alle Einzelheiten“ wie bei jedem Vertrag. |
| Wie warm ist es im Bad? | [Dunkel](bilder/waerme.webp) · [Vorlage](../../mockups/bilder/waerme.webp) | abweichend | Zusätzlich Reiter, „Heute“, „Wer nutzt das?“, „Mehr“ und „Alle Einzelheiten“ wie bei jedem Vertrag. |
| Fenster · Verlauf | [Dunkel](bilder/verlauf.webp) · [Hell](bilder/verlauf-hell.webp) · [Vorlage](../../mockups/bilder/verlauf.webp) | abweichend | Zeigt alle Wechsel des Zeitraums, im Beispielhaus also mehr als drei. |
| Wechsel als Liste | [Dunkel](bilder/wechsel.webp) · [Vorlage](../../mockups/bilder/wechsel.webp) | abweichend | Der Zeitraum lässt sich auch in der Liste wählen. |
| Schlafablauf · Zustand | [Dunkel](bilder/schlaf.webp) · [Vorlage](../../mockups/bilder/schlaf.webp) | abweichend | Zusätzlich „Heute“, „Wer nutzt das?“, „Mehr“ und „Alle Einzelheiten“ wie bei jedem Vertrag. |
| Schlafablauf · Verlauf | [Dunkel](bilder/schlafverlauf.webp) · [Hell](bilder/schlafverlauf-hell.webp) · [Vorlage](../../mockups/bilder/schlafverlauf.webp) | abweichend | Zeigt alle Wechsel des Zeitraums. Ist kein Grund gespeichert, steht das da. |
| Vor dem Schlafen | [Dunkel](bilder/vorschlaf.webp) · [Vorlage](../../mockups/bilder/vorschlaf.webp) | erfüllt | – |
| Zeit verlängern? | [Dunkel](bilder/frist.webp) · [Vorlage](../../mockups/bilder/frist.webp) | erfüllt | – |

## Vertrag ändern

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Vertrag · Einstellungen | [Dunkel](bilder/vertrag-anpassen.webp) · [Hell](bilder/vertrag-anpassen-hell.webp) · [Vorlage](../../mockups/bilder/vertrag-anpassen.webp) | abweichend | „Fassung 1“ statt eines Datums, denn ein Datum ist nicht gespeichert. Die Einheit ist wählbar. Zusätzlich „Genauer einstellen“. |
| Wo bist du zu Hause? | [Dunkel](bilder/grenzen.webp) · [Vorlage](../../mockups/bilder/grenzen.webp) | abweichend | Zusätzlich ein Satz zur Bedeutung der Grenzen und „Weitere Bereiche“. Der Knopf heißt „Prüfen“, weil vor dem Speichern die Vorschau kommt. |
| Mehr für „Fenster“ | [Dunkel](bilder/mehr-vertrag.webp) · [Vorlage](../../mockups/bilder/mehr-vertrag.webp) | erfüllt | – |
| Kennung ändern | [Dunkel](bilder/kennung.webp) · [Vorlage](../../mockups/bilder/kennung.webp) | abweichend | Das Feld ist leer und nennt die erlaubten Zeichen. Bei alten Namen steht kein Datum, denn es ist nicht gespeichert. |
| Rufnamen prüfen | [Dunkel](bilder/rufname.webp) · [Vorlage](../../mockups/bilder/rufname.webp) | erfüllt | – |
| Fenster ausschalten | [Dunkel](bilder/aus.webp) · [Vorlage](../../mockups/bilder/aus.webp) | abweichend | Namen in Anführungszeichen statt mit Artikel. „Zurück“ statt „Abbrechen“ wie in jeder Rückfrage. |
| Fenster entfernen | [Dunkel](bilder/entfernen.webp) · [Vorlage](../../mockups/bilder/entfernen.webp) | abweichend | Namen in Anführungszeichen statt mit Artikel. Das Entfernen ist rot. |

## Weckplanung

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Weckplanung | [Dunkel](bilder/weckplan.webp) · [Hell](bilder/weckplan-hell.webp) · [Vorlage](../../mockups/bilder/weckplan.webp) | abweichend | Zusätzlich „Name, Bereich und Gruppe“ und „Mehr“. |
| Weckplanung bearbeiten | [Dunkel](bilder/regeln.webp) · [Vorlage](../../mockups/bilder/regeln.webp) | abweichend | „Vor dem Schlafen · Minuten“ ist keine Einstellung: Prisma rechnet fest mit 45 Minuten. Dafür stehen die Felder da, die es gibt. Der Mindestschlaf gilt nur an freien Tagen. |
| Welche Regel gilt zuerst? | [Dunkel](bilder/regelwechsel.webp) · [Vorlage](../../mockups/bilder/regelwechsel.webp) | abweichend | Zeigt deine eigenen Regeln. Bei mehr als zwei Regeln verschieben Pfeile die Reihenfolge. |
| Welche Regel zählt jetzt? | [Dunkel](bilder/reihenfolge.webp) · [Vorlage](../../mockups/bilder/reihenfolge.webp) | abweichend | Nennt deine eigenen Regeln beim Namen. |
| Nur für einen Tag | [Dunkel](bilder/ausnahme.webp) · [Vorlage](../../mockups/bilder/ausnahme.webp) | erfüllt | – |
| Zeit für morgen prüfen | [Dunkel](bilder/handzeit.webp) · [Vorlage](../../mockups/bilder/handzeit.webp) | abweichend | Prisma merkt sich nur eine Ausnahme. Gibt es schon eine, nennt die Vorschau, dass sie ersetzt wird. |
| Wecksignale importieren | [Dunkel](bilder/signale.webp) · [Vorlage](../../mockups/bilder/signale.webp) | abweichend | Ohne Link zu einer Beispieldatei. Sie gehört nur zum Klickmodell. |
| Diese Datei passt nicht | [Dunkel](bilder/falsch.webp) · [Vorlage](../../mockups/bilder/falsch.webp) | abweichend | Zusätzlich „Abbrechen“. |
| Wecksignale verbinden | [Dunkel](bilder/zuordnen.webp) · [Vorlage](../../mockups/bilder/zuordnen.webp) | erfüllt | – |

## Tagesphase

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Tagesphase · Heute | [Dunkel](bilder/tagesphase.webp) · [Hell](bilder/tagesphase-hell.webp) · [Vorlage](../../mockups/bilder/tagesphase.webp) | abweichend | Die Figur verdeckt nie die Sonne (Review). Beim Satz zum Sonnenaufgang steht der Phasenname ohne Artikel. |
| Alle 12 Phasen | [Dunkel](bilder/phasen.webp) · [Vorlage](../../mockups/bilder/phasen.webp) | erfüllt | – |
| Warum diese Zeiten? | [Dunkel](bilder/sonne.webp) · [Vorlage](../../mockups/bilder/sonne.webp) | erfüllt | – |
| Welche Tageszeit ist gerade? | [Dunkel](bilder/unbekannt.webp) · [Vorlage](../../mockups/bilder/unbekannt.webp) | abweichend | Sonnenzeiten und Wege bleiben erreichbar, wenn sie bekannt sind. |
| Wer ist gerade da? | [Dunkel](bilder/viele.webp) · [Vorlage](../../mockups/bilder/viele.webp) | abweichend | Die Figuren verdecken nie die Sonne (Review). |
| Heute in Somnus | [Vorlage](../../mockups/bilder/somnus.webp) | abweichend | Gehört nur zum Klickmodell. In Prisma endet der gemeinsame Baustein bei „Warum?“, so steht es auch in der Vorlage. |
| Zeiten ändern | [Dunkel](bilder/zeiten.webp) · [Hell](bilder/zeiten-hell.webp) · [Vorlage](../../mockups/bilder/zeiten.webp) | abweichend | Zusätzlich die Leiste, die deine Eingabe sofort zeigt (Review). |
| Alle Zeiten zurücksetzen? | [Dunkel](bilder/standard.webp) · [Vorlage](../../mockups/bilder/standard.webp) | erfüllt | – |

## Jahresvorschau

| Vorlage | Bild | Ergebnis | Abweichung und Grund |
| --- | --- | --- | --- |
| Jahresvorschau | [Dunkel](bilder/jahr.webp) · [Hell](bilder/jahr-hell.webp) · [Vorlage](../../mockups/bilder/jahr.webp) | abweichend | „Beispieländerung prüfen“ gehört zum Klickmodell. „Änderung ansehen“ erscheint, sobald du etwas geändert hast. Zusätzlich „Anderes Jahr“. Die Phase von jetzt ist in den Monatszeilen nicht hervorgehoben. |
| Anderen Tag ansehen | [Dunkel](bilder/datum.webp) · [Vorlage](../../mockups/bilder/datum.webp) | erfüllt | – |
| Eine Phase ist zu kurz | [Dunkel](bilder/kurz.webp) · [Vorlage](../../mockups/bilder/kurz.webp) | erfüllt | – |
| Was ändert sich im Jahr? | [Dunkel](bilder/jahrdiff.webp) · [Vorlage](../../mockups/bilder/jahrdiff.webp) | abweichend | Zeigt alle geänderten Phasen an den vier Stichtagen. „Prüfen“ kommt vor „Jetzt speichern“, weil der Server die Änderung zuerst prüft. |

## So wurde geprüft

- Firefox, jede Ansicht bei 360 × 780, 768 × 1024 und 1280 × 800 px, dunkel. Zehn Hauptseiten zusätzlich hell.
- Jede Ansicht zusätzlich bei 560 × 720 px (schmaler Rahmen in Home Assistant) und 1280 × 720 px. Nirgends lässt sich die Seite oder ein Fenster seitlich schieben.
- Die Hauptseiten sind nur mit der Tab-Taste bedient: Jeder Knopf, jeder Link und jedes Feld ist erreichbar, sichtbar und deutlich umrandet.
- Die Bilder sind einzeln neben die Vorlage gelegt und angesehen worden.

Die Prüfung steht in `frontend/browser/ux-teil-1.spec.ts` und läuft in der CI. Mit `UX_SHOTS=<Ordner>` schreibt sie die Bilder neu.
