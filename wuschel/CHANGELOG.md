# Changelog

## 2.0.0

Stoppe Prisma vor dem Update. Sichere die Datenbank getrennt von der App. Für den Rückweg brauchst du die alte App und die passende Datenbanksicherung.

- Von 1.3.0 aus bekommst du eine neue Übersicht, Werkzeuge mit Vorschau und eine Mediathek, in der du Titel bearbeiten und zurückholen kannst.
- Von 2.0.0b4 aus bleiben deine Daten und Einstellungen erhalten.

- Prisma erkennt die HA-Anbindung automatisch. Bei mehreren Treffern trägst du die gewünschte Kennung unter „Verbindung zu Home Assistant“ ein. Bestehende Traber-Verbindungen funktionieren ohne Eintrag weiter.
- Wenn die Anbindung Funktionsknöpfe unterstützt, stehen je Tasterquelle „Licht an“, „Licht aus“ und „Arbeitslicht“ bereit. Die Taste dafür wählst du im Switch Manager.

- Poppy One hat wieder gelbe Knöpfe. Unter „Aussehen“ kannst du vier Farben für Knöpfe, Hinweise, Erfolge und Fehler getrennt wählen.
- Bei einer ausgeschalteten Lampe steht jetzt „Lampe ist aus“. Fehlt nur ein Wert, bleibt das Gerät erreichbar.
- Kaleido kann die Namen der Lichtgruppen aus Prisma anzeigen.

## 2.0.0b4

Sichere vor dem Update die Datenbank. 2.0.0b3 kennt neu vergebene Medienarten und gelöschte Titel nicht.

**Speicher**

- Der Arbeitsprozess gibt den Speicher nach jedem Auftrag wieder frei. Vorher wuchs er mit jedem Auftrag, bis dem Home-Assistant-Rechner der Arbeitsspeicher ausgehen konnte.
- Zur Sicherheit startet Prisma einen Verarbeiter neu, der viel mehr Speicher belegt als beim Start. Das passiert nur, wenn er nichts zu tun hat. Die Grenze stellst du unter „Speicher je Verarbeiter“ ein.

**Mediathek**

- Nach dem Speichern bleibst du auf deiner Seite, auch beim gemeinsamen Ändern.
- Du blätterst jetzt auch zurück, siehst „Seite 3 von 6“ und wählst 25, 50, 100 oder 250 Titel pro Seite. Prisma merkt sich deine Wahl.
- „Alle markieren“ bleibt sichtbar. Neu ist „Alle Treffer markieren“ über alle Seiten.
- Mehr als 500 Titel speicherst du in Teilen, jeden mit eigener Vorschau.
- Statt interner Fehlercodes siehst du deutsche Meldungen.

**Medienarten und Zuordnung**

- Neu sind die Medienarten „Porno“, „YouTube-Video“, „Live-TV“, „Trailer“ und „Bonusmaterial“, einzeln und gemeinsam wählbar.
- Live-TV, YouTube auf Fernseher und Handy sowie Serienfolgen erkennt Prisma selbst, wenn bisher nichts bekannt war. Von dir gesetzte Medienarten bleiben.
- Ein Musikvideo lässt sich dem Lied zuordnen, Trailer und Bonusmaterial dem Film oder der Serie, auch aus einer anderen App.
- Trailer und Bonusmaterial zählen nicht als Sichtung des Films.
- Beim Musikvideo übernimmst du den Künstler vom Haupttitel oder wählst einen bekannten.
- Im Browser auf dem PC nennt die Quelle die Seite nicht; dort setzt du „YouTube-Video“ von Hand.

**Alles änderbar**

- Die App eines Titels änderst du jetzt, einzeln und gemeinsam. Vorgaben für Lautstärke und Licht richten sich weiter nach der gemeldeten App.
- Musik zeigt „Music Assistant“ statt „Unbekannte App“, über den AirPlay-Empfänger von Music Assistant „AirPlay“.
- Staffel und Folge setzt du von Hand, am Titel und gemeinsam. Neue Meldungen überschreiben deine Werte nicht.
- Serien sehen ruhiger aus: alle Titel stehen bündig, eingerückt ist nur, was unter einem Titel liegt. „Ohne Staffel“ entfällt.
- Bei Lautstärke und Inhalt steht jetzt in Worten, was sie bewirken.

**Sichtungen**

- Titel mit „zuletzt genutzt“, aber 0 Sichtungen, stehen nach dem Update einmal auf 1. Die Zahl der geänderten Titel steht im Protokoll.
- Haupttitel zeigen auch auf ihrer Seite die Summe mit allem darunter.
- Das Zurücksetzen der Zähler im Aufräumen lässt Titel mit Datum auf 1.
- Netflix-Titel stehen ab der ersten Meldung auf 1. Prisma kann eine Wiedergabe dort nicht sicher von einer Meldung unterscheiden und zählt deshalb nicht weiter.

**Aufzeichnen und Löschen**

- Platzhalter wie „Kein Stream aktiv“ und Texte mit *** werden nicht mehr aufgezeichnet. Musik und Radio nur noch mit Titel und Künstler. Das gilt für neue Meldungen.
- Titel kannst du löschen, einzeln und gemeinsam, mit Vorschau. Gelöschte Titel kommen nicht wieder.
- „Gelöscht und Vorschläge“ holt Titel zurück und schlägt Einträge ohne Künstler zum Löschen vor. Prisma löscht nie von selbst.
- Im Aufräumen ist „Zähler zurücksetzen“ jetzt ausgeschaltet.
- Neue Vorlage „HomePod direkt: Musik vom iPhone“: zeichnet Titel auf, die ohne Music Assistant laufen, ohne sie beim Wechsel doppelt zu zählen.

**Übersicht und Meldungen**

- Fenster: „Ist ein Fenster offen?“ und „Ist ein Fenster gekippt?“ haben jetzt jeweils eine eigene Antwort.
- An jedem Vertrag kannst du „An die Übersicht anheften“. Was unter „Gerade bei dir“ steht und in welcher Reihenfolge, bestimmst du, auf allen Geräten gleich. Ohne eigene Auswahl wählt Prisma wie bisher.
- Eine farbig leuchtende Lampe ruht. Die fehlende Farbtemperatur ist keine Störung mehr.

**Datei einlesen**

- Ersetzt eine Datei deinen Bestand, steht oben groß, wie viele Einträge verschwinden. Entfernt wird erst, wenn du das eigens bestätigst.
- Neu ist „Nur hinzufügen“: Was es schon gibt, bleibt unverändert.

## 2.0.0b3

**Mediathek**

- Die Mediathek hat einen eigenen Reiter. Du kannst nach Titel, Künstler und Serie suchen und nach App, Gerät und Medienart filtern.
- Serien zeigen Staffeln und Folgen. Du kannst Fassungen unter einem Haupttitel sammeln oder wieder lösen. Ihre Sichtungen bleiben erhalten.
- Du siehst pro Angabe, woher sie kommt. Gerät, App und Haupttitel können Werte vorgeben. Eigene Angaben am Titel gehen vor.
- Prüfe und speichere Lichtwahl, Lautstärke und Medienart gemeinsam. Eine entfallene Lichtwahl bleibt sichtbar. Bis zur Korrektur gilt der geerbte Wert.

**Werkzeuge**

- Mitgelieferte Werkzeuge und Baupläne stehen in Themenordnern. Du kannst eigene Ordner anlegen und auch in Beschreibungen suchen.
- Auf der Karte siehst du Ein- und Ausgänge und kannst das Werkzeug direkt ausprobieren.

[Auftrag und Abnahme](https://github.com/Levtos/prisma/issues/340)

**Kennung für Plugins**

- Am Vertrag kannst du die Kennung für Plugins kopieren. An der Quelle siehst du sie für jeden direkt verbundenen Vertrag. Auch die Vertragssuche findet und zeigt die Kennung.
- Die Kennung für Plugins bleibt gleich, wenn du das Gerät tauschst oder den Rufnamen des Vertrags änderst.
- Bei der Zielabfrage für Lampen und Rollos erhalten Anbindungen auch den Vertragsnamen. [#360](https://github.com/Levtos/prisma/issues/360)

**Eine Oberfläche mit Kaleido**

- Prisma hat keine linke Leiste und am Handy keinen Menüknopf mehr. Die Leiste gehört allein zu Kaleido. „Erscheinungsbild“ findest du unter Einstellungen. [#357](https://github.com/Levtos/prisma/issues/357)
- Kaleido kann die echte Prisma-Oberfläche anzeigen. Dafür nennt Prisma ihm ihre Adresse in Home Assistant. [#357](https://github.com/Levtos/prisma/issues/357)
- Änderst du hell, dunkel oder die Farben in einem anderen Fenster, gilt das sofort auch hier. [#357](https://github.com/Levtos/prisma/issues/357)

**Neues Logo**

- Prisma hat ein neues Logo: ein offenes Buch, in dem steht, was stimmt. Die acht bunten Zeilen sind Morsezeichen, ein Buchstabe je Zeile, und ergeben „WAHRHEIT“. Du siehst es bei der App in Home Assistant und im Browser-Tab.

## 2.0.0b2

- **Vor dem Update:** Stoppe Prisma und sichere die Datenbank. Nur mit dieser Sicherung kommst du auf 2.0.0b1 zurück. Lege auch in Home Assistant eine Sicherung der App an.
- Deine Einstellungen und Verträge bleiben, wie sie sind. Prisma löscht beim Update nichts.

**Verlauf, Speichern und Verbindung**

- Sieben Tage Verlauf öffnen auch bei vielen Meldungen schnell. Prisma überträgt nur noch die Wechsel. [#343](https://github.com/Levtos/prisma/issues/343)
- „Hier fehlen Meldungen“ steht nur noch da, wo wirklich etwas fehlt. Läuft nichts, steht es auch so da. Zu jedem Wechsel liest du den Grund. [#344](https://github.com/Levtos/prisma/issues/344)
- „Heute passiert“ und „Alle Ereignisse“ zeigen den ganzen Tag, auch bei sehr vielen Meldungen. [#345](https://github.com/Levtos/prisma/issues/345)
- Verlässt du eine Seite, während sie noch lädt, schlägt die nächste Abfrage nicht mehr fehl. [#346](https://github.com/Levtos/prisma/issues/346)
- „Seit“ übersteht einen Neustart. Eine Antwort, die davor und danach gleich ist, behält ihren Beginn. [#346](https://github.com/Levtos/prisma/issues/346)
- Beim Start meldet Prisma nicht mehr kurz einen Ausfall der Datenbank. [#338](https://github.com/Levtos/prisma/issues/338)
- Mehrere Quellen lassen sich immer gemeinsam speichern. Klappt etwas nicht, nennt Prisma die Quelle. [#341](https://github.com/Levtos/prisma/issues/341)
- Hat deine Datenbank mehrere Adressen und lehnt eine ab, nimmt Prisma die nächste. [#342](https://github.com/Levtos/prisma/issues/342)
- Du legst fest, wie lange einzelne Messungen, Versionen und Aufträge bleiben. Ohne deine Wahl bleibt alles wie bisher. [#346](https://github.com/Levtos/prisma/issues/346)
- Home Assistant warnt nicht mehr vor einer alten Einstellung, die es in 2.0 nicht mehr gibt. [#346](https://github.com/Levtos/prisma/issues/346)

**Klare Aussagen**

- Eine Ursache steht nur noch einmal in der Liste, und alle Seiten nennen dieselben Dinge mit denselben Worten. [#345](https://github.com/Levtos/prisma/issues/345)
- Ein ausgeschaltetes Gerät ist kein Fehler mehr. Technische Wörter und Schlüssel sind aus den Seiten verschwunden. [#345](https://github.com/Levtos/prisma/issues/345)
- Ein gekipptes Fenster heißt „gekippt“ und nicht mehr „zu“. [#345](https://github.com/Levtos/prisma/issues/345)
- Deine Filter in der Vertragsliste kannst du unter eigenem Namen speichern. [#346](https://github.com/Levtos/prisma/issues/346)
- Neu ist die Haltezeit am Vertrag: Ein „Ja“ gilt sofort, ein „Nein“ erst nach deiner Wartezeit. Prisma schlägt 2 Stunden für die Kaffeemaschine und 3 Minuten für die Dusche vor. Ohne deine Wahl bleibt alles wie bisher. [#345](https://github.com/Levtos/prisma/issues/345)

**Selbst einstellen**

- Jede Quelle bekommt einen Raum oder Bereich, den du änderst, auch für mehrere auf einmal. [#346](https://github.com/Levtos/prisma/issues/346)
- Alle Grenzen und Zeiten eines Vertrags sind änderbar, mit Vorschau und den Verträgen, die davon abhängen. [#346](https://github.com/Levtos/prisma/issues/346)
- Quellen springen beim Scrollen nicht mehr. [#346](https://github.com/Levtos/prisma/issues/346)
- Eigene Farbwelten: anlegen, kopieren und ändern, je für hell und dunkel. [#346](https://github.com/Levtos/prisma/issues/346)
- Personen zeigen ein Bild oder den Anfangsbuchstaben. Du wählst den Ausschnitt, Prisma verkleinert das Bild und entfernt den Aufnahmeort. [#346](https://github.com/Levtos/prisma/issues/346)

**Die Spielwiese**

- „Werkzeuge“ ist ein eigener Hauptreiter. Dort legst du Regeln und Werkzeuge neu an oder kopierst und änderst vorhandene. [#346](https://github.com/Levtos/prisma/issues/346)
- Eine Regel erreicht alles, was Prisma kennt: Quellen und Antworten, Kalender, Sonne, Personen, Kataloge, Taster, Lampen und Gruppen. Ein zweiter Druck auf denselben Taster zählt als eigenes Ereignis. [#346](https://github.com/Levtos/prisma/issues/346)
- Aus Werkzeugen baust du neue Werkzeuge, bis zu acht Stufen tief. Eine Vorschau zeigt alle Verträge und Werkzeuge, die davon abhängen. [#346](https://github.com/Levtos/prisma/issues/346)
- Du probierst mit echten Werten von jetzt oder von den letzten sieben Tagen. Erst „Aktivieren“ ändert etwas, und unter „Deine Wechsel“ nimmst du es zurück. [#346](https://github.com/Levtos/prisma/issues/346)
- Rechnet ein Werkzeug noch, gilt die letzte Antwort höchstens 30 Sekunden weiter, statt kurz „unbekannt“ zu werden. Ein Werkzeug merkt sich kleine Angaben auch über einen Neustart. [#346](https://github.com/Levtos/prisma/issues/346)
- Tagesphase mit zwölf Phasen, Kalendertag und „Raum dunkel“ liegen als Bauplan bei. Deine bisherigen Verträge bleiben aktiv, bis du umstellst. [#346](https://github.com/Levtos/prisma/issues/346)
- Die Seite Tagesphase zeigt immer die Zeiten des Vertrags, der gerade gilt, auch bei einem selbst gebauten. [#345](https://github.com/Levtos/prisma/issues/345)
- „Was ein Update braucht“ sagt ehrlich, wofür weiterhin eine neue Version nötig ist. [#346](https://github.com/Levtos/prisma/issues/346)

## 2.0.0b1

- **Vor dem Update:** Stoppe Prisma und sichere die Datenbank. Nur mit dieser Sicherung kommst du auf 1.3.0 zurück. Lege auch in Home Assistant eine Sicherung der App an.
- Prisma sieht neu aus. Jede Seite stellt eine einfache Frage und zeigt zuerst die Antwort.
- Das gilt für Übersicht, Verträge und Tagesphase, für Quellen, Mailbox, Änderungen und Einstellungen und für den Expertenbereich.
- Jede mitgelieferte Vorlage hat eine Frage und Antworten in Alltagssprache. Auch Meldungen nennen sie so.
- Die Startseite öffnet ohne Wartepause, auch nach mehrmaligem Neuladen und auf mehreren Geräten. Muss Prisma doch warten, sagt es dir, wie lange.
- Die Suche verliert beim schnellen Tippen keine Buchstaben mehr.
- Ein offener Entwurf zeigt Rückgängig, Wiederholen und Schließen direkt an.
- Deine Vertragsliste und „Meine Quellen“ stehen nach Räumen geordnet. Oben findest du „Du und dein Tag“.
- Personen gelten für den ganzen Haushalt: Name, Figur, Farbe und Bild sehen auf jedem Gerät gleich aus.
- „Andere Art verwenden“, „Ablauf neu starten“, „Bereinigen“ und „Bereich leeren“ führen dich Schritt für Schritt.
- Unter „Wartet auf dich“ entscheidest du, was die KI vorbereitet hat. „KI-Aktivierungen“ zeigt, was sie geändert hat, und nimmt es zurück.
- Unter Werkzeuge liest du Baupläne ein, probierst sie aus und siehst die Folgen, bevor sich etwas ändert.
- Unter Zugänge legst du fest, was Kommandozeile und KI dürfen. Mit der Notbremse sperrst du sie sofort.
- Manche Geräte vermuten ihren Zustand nur, zum Beispiel ein Fernseher. Bei der Quelle erlaubst du jetzt, dass die Vermutung zählt. Ohne deine Erlaubnis bleibt alles wie bisher. [#326](https://github.com/Levtos/prisma/issues/326)
- Während Prisma den Feiertagskalender neu abfragt, gilt die letzte Prüfung weiter, bis sie abläuft. Weckplan, Arbeitstag und Vor-Schlaf werden nicht mehr kurz „unbekannt“. Fällt die Weckzeit genau darauf, weckt Prisma trotzdem. [#327](https://github.com/Levtos/prisma/issues/327)
- Taupunkt, absolute Feuchte, gefühlte Temperatur, Strahlung am Fenster und Homeoffice gibt es jetzt auch als Baupläne. Sie antworten genau wie die festen Vorlagen. Deine Verträge bleiben, wie sie sind. [#316](https://github.com/Levtos/prisma/issues/316)
- Du kannst auf deinem System prüfen, ob diese Baupläne auch bei deinen gespeicherten Fällen gleich antworten. Die Prüfung liest nur und zeigt nur Zahlen. [#316](https://github.com/Levtos/prisma/issues/316)
- „Alle Einzelheiten“ lässt sich auf dem Handy nicht mehr seitlich verschieben. Erklärungen öffnen sich immer innerhalb des Fensters. [#316](https://github.com/Levtos/prisma/issues/316)
- Unter Zugänge gibt es den Schlüssel „Geräte-Auskunft“. Er darf nur fragen, welches Gerät zu einer Lampe oder einem Rollo gehört, und sonst nichts. [#330](https://github.com/Levtos/prisma/issues/330)
- Wenn du einen einzelnen Eintrag änderst, bleiben die anderen Lampen schaltbar. Bisher lehnte Prisma die Abfrage für sie danach dauerhaft ab. [#330](https://github.com/Levtos/prisma/issues/330)
- Zum Einmessen der Lampen nennt „Raum dunkel“ in Version 2 auch die Messwerte, bevor das Lampenlicht abgezogen wird. Füge dafür die neue Version unter Vorlagen hinzu. Deine bisherigen Verträge bleiben, wie sie sind. [#330](https://github.com/Levtos/prisma/issues/330)
- Reißt die Verbindung zur Datenbank beim Annehmen einer Meldung ab, geht die Meldung nicht mehr verloren. Prisma merkt den Ausfall sofort und holt sie nach. [#312](https://github.com/Levtos/prisma/issues/312)
- Prisma beendet sich auch dann ordentlich, wenn die Datenbank gerade nicht erreichbar ist. [#312](https://github.com/Levtos/prisma/issues/312)
- Die Liste unter Werkzeuge bleibt auch mit sehr vielen Fassungen schnell. [#312](https://github.com/Levtos/prisma/issues/312)
- Die Anleitung erklärt, wie du von 2.0 auf 1.3.0 zurückkommst. Dafür brauchst du die Sicherung von vor dem Wechsel. [#312](https://github.com/Levtos/prisma/issues/312)
- Für den Langzeittest gibt es Tagesberichte. Sie enthalten nur Zahlen, keine Namen oder Werte. [#312](https://github.com/Levtos/prisma/issues/312)
- Der Verlauf öffnet auch mit Millionen Einträgen sofort. Nach dem Update ordnet Prisma die alten Einträge im Hintergrund, du kannst es dabei normal benutzen. [#318](https://github.com/Levtos/prisma/issues/318)
- Bestätigt eine Meldung nur den alten Wert, braucht sie weniger als die Hälfte des Platzes. Im Verlauf siehst du weiter jede Einzelheit. [#318](https://github.com/Levtos/prisma/issues/318)
- Unter Fehlersuche siehst du, wie viel Platz die Datenbank braucht. Dort löschst du alte Sicherungskopien und doppelte Zeilen im Verlauf. Prisma zeigt dir vorher, was es bringt, und beginnt nie von selbst. [#318](https://github.com/Levtos/prisma/issues/318)
- Du kannst den Verlauf nach 365 Tagen kürzen lassen. Dann bleiben für immer der Durchschnitt, der kleinste und der größte Wert je Tag und jeder Wechsel. Von selbst passiert das nicht. [#318](https://github.com/Levtos/prisma/issues/318)
- Hast du die Datenbank über den Assistenten eingerichtet, erkennt Prisma sie nach dem Update sicher wieder. [#318](https://github.com/Levtos/prisma/issues/318)
- Änderst du ein Werkzeug, rechnet Prisma nur die betroffenen Verträge neu. Das geht auch mit vielen Verträgen schnell. [#333](https://github.com/Levtos/prisma/issues/333)
- Ändert sich ein Vertrag, überträgt Prisma an die Oberfläche nur noch diesen. Bisher kamen jedes Mal alle Verträge mit. [#318](https://github.com/Levtos/prisma/issues/318)
- Langes „An“ schaltet das Arbeitslicht jetzt an jedem Raumtaster ein, nicht nur am Taster mit der Kennung `room`. Das ist anders als in 1.3.0. Der lange Druck, der dich weckt, zählt weiter nicht. [#334](https://github.com/Levtos/prisma/issues/334)
- Das Arbeitslicht kann enden, sobald alle die Wohnung verlassen haben. Füge dafür Version 2 unter Vorlagen hinzu und verknüpfe die Meldung aus dem Flur. [#334](https://github.com/Levtos/prisma/issues/334)
- Ein Bauplan kann jetzt einen Rechentakt haben. Er bremst Messwerte, die alle paar Sekunden kommen. Zähler und Ereignisse zählen weiter jeden Wert. [#332](https://github.com/Levtos/prisma/issues/332)
- Prisma braucht weniger Platz: Das Programm belegt rund 880 statt 1280 MB, der Download rund 330 statt 420 MB. Alle Bibliotheken für Werkzeuge bleiben. [#318](https://github.com/Levtos/prisma/issues/318)
- Prisma startet schneller. Auch Werkzeuge mit Python rechnen beim ersten Mal früher los. [#318](https://github.com/Levtos/prisma/issues/318)
- Die Liste unter Werkzeuge ist nach einem Neustart schneller da. [#318](https://github.com/Levtos/prisma/issues/318)
- Übernimmst du einen großen Katalog, stockt Prisma dabei nicht mehr spürbar. [#258](https://github.com/Levtos/prisma/issues/258)
- Frühere Fassungen deiner Quellen und Definitionen findet Prisma sofort. Legst du eine gelöschte Quelle unter derselben Kennung neu an, muss ihr Typ passen. [#318](https://github.com/Levtos/prisma/issues/318)
- Der Schalter „Datenbankstand für b37 wiederherstellen“ entfällt. Zurück geht es über die Sicherung von vor dem Wechsel. [#318](https://github.com/Levtos/prisma/issues/318)

## 1.3.0

- Unter Vorlagen kannst du die neuen Verträge hinzufügen. Deine bisherigen Zuordnungen bleiben erhalten.
- Die neue Tagesphase folgt der Sonne. Du kannst die Zeit auf zwölf Phasen verteilen.
- Der Kalender unterscheidet sechs Tagesarten. Abwesend sperrt automatisches Wecken und automatischen Vor-Schlaf. Deine Handzeit bleibt erhalten.
- Die neue Weckplanung nutzt den Beginn des Frühmorgens. Fehlen Sonnenzeiten, erkennst du vorläufige Grenzen.
- Du kannst Lampen gruppieren und die Helligkeit je Raum prüfen. Prisma meldet Flurbewegungen, das Verlassen der Wohnung, Homeoffice und Arbeitslicht.
- Du siehst, welches Gerät die Wiedergabe führt und ob es pausiert. Die PC-Diagnose zeigt, welcher Eingang entschieden hat.

## 1.2.0

- Du kannst die Startzeiten für den Vor-Schlaf einstellen. Eine von Hand gesetzte Weckzeit gilt auch früh am Morgen.
- Unter Mailbox › Kalender siehst du deine Kalender. Dort legst du fest, welche ganztägigen Termine als freie Tage zählen.
- Langes Drücken auf An weckt dich zuerst. Du kannst weitere Wecksignale einschalten.
- Prisma meldet einzelne Tastergesten in ihrer Reihenfolge. Alte Gesten werden nach einem Neustart nicht wiederholt.

## 1.1.0

- Prisma prüft beim Anwenden, ob die bestätigten Folgen einer Vorlage noch stimmen. Bei Änderungen musst du die neue Vorschau bestätigen.
- Du kannst Netflix-Titel über den Title Resolver im Apple-TV-Katalog pflegen. Prisma zählt dafür keine Wiedergaben.
- Über einen optionalen, standardmäßig ausgeschalteten MCP-Zugang kannst du im Heimnetz Zustände und Verlauf lesen.

## 1.0.0

- Prisma legt die HA-Schnittstelle v1 fest.
- Die Apple-TV-Titelklasse behandelt fehlende App- und Titelkorrekturen korrekt.
- „Quelle prüfen“ führt zu den betroffenen Quellen. Beim Anlegen und Deaktivieren von Verträgen zeigt Prisma die nötigen Verknüpfungen.

## 1.0.0rc2

- Große Änderungen lassen sich bei laufender Auswertung speichern. Nach einem Verbindungsabbruch zeigt Prisma das gespeicherte Ergebnis wieder an.

## 1.0.0rc1

- Die App heißt jetzt Prisma. Einstellungen, Ingress und Datenbankverbindung bleiben erhalten.
- Nach dem Update von App und Traber heißen bestehende Traber-Entitäten mit dem bisherigen Produktpräfix `prisma_*`. Passe betroffene Dashboards und Automationen an.

## 1.0.0b40 - Prüfen und speichern

- Klassen-Umzug, Dateiimport, Übernahme in eine Vorlage und Titelübernahme speichern den geprüften Stand. Hat sich das Ziel inzwischen geändert, kannst du erneut prüfen.
- Bestehende Kennungen bleiben fest. Beim Prüfen siehst du die geänderten Felder vor den Auswirkungen.
- Ein Klick auf einen Katalogtitel öffnet die Bearbeitung. Den Wiedergabezähler kannst du dort ablesen. [#208](https://github.com/Levtos/prisma/issues/208)

## 1.0.0b39 - Stand und Bedienung

- Nach dem Speichern zeigt Wuschel den aktuellen Konfigurationsstand. Die Bereichs-Reparatur nennt bei einem veralteten Stand die Abweichung. [#208](https://github.com/Levtos/prisma/issues/208)

- Meine Verträge passen ins schmale Home-Assistant-Seitenpanel. Die Liste zeigt Wert, Zustand, Bereich, Quellenanzahl und den Grund eines Suchtreffers. Quellen und Verknüpfungen führen gezielt zu ihren Einstellungen.
- Klassen-Umzug, Titelabgleich und Katalogpflege zeigen Änderungen vor dem Speichern. Aufräumen und Bereichs-Reparatur zeigen Auswahl, Auswirkungen und den nächsten Schritt nach einem Konflikt.

- Läuft die Home-Assistant-Sitzung im Hintergrund ab, prüft Wuschel beim Zurückkehren die Verbindung und lädt die Ansichten neu. Gesendete Änderungen werden dabei nicht erneut ausgeführt.

## 1.0.0b38 - Objektweises Speichern

- Die Oberfläche nutzt `react-router` 7.18.7. Das behebt zwei Sicherheitshinweise (GHSA-2rq8-3rm6-2w8f, GHSA-qhgm-jj2j-75wj). [#236](https://github.com/Levtos/prisma/issues/236)
- Die Migrationsprüfung vergleicht über 27 Prüfpunkte Wahrheiten, Nebenwirkungen und die Home-Assistant-Projektion nach dem Neustart.
- Import- und Aktivierungsvorschauen bleiben gültig, wenn sich zwischenzeitlich nur der Laufzeitkontext ändert.
- Bei der Umstellung sichert Wuschel den bisherigen Datenbankstand automatisch. Du kannst ihn über die App-Option „Datenbankstand für b37 wiederherstellen“ zurückholen.
- Der Titelabgleich zeigt, wie lange er läuft. Beim Schließen oder Seitenwechsel arbeitet er weiter.
- In der Auftragsübersicht siehst du, wie lange wartende und laufende Aufträge schon offen sind.
- Beim Export setzt Wuschel die aktive Konfiguration und die Kataloginhalte aus den gespeicherten Zeilen zusammen.
- Beim Aufräumen bleibt eine neuere Wiedergabe erhalten. Änderungen an anderen Einträgen oder Verträgen lassen die Vorschau gültig.
- Beim ersten Start von b38 übernimmt Wuschel die aktive Konfiguration und die Katalogeinträge in einzelne Zeilen. Offene Altentwürfe bleiben im Archiv erhalten. Bei einer Neuinstallation speichert Wuschel die erste Konfiguration nach der Vorschau direkt. [#208](https://github.com/Levtos/prisma/issues/208)
- Die Register-API liefert je Abfrage lokal eine SQL-Seite mit Suche, Filtern, Sortierung und Trefferzahl. Der Latenztest prüft das 50-ms-Budget.
- Beim Bearbeiten eines Vertrags, einer Quelle, einer Verknüpfung oder einer Abhängigkeit lädt Wuschel das Objekt mit seiner Zeilenversion und prüft diese Version bei der Vorschau.
- Beim Neustart lädt Wuschel Register und Kataloge mit gebündelten Datenbankabfragen aus den Zeilen. Vertragsverweise löst Wuschel über einen Index auf.
- Wuschel prüft beim Speichern die betroffenen Zeilenversionen und protokolliert die Änderungen. Die Einträge im Änderungsprotokoll bleiben standardmäßig 30 Tage erhalten.
- Der Schreiber kann Änderungen an Objektzeilen zusammen mit dem Laufzeitstand und dem Beleg in einer Transaktion veröffentlichen.
- Bei Änderungen an Vertragsname oder Beschreibung übernimmt Wuschel die geprüfte Vertragszeile und hält im Speicher nur den aktiven Registerstand.
- Anzeigenamen von Verträgen, Quellen und Verknüpfungen sowie Vertragsbeschreibungen lassen sich per API nach einer Vorschau direkt speichern. Der Beleg bleibt bei Wiederholung derselben Anfrage erhalten.
- Beim Abruf eines einzelnen Katalogeintrags lädt Wuschel gezielt dessen Zeile und bei Bedarf die zugehörige Hauptfassung.
- Die Katalog-API lädt passende Einträge seitenweise aus PostgreSQL. Ein Suchindex grenzt längere Suchbegriffe ein.
- Einen Vertrag legst du per API nach einer Vorschau vollständig an, änderst oder löschst ihn. Wuschel prüft nur den Vertrag und seine Nachbarn, schreibt genau eine Zeile und bewertet nur die betroffenen Verträge neu. Konflikte nennen Objekt und Version.
- Quellen, Verknüpfungen und Abhängigkeiten legst du per API nach einer Vorschau an, änderst oder löschst sie einzeln. Wuschel prüft nur die betroffenen Quellen, ihre Leser und mögliche Dubletten, schreibt genau eine Zeile und bewertet nur die betroffenen Verträge neu.
- Katalogeinträge speichert Wuschel nach einer Vorschau einzeln als Zeilen. Gelesen werden nur die geänderten Einträge, ihre Haupteinträge und Varianten, geschrieben wird genau die geänderte Zeile. Neu bewertet werden nur Verträge, die einen betroffenen Eintrag nachgeschlagen haben.
- Katalogpflege, Eintragseditor und vorbereitete Katalogaufträge schreiben im Zeilenmodus nur die geänderten Eintragszeilen. Wiedergaben während der Bearbeitung führen zu keinem Konflikt mehr. Das Wiederherstellen eines alten Katalogstands entfällt.
- Nach dem Speichern eines Vertrags sendet Wuschel an Home Assistant nur die Projektionszeilen, die sich geändert haben.
- Der Titelabgleich liest im Zeilenmodus nur die abgeglichenen Einträge und schreibt nur die geänderten. Eine laufende Wiedergabe führt beim Abgleich zu keinem Konflikt mehr.
- Die Bereichs-Reparatur schreibt im Zeilenmodus nur die verschobenen Einträge und ihre Sichtungen. Eine laufende Wiedergabe zwischen Vorschau und Ausführen führt zu keinem Konflikt mehr, ihre Zählungen bleiben erhalten. [#208](https://github.com/Levtos/prisma/issues/208)
- Hochstufen und Gruppieren in der Katalogpflege lesen im Zeilenmodus die Familie über den Master-Index statt den ganzen Katalog. [#208](https://github.com/Levtos/prisma/issues/208)
- Klassen speichern im Zeilenmodus je eine Zeile. Ein neuer Klassenwert oder eine neue Klasse ändert weder Vorlagen- noch Katalogversion. Das Werteschema einer Vorlage stammt aus der aktuellen Klassenzeile. [#208](https://github.com/Levtos/prisma/issues/208)
- Einen Klassenwert umbenennen oder löschen schreibt nur die Einträge, die ihn tragen. Verwendet ein Katalog, eine Vorlagenlogik oder ein Vertrag den Wert ausdrücklich, zeigt die Vorschau diese Stellen und das Speichern ist gesperrt.
- Eine Klasse einem Katalog zuordnen oder entziehen schreibt die Katalogzeile ohne neue Version. Beim Entziehen werden nur die Einträge mit Werten dieser Klasse bereinigt. Klassenwerte sind über einen Index durchsuchbar.
- Eine geöffnete Vertragsvorschau gilt als veraltet, wenn sich eine Klasse ihrer Vorlage inzwischen geändert hat.
- Vorlagen-Entwürfe, Importe und der Klassen-Umzug werden im Zeilenmodus als Mehrfachänderung in einer Transaktion übernommen. Geschrieben werden nur die geänderten Objekte und Katalogeinträge, eine Gesamtrevision entfällt. [#208](https://github.com/Levtos/prisma/issues/208)
- Ein Entwurf speichert seinen Basisstand mit, als Abweichungen der betroffenen Objekte. Hat sich die aktive Konfiguration inzwischen geändert, vergleicht Wuschel ihn beim Fortsetzen automatisch, auch im Zeilenmodus und nach Ablauf des Änderungsprotokolls. [#241](https://github.com/Levtos/prisma/issues/241)
- Wuschel stellt die Entwurfsbasis auch bei unterschiedlich geschriebenen Zahlen exakt wieder her. Beim Speichern ergänzt Wuschel die Basis älterer Entwürfe, wenn deren Prüfsumme zum aktiven Stand passt.
- Verträge, Quellen, Verknüpfungen und Abhängigkeiten speicherst du nach einer Vorschau direkt. Bei Konflikten zeigt Wuschel die betroffene Zeile und ihre Version.
- Katalogpflege und Klassenverwaltung laden und speichern im Zeilenmodus über die Datenbank. Die Katalogpflege zeigt jeweils eine Seite mit passenden Einträgen und lädt Varianten auf Abruf.
- Quellen- und Klassen-Umzüge sowie Importe kannst du nach der Vorschau gemeinsam speichern. Für Vorlagen gibt es weiterhin Entwürfe.
- Die Übernahmeprüfung vergleicht bei Katalogen nur noch deren Inhaltsrevision statt aller Einträge.
- Im Zeilenmodus gibt es keinen Gesamt-Rollback auf eine frühere Revision und keine Rücknahme des Klassen-Umzugs mehr, das Änderungsprotokoll ersetzt beides. Vorlagen- und Katalogversionen bleiben auch im Zeilenmodus unveränderlich.

## 1.0.0b37 - Klassen-Umzug und Wiedergabe korrigiert

- Wuschel schließt die Lesetransaktion vor der Berechnung großer Katalog-Entwürfe.
- Bei einem Abbruch siehst du den Fehlercode. Deine Eingaben bleiben für einen weiteren Versuch erhalten.
- Wuschel wertet wiederholte Meldungen zum selben Titel auch nach dem Katalogabgleich aus. [#203](https://github.com/Levtos/prisma/issues/203)

## 1.0.0b36 - Fällige Verträge gezielt auswerten

- Wuschel bewertet beim Zeittakt fällige Verträge und ihre Abhängigkeiten. Bei neuen Zuständen berechnet Wuschel die betroffenen Vertragswerte.
- Wuschel bündelt die Historienabfragen beim Zustandsabgleich und verwendet beim Neustart einen vorbereiteten Registerplan.
- Für Traber baut Wuschel nur geänderte Ausgabezeilen neu auf. Historische Registerdokumente und Katalogstände lädt der Verarbeiter. [#189](https://github.com/Levtos/prisma/issues/189)

## 1.0.0b35 - Zustandsänderungen schneller speichern

- Wuschel schreibt nur geänderte Zustandszeilen. Ohne Rückstau speichert Wuschel Eingänge sofort.
- Wuschel schaltet erst nach anhaltender hoher Last auf „geschützt“.
- Die Katalogübersicht läuft im Verarbeiter. Die Problemliste lädt nur die benötigten Vertragszustände.
- Unter „Aufträge“ siehst du deine Aktionen. Fertige Aufträge verschwinden nach drei Minuten. Fehlgeschlagene Aufträge zeigen einen Grund und lassen sich ausblenden. [#189](https://github.com/Levtos/prisma/issues/189)

## 1.0.0b34 - Weniger Arbeit im Wahrheitsweg

- Wuschel nutzt vorbereitete Daten für MQTT-Meldungen und Katalogabfragen.
- Laufende Verarbeiter arbeiten im Zustand „geschützt“ weiter. Wuschel übernimmt fertige Ergebnisse, sobald der Schreiber frei ist.
- Die Betriebsdiagnose zeigt die Zeit je Phase und das Alter offener Wahrheiten. [#189](https://github.com/Levtos/prisma/issues/189)

## 1.0.0b33 - Wahrheiten haben Vorfahrt

- Große Vorschauen, Übernahmen und Abgleiche laufen in eigenen Verarbeitern.
- Unter „Aufträge“ siehst du den Stand und kannst laufende Arbeiten bis zur Übernahme abbrechen.
- Auch bei hoher Last nimmt Wuschel deine Aufträge an und stellt sie in die Warteschlange.
- Beim Übernehmen einer neuen Konfiguration können Wahrheiten kurz (ca. 1–3 s) verzögert aktualisiert werden.

## 1.0.0b32 - Schaltungen und ihre Herkunft

- Steuerungen können Schaltungen über Traber anmelden. Ein gemeinsamer Ausführer verwendet die Kennung der beauftragenden Steuerung.
- Die Vorlage „Manuell geändert“ zeigt den Zeitpunkt des letzten belegten Wechsels und unterscheidet Steuerung, HA-Automation oder Skript, direkte HA-Bedienung und Änderungen ohne Herkunftsbeleg. Die Zuordnungsfrist ist am Vertrag einstellbar.
- Erzeuger lassen sich in der HA-Anbindung pflegen und per Entwurf übernehmen. [#176](https://github.com/Levtos/prisma/issues/176)

## 1.0.0b31 - Katalogklassen und Sensortypen

- Kataloge können benannte Auswahl-, Ganzzahl- und Ja/Nein-Klassen mit eigenen Standards verwenden. Die Katalogpflege zeigt die einzelnen Werte, ihre Herkunft und betroffene Varianten.
- Der Umzug und seine Rücknahme verwenden eine gemeinsame Registry- und Katalogübernahme. Die Vorschau zeigt alte Werte, neue Zuordnungen und betroffene Entitäten. Der Titelabgleich zeigt unbekannte Zahlen mit dem verwendeten Standard.
- Neu zugeordnete Katalogklassen lassen sich über einen Entwurf im zugehörigen Vertrag ausgeben. Beim Umzug greifen für ungepflegte Dimensionen die jeweiligen Standards.
- Apple TV erfasst Filme ohne zweite Titelzeile auch in Apps mit Serienerkennung als Einzeltitel.
- Sensortypen lassen sich pflegen und anhand von Geräteklasse, Einheit und Wertart gesammelt zuordnen. Präsenzmelder werden als Bewegung vorgeschlagen. Gleiche Aktualitätsregeln können zu einer Vorlage zusammengefasst werden, während Quellen ihre bisherigen Fristen und Lebenszeichengeber behalten. [#169](https://github.com/Levtos/prisma/issues/169)

## 1.0.0b30 - Schnellere Ansichten und verständliche Diagnose

- Die Entwurfsliste lädt Kopfdaten. Inhalte folgen bei Auswahl, abgeschlossene Entwürfe auf Wunsch.
- Katalogzahlen und Katalogpflege verwenden dieselbe aus Katalogstand und Sichtungen abgeleitete Zeilengrundlage. Warnungen nennen den logischen Anfragepfad.
- Die Übersicht nennt die Zahl gestörter Signale und unvollständiger Einstellungen. Sie zeigt Störungen, Erholung und Verbindungswechsel. „Regel ansehen“ führt zu den Ausgaben der Vorlage. [#171](https://github.com/levtos/prisma/issues/171)

## 1.0.0b29 - Lastdiagnose im Log

- Die Zeitmessungen für Vorgänge, Beobachtungen und PostgreSQL-Commits erscheinen bei DEBUG. Beobachtungsblöcke werden einmal protokolliert.
- Das Log nennt bei Lastwechseln beide Zustände, Gründe, Messwerte und den laufenden oder zuletzt beendeten Vorgang.
- Für aufeinanderfolgende verzögerte Messungen der Ereignisschleife gibt es eine Warnzeile mit Spitzenwert und den dabei überlappenden Vorgängen oder HTTP-Routenmustern. [#167](https://github.com/Levtos/prisma/issues/167)

## 1.0.0b28 — Verständliche Bedienung (A2)

- Verträge zeigen Ursache, Kette bis zur verantwortlichen Quelle und den nächsten Schritt. Ansehen legt keinen Entwurf mehr an.
- Änderungen bleiben lokal, bis du „In Entwurf speichern“ wählst. „Abbrechen“ verwirft nur deine Änderung; Fehlermeldungen nennen die betroffenen Felder.
- Vorlagenparameter können Standardwert, Gruppe und Darstellung (Uhrzeit, Dauer, Wochentag) tragen und erscheinen am Vertrag mit Erklärung, Bereich und „Auf Standard zurücksetzen“.
- Eine Lücke im Feiertagskalender macht nur noch betroffene Tage unbekannt; heute und morgen bleiben gültig, spätere Lücken erscheinen als Warnung. Das gilt auch für den Weckplan.
- Katalogpflege: denselben Master erneut wählen ändert nichts; Familien zusammenführen und Rollen tauschen mit vollständiger Vorschau.
- Lastschutz: Eigene Aktionen warten sichtbar, statt abgewiesen zu werden. Bleibt der Schutz bestehen, siehst du Messwert, Schwelle und den Link zu Betrieb.
- Kein kurzes „Nicht bereit“ mehr beim Tabwechsel; Auswahlwerte übersetzt, ⓘ-Hinweise ergänzt.
- Nur amd64. [Auftrag, Abnahme und Nachweise #152](https://github.com/Levtos/prisma/issues/152).

## 1.0.0b27 — Feiertagskalender

- In den Einstellungen jeder Feiertagsquelle lässt sich die maximal erlaubte Lücke auf 1 bis 12 Monate setzen (leer = 4). Die Prüfmeldung zeigt die eingestellte Grenze.
- Nur amd64. [PR #153](https://github.com/Levtos/prisma/pull/153).

## 1.0.0b26 — Wiederanlauf, Betriebsdiagnose und Selbstschutz

- Bereits migrierte Entwürfe benötigen beim Start keine Vollkopie des Zustands; Startphasen und Startversuche sind sichtbar.
- 55 Betriebseinstellungen und die Seite „Systemzustand“ zeigen Warteschlangen, Ereignisschleife, Speicherzeiten, Verbindungen und Lastzustand.
- Der Lastschutz erholt sich ohne Neustart; die HA-Projektion lässt sich getrennt pausieren. Traber kennzeichnet ausbleibende Projektionen nach der Karenz als veraltet.
- Nur amd64. Keine Schemamigration. [#135](https://github.com/Levtos/prisma/issues/135).

## 1.0.0b25 — Kartuschen-Umbau

- Die Zentrale verteilt Vorgänge über ausdrückliche Steckplätze; Katalogpflege, Titelübernahme, Weckplanung und Öffnungen liegen in eigenen Kartuschen.
- Traber schreibt nur geänderte Vertragszustände. Der Start protokolliert seine Phasen.
- Nur amd64. Keine Schemamigration, Konfigurationsformat unverändert. [#120](https://github.com/Levtos/prisma/issues/120).

## 1.0.0b24 — Startkorrektur

- Der Start bricht nicht mehr ab, wenn die Vorbereitung länger als eine Minute dauert.

## 1.0.0b23 — Stabilität, Prüftempo und HA-Schnittstelle

- Wuschel verarbeitet Beobachtungen während Prüfungen und Vorschauen weiter. Volle Puffer oder eine ausbleibende Projektionsbestätigung lösen keine HA-Neuverbindung aus. Ereignisse und Kontakte bleiben vollständig geordnet; Zustandsquellen können mit sichtbarer Verlaufslücke zusammengefasst werden.
- Gruppen-Commits und einmal berechnete Revisionsindizes senken die Grundkosten. Aktivierungen bleiben vollständig und atomar; die Prüfung externer Daten bleibt erhalten.
- Traber bewahrt letzte Werte bei kurzen Unterbrechungen mit 120 s Karenz und erhält nach dem Wiederverbinden einen vollständigen Snapshot. Primärfelder, `not_applicable`, Booleans als on/off und Zahlengenauigkeit sind vereinheitlicht.
- Feiertagslücken werden benannt. Das Schließen der Entwurfsauswahl ist ein stiller Abbruch; eine zu lange Vorbereitung endet mit verständlicher Meldung. Testvorlagen erscheinen ausschließlich in der Testumgebung.
- Nur amd64. Keine neue Datenbankmigration. Installation und Live-Abnahme erfolgen separat durch Benni und Claude. [Auftrag und Nachweise #100](https://github.com/Levtos/prisma/issues/100).

## 1.0.0b21 — Gerätebereiche, lesbare Katalogpflege und HTTP

- Einmalige Korrektur der importierten Katalogbereiche mit Vorschau je Katalog und einer Bestätigung: Master und Varianten ziehen gemeinsam um, Kollisionen behalten die gesetzte Live-Klasse und führen Sichtungen zusammen. Die voreingestellte PC-Leerung ist abwählbar. Historie bleibt als Revisionen erhalten; nur betroffene Schlüssel wirken neu.
- Der Title-Classifier-Abgleich verwendet künftig den belegten Gerätebereich; `default` ist für Gerätekataloge kein gültiges Ziel mehr.
- Alle Titel als Standardansicht, farbige Etiketten für Offen/Erledigt/Ausgeblendet sowie ein eigener Hinweis ohne Klasse. Gerätenamen und deutsche Medien-/Signalfilter ersetzen technische Kennungen und JSON.
- Apple TV zeigt den vorhandenen App-Namen bei unveränderter App-Kennung. Die bestätigte Bestandskorrektur entfernt alte leere Sichtungen; neue leere Schlüssel werden nicht erfasst.
- Titelimport, Aktivierung und manuelle Eingaben verwenden den HTTP-fähigen UUID-Helfer. Eine Quellprüfung verhindert neue direkte Aufrufe außerhalb dieses Helfers.
- Nur amd64. Keine neue Datenbankmigration, Traber bleibt unverändert. Benni führt die Bestandskorrektur selbst in der Oberfläche aus; für diese Version ist laut #92 kein vzdump erforderlich. Technische Installation und Live-Abnahme bleiben getrennt.
- [Auftrag #92](https://github.com/levtos/prisma/issues/92).

## 1.0.0b20 — Stabile Titelpaare, bestätigte Bereinigung und vollständige Sicherung

- Der Katalog zählt stabile Wiedergaben statt einzelner Meldungen. Titel und Interpret werden nur im Katalog zusammengeführt; die bestehende Vertragsauswertung und ihre Zeitpunkte bleiben erhalten. Gleichbleibende Meldungen und Pause/Fortsetzen zählen nicht erneut. Repeat verlangt einen belegten neuen Start; ohne ausreichende Quellenmarker bleibt diese Grenze sichtbar.
- Vollständige Unicode-Gruppenschlüssel verhindern Vorschläge durch gemeinsame Wortanfänge. Eine gemeinsame Masterregel und automatisch aktualisierte Auswirkungen gelten für Prüfliste und manuelle Auswahl. Katalogpflege steht unter Verträge, bietet Auswahllisten und lädt nach bestätigten Änderungen nach.
- Bereinigung ausschließlich über die Vorschau: belegte Übergänge, unklare Fälle mit gefilterter Sammelauswahl und gesperrte geschützte Einträge. Entfernen und Zählerreset verlangen Deine ausdrückliche Bestätigung; Installation allein ändert keine Katalogdaten. Alle laufenden Katalogzähler beginnen beim bestätigten Reset bei null.
- Konfiguration sichern funktioniert auch für bereits gespeicherte historische Herkunftsangaben. Die Datei bleibt unverändert vollständig; eine notwendige Korrektur wird erst beim Einlesen als Entwurf ausdrücklich angeboten. Aktuelle Entwurfssicherungen enthalten Katalogzuordnungen und redaktionelle Angaben.
- Pflegezeiten sind getrennt messbar; der b18-Rest zur konsistenten Vorschau bei Datenbankwiederherstellung ist korrigiert. Kein Speicherumbau und keine neue Datenbankmigration. Nur amd64; Traber bleibt unverändert auf 1.0.0b11.
- [Auftrag und Design #89](https://github.com/Levtos/prisma/issues/89), [Umsetzung und Prüfnachweise](docs/beta/b20/A2.md). Installation erst nach Bennis Bestätigung des vzdump von LXC 108; Bereinigung und Live-Abnahme bleiben eigene Schritte.

## 1.0.0b19 — Variantenvorschläge für Wuschel-Sichtungen

- Laufzeitschlüssel als JSON-Liste werden vor den bestehenden TC-Variantenregeln in Interpret und Titel zerlegt. Sichtungen ohne TC-Metadaten gruppieren damit nach Titel statt nach dem Interpretenpräfix. Getrennte TC-Felder bleiben führend; Vorschläge erfordern weiterhin deine Bestätigung.
- Katalogpflege, Variantenmodus, Detail und Abgleich zeigen lesbare Titel statt roher Listenschlüssel, einschließlich Masterbezügen und Auswahlfeldern. Gespeicherte Schlüssel, Identitäten und API-Werte bleiben unverändert.
- Original-, Remix- und Edit-Versionen sowie gemischte TC-/Wuschel-Bestände sind synthetisch geprüft. Die bestehenden TC-Regeln für Klammerzusätze und Wortpräfixe bleiben erhalten; andere Fassungen kannst du manuell gruppieren.
- GitHub-Beta als Pre-Release gemäß Bennis ausdrücklicher Freigabe; ausschließlich amd64. Keine neue Datenbankmigration; Traber bleibt auf 1.0.0b11. Installation, Import und Live-Abnahme erfolgen separat durch Benni.
- [Auftrag #80](https://github.com/levtos/prisma/issues/80), [Umsetzung und Claude-Review #87](https://github.com/levtos/prisma/pull/87).

## 1.0.0b18 — TC-Abgleich mit reaktionsfähiger Vorschau und Seitenübernahme

- Der Titelabgleich bereitet Snapshot, Plan und Übernahme außerhalb der Ereignisschleife vor. Wiederholte Konfigurations- und Katalogauflösungen entfallen; andere Anfragen bleiben während der Verarbeitung bedienbar.
- Ein Durchlauf liest den TC einmal und hält seinen Snapshot unter eigener Kennung. Seiten enthalten höchstens 350 Quelltitel; Master und Varianten bleiben zusammen. Jede bestätigte Seite wird atomar übernommen, die Kontextabbildung mit der ersten erfolgreichen Seite gespeichert. Abbruch erhält bereits übernommene Seiten; ein neuer Durchlauf zeigt die übrigen Abweichungen.
- Breite Vorschau mit festen Spalten, deutschen Datums- und Sichtungsangaben, Geräte-/Änderungsfiltern und zusammengefassten Kontextfehlern. Lade- und Fehleranzeigen stehen direkt bei den Aktionen. Zwei Tabs überschreiben ihre Durchläufe nicht mehr.
- Die Katalogpflege funktioniert auch über HTTP durch den UUID-Ersatz. TC-Vorrang, ersetzte Sichtungszahlen, ausgeblendete Titel und Dateiimport bleiben erhalten.
- Nur amd64. Keine neue Datenbankmigration; Traber bleibt auf 1.0.0b11. Installation, Import und Live-Abnahme erfolgen separat durch Benni. Die Zeit- und Parallelitätsnachweise sind synthetisch; der echte TC wurde für diese Korrektur nicht gelesen.
- [Auftrag #80](https://github.com/levtos/prisma/issues/80), [Umsetzung und Claude-Review #85](https://github.com/levtos/prisma/pull/85).

## 1.0.0b17 — Titelabgleich, Katalogpflege und Import-Korrekturen

- Manueller Abgleich mit dem Title Classifier: rein lesende Vorschau, dauerhaft gespeicherte Kontextabbildung und atomare bestätigte Übernahme. Der TC bleibt führend; ausgeblendete Titel sind immer enthalten, Sichtungszahlen werden ersetzt und unveränderte Zweitläufe erzeugen keine Inhaltsrevision.
- Stapelpflege, Variantenwarteschlange, Statusansichten, Filter und Details mit Kontextsichtungen und wirksamer Geräteklasse. Klassennamen bleiben über die vorhandene Legende pflegbar.
- Kategorie Geräte, Bereich statt Raum, deutsche Weckerbeschriftungen und verständliche Validierung unzulässiger Herkunft an Connectivity-/Scheduler-Quellen. Neue portable TV-Nutzungsvorlage v2 mit TV-an-Wächter.
- Import-Vorschau mit zwei bewussten Sammelaktionen: „Alle Konflikte: Datei übernehmen“ und „Alle Kategorien und Bereiche: aus Datei“. Alle Einzelauswahlen bleiben sichtbar und änderbar; kein automatisches Einlesen oder Aktivieren.
- Migration 009 speichert ausschließlich Wuschels Kontextabbildung. Nur amd64; Traber unverändert auf 1.0.0b11. Benni prüft den echten TC-Abgleich nach der Installation über dessen rein lesende Vorschau; keine Zugangsdatenweitergabe. Installation, Import und Live-Abnahme bleiben seine getrennten Schritte.
- [Auftrag #80](https://github.com/levtos/prisma/issues/80), [Review und Umsetzung #83](https://github.com/levtos/prisma/pull/83).

## 1.0.0b16 — Zustandserhaltung, Klimaformeln und vollständiger Beta-Bestand

- Kompatible Abläufe, Episoden, Captures und absolute Fristen bleiben bei Konfigurationsänderungen erhalten; eingangsabhängige Verlaufsspeicher werden gezielt geprüft. Der erste Start weist gespeicherte b15-Kontexte vor der Überführung nach. Bereits verlorene Zustände werden nicht rekonstruiert.
- Taupunkt, absolute Feuchte, gefühlte Temperatur und erwartete Fassadenstrahlung als typisierte Formeln mit benannten Eingängen, Legacy-Rechenwegen und ehrlicher Qualitätsweitergabe.
- Direkte Vertragsbeziehungen mit Namen, Art, Link und Rolle; indirekte Quellpfade unter Technischen Details. Manuelle Eingaben nur beim zuständigen Vertrag, passende Editor-Referenzen einschließlich enum → text.
- 14 portable Vorlagen und geprüfte private Pakete für den Bestand 59 → 81 → 85. Aktualitätsregeln gemäß Abschlussreview korrigiert; Connectivity DNS und Eltern-Standort bleiben zwei getrennte offene Einrichtungsvoraussetzungen. Private Daten werden nicht veröffentlicht.
- Ausschließlich amd64. Keine Datenbankmigration; Traber bleibt unverändert auf 1.0.0b11. Installation, Import, Übernahme und Live-Abnahme bleiben gesonderte Gates von Benni.
- [Umsetzung und Nachweise](docs/beta/abschluss/A2.md), [Auftrag #80](https://github.com/Levtos/prisma/issues/80).

## 1.0.0b15 — Medienwahrheiten, Klassenlegenden und Titelimport

- Importierbare Medienvorlagen für Geräte, Mediennutzung, führendes Gerät, Privatsphäre und Ruhe-Fakten. Besuch und Date erhalten eigene Start-/Stopp-Befehle; der Schlafablauf bleibt unverändert.
- Der PC bevorzugt den Host-Zustand und nutzt die Leistung nur als Rückfall mit Hysterese. Eine 10-s-Gnadenfrist überbrückt kurze Host-Unterbrechungen.
- Klassenlegenden erklären die Zuordnungen. Der neue v3-Titelimport bietet Vorschau, bewusste Ausschlüsse und atomare Übernahme mit Wiederholungsschutz.
- Musikschlüssel und Varianten werden automatisch gebildet; HomePods erkennen Titel ohne Interpret bei verfügbarer Quelle. Unbekannte oder ausgefallene Quellen bleiben unbekannt.
- Nur amd64. Keine Datenbankmigration; Traber bleibt auf 1.0.0b11. Private Importpakete und Titel liest Benni selbst ein; keine automatische Konfigurationsübernahme.

## 1.0.0b14 — Werte bei Übernahme erhalten, Schlaf und Wecken verständlich anzeigen

- Unveränderte Quellen behalten bei einer Konfigurationsübernahme im laufenden Betrieb ihre Beobachtung und den ursprünglichen Ablaufzeitpunkt. Geänderte Verknüpfungen, Neustart und eine bekannte HA-Unterbrechung verlangen weiterhin frische Meldungen.
- Schlafzustand und Weckplan zeigen in der Liste nur die Kernwerte. Die vollständigen Angaben und die Durchlauf-ID bleiben in der Detailansicht; der interne Schlafablauf ist gekennzeichnet.
- Deutsche Schlaf-/Weckfelder, Werte und Vorlagennamen; reine Anzeigenamen-Korrekturen erscheinen ohne fachlichen Importkonflikt in der Vorschau.
- Ab b14 ausschließlich amd64. Keine Datenbankmigration; Traber bleibt auf 1.0.0b11. Einlesen und Übernahme des privaten Korrekturpakets macht Benni.

## 1.0.0b10 — Kalenderabruf und Importdialog

- Kalender werden über die richtigen HA-Dienstparameter gelesen. Traber 1.0.0b10 benötigt einen HA-Neustart.
- Die Kalenderquelle zeigt „Zuletzt gelesen“, „Gültig bis“ und einen sicheren Fehlercode. Warnungen wiederholen sich erst nach einem zwischenzeitlich erfolgreichen Abruf.
- Nach der Aktualitätsauswahl prüft Wuschel die Importvorschau automatisch erneut. Unveränderte Quellen benötigen keine Zuordnung; ohne Sensortyp-Auswahl bleiben die Regeln aus der Datei erhalten.
- Keine Datenbankmigration und keine Änderungen an Vorlagen oder Importpaketen.

## 1.0.0b9 — Zeit, Tag und Sonne (Kandidat)

- „Wert im Jahresverlauf“ berechnet saisonale Werte aus Datum und bearbeitbaren Stützpunkten.
- „Passender Termin aktiv“ erkennt passende Kalendertermine und plant Beginn, Ende und Gültigkeitsgrenzen ohne neuen Abfragetakt.
- Sieben importierbare Vorlagen für Tagesphase, Tagesart, Jahreszeit, Sonne und Außenhelligkeit; Kategorie „Zeit, Tag und Sonne“.
- Kalenderinhalte bleiben privat. Vorhandene Vorlagen und Traber 1.0.0b5 bleiben unverändert; keine Datenbankmigration.

## 1.0.0b8 — Stabile HA-Verbindung nach Übernahme

- Eine noch offene HA-Projektion der vorherigen Verbindung kann nach dem Übernehmen keine endlose Neuverbindung mehr auslösen. HA-Quellen erhalten wieder ihren ersten Snapshot.
- Eine Zeitüberschreitung auf der aktuellen Verbindung führt weiterhin zur Neuverbindung.
- Traber bleibt unverändert auf 1.0.0b5. Keine Datenbankmigration und keine Änderung an Anwesenheitsvorlagen.

## 1.0.0b7 — Anwesenheit und Gerätezeit

- „Erster verwertbarer Wert (Reihenfolge)“ ergänzt die Zusammenführungsstrategien; gehaltene Werte behalten ihre Frist.
- Ausdrücklich gewählte Gerätezeitattribute akzeptieren Unix-Sekunden. Fehlende, ungültige und zukünftige Gerätezeiten liefern keinen Frischebeleg.
- Neun importierbare Anwesenheitsvorlagen einschließlich Ortsname, Ankunft, Abfahrt, Durchfahrt und Haushalt.
- Erneute Ankunft, Abfahrt oder Durchfahrt innerhalb der Haltefrist beendet die alte Anzeige und bereitet den nächsten Zyklus vor.
- Traber bleibt unverändert auf 1.0.0b5. Benni liest das private Konfigurationspaket selbst ein und übernimmt es.

## 1.0.0b6 — Programmversion und Beschreibung

- Die API liest ihre Programmversion aus den installierten Paketmetadaten; ein übersehener Versionsliteral kann die Anzeige nicht mehr zurücksetzen.
- Der Image-Test prüft zusätzlich die tatsächliche Programmversion. Ein Regressionstest deckt den Unterschied zwischen Paket und API ab.
- App-Beschreibung ohne Phasen-/Versionsangabe, aktueller README-Stand und Regression gegen veraltete Beschreibungen.
- Traber bleibt unverändert auf 1.0.0b5.

## 1.0.0b5 — Nachweise, HA-Sensoren und Verlauf

- Identische retained-Messungen verdrängen nach einem Neustart keinen gültigen Gerätenachweis; Alterung und Fristen bleiben unverändert.
- Verträge können einzeln als HA-Sensor über Traber 1.0.0b5 angezeigt werden. Unbekannte Werte bleiben unbekannt.
- Verlauf mit 24 Stunden / 7 Tagen, Schema-Reihenfolge für Aufzählungen und Zeitpunkt/Wert/Status am Messpunkt.
- Store-Angebot erst nach veröffentlichten und anonym geprüften Images; Veröffentlichung übernimmt die vollständig grüne CI für identischen Inhalt.
- Produktionsabhängigkeiten blockieren das Audit-Gate, Entwicklungsabhängigkeiten erscheinen als Warnung.

## 1.0.0b4 — Aktualitätsvorlagen

- Gemeinsame und eigene Aktualitätsregeln, bestätigte Sensorarten und nachvollziehbare Weiterführung bei Regeländerungen.
- Fehlercodes bei beschädigten Altentwürfen ohne Ausgabe privater Inhalte; belastbare Wartepunkte in den E2E-Tests.
- Testabhängigkeit undici auf 8.12.3 aktualisiert.

## 1.0.0b3 — Entwürfe und sichere Übernahme

- Entwürfe können veraltete Grundlagen nicht still ersetzen; Übernahme und Importbeleg werden atomar gespeichert.
- Altentwürfe werden ohne Löschen migriert und bei fehlenden Belegen zur Prüfung erhalten.

## 1.0.0b2 — HA-Verbindungsaufbau

- Streng steigende WebSocket-IDs, eindeutige Zuordnung von Antworten und sichere Fehlerdiagnosen.

## 1.0.0b1 — Öffnungen und HA-Verbindung

- Vier Öffnungen und drei Zonen können mit geprüften Pakettypen konfiguriert werden.
- Direkte MQTT-Geräte-Evidence mit Heartbeat, asymmetrischer Fusion und unverlängerlicher Grace.
- Sicher begrenzte Wiederbewertung beim Wuschel-Neustart; Retain und Replay schaffen keinen neuen Nachweis.
- Lebenszeichen-Grenzen im bestehenden Vertragsformular und neue Kategorie Öffnungen.
- Erste veröffentlichte Öffnungs-Beta mit Traber 1.0.0b1.

## 1.0.0a10 — Wuschel / Traber (A2, vor Release)

- Neue Produktnamen, Slug wuschel und Domain traber, Protokoll 2 und lokale Brandbilder.
- Einhorn-Herde mit unveränderten Originalen in Control und reproduzierbaren Ableitungen.
- Verwaltete Kataloge mit Master/Varianten, sofortiger atomarer Pflege und gezielter Neubewertung.
- Ein Menü Import & Export, vollständige Vertragsabschlüsse, Kategorien/Räume und Kataloginhalte.
- Alle App-Optionen in Deutsch/Englisch, sicherer MQTT-Modushinweis und Technische Details.
- Neue Datenbank nur über Bennis vorbereiteten, nicht ausgeführten Teil-B-Block.
- Titelkatalog-Planer nur lesend; ein Bestandsimport braucht ein eigenes späteres Go.


## 1.0.0a8 — Mimir (vorbereitet, 2026-10-17)

- Neuer App-Slug mimir und Bifröst-Domain bifrost; eigene Installation, Terra bleibt erhalten.
- Instanzparameter, lokale Uhr/Kalender, n-Klassen, Textregeln und benannte Formeleingänge.
- Lebenszyklus für Versionen, eigene Vollständigkeitsachse und normale Freshness bei HA-Ausfall.
- Referenzbewusste Aufbewahrung/Verdichtung und begrenzte Teilbewertung mit Kapazitätsnachweis.
- Verständliche Texte, fortgeführter Ja/Nein-Verlauf und Quellennamen bei Typsperren.
- [Alpha-8-Nachweise](https://github.com/levtos/mimir/blob/main/docs/alpha8/ABNAHME.md).
  Noch kein Release oder Installationsnachweis; Teil B erst nach Bennis Go.

## 1.0.0a7.post1 — Befunde aus dem UX-Live-Test (vorbereitet, 2026-10-17)

- Einheitlicher Serverzustand in Übersicht, Vertragsplakette und Filter; konkrete historische Typ-/Einheitskonflikte.
- Fehlerhafte Entwürfe mit erklärtem Strich im Änderungszähler; einheitenabhängige Rundung.
- Quellennamen, ein Hinzufügen-Einstieg, passende Aktualitätsfelder und Minutenhilfe.
- Breiter Verlauf mit beschrifteten Achsen und Ja/Nein-Stufen; betroffener Eingang und Wertalter in „Warum?“.
- Du-Form, verständliche Entwurfs-/Versions-/Konfliktsprache, 179 ungenutzte deutsche Schlüssel entfernt; App-Beschreibung aktualisiert.
- [Korrekturen und acht Firefox-Nachweise](docs/workbench/alpha7-post1/KORREKTUR.md), [Release-Vorbereitung](docs/releases/1.0.0a7.post1.md).
  Kein Merge, Release, Image-Publish oder Installation vor neuem Go. Alpha 8 bleibt getrennt.

## 1.0.0a7 — Terra nach Aufgaben bedienen (vorbereitet, 2026-10-17)

- UX-Nachprüfung K.01–K.06: Server-Änderungszähler, schlanke Entwurfsleiste, Vertragsnavigation, Alltagssprache, deutsche Zeitwerte, Minutenhilfe und Statusdarstellung korrigiert; 18 neue Chrome-/Firefox-Nachweise.

- Zweistufige Module und eigene Unterseiten, alte Links mit Weiterleitung; Bereitschaft
  mit Zähler und Lösungslinks; eine Übersicht mit Schnellaktionen, Vertragsproblemen und Ereignissen.
- Live ansehen / Bearbeiten, automatischer Entwurf am aktuellen Ort, sichtbares Prüfen und
  Übernehmen; Name freiwillig; ein Speichern. Versionen mit Zeit, aufgezeichnetem Akteur und Notiz.
- Vertragsliste mit Wert, Einheit und einem Zustandschip; Details mit Warum, Herkunft,
  Verlauf und Ablaufbefehlen. Import auf eigener Seite mit Prüfung vor Übernahme.
- Geräteführung aus Home Assistant samt Abhängigkeit, Quelle, Verknüpfung und ausdrücklicher
  Typumwandlung; veränderbare Aktualitätsvorlagen; einfache typkonsistente neue Vorlagen.
- Geprüfter Quellenumzug unter neuer Kennung; alte Quelle und Geschichte bleiben erhalten.
- Angenommene ADR 0004: administrativer Ablauf-Neustart nur bei Freigabe, mit Bestätigung,
  Auswirkungen, Grund, Audit, Versions-/Zustandsprüfung und manueller Kennzeichnung bis zum Datennachweis.
- Lesbare Zusammenhänge, Nachweis-Quellenauswahl und Tabellen; gedämpfte Farben,
  graues Unbekannt, geprüfte AA-Kontraste und deutsche Texte aus `de.json`.
- [Umfang, Upgrade und Grenzen](docs/releases/1.0.0a7.md),
  [vollständige Abnahmematrix](docs/workbench/alpha7/ABNAHME.md).
  Merge, Tag, Release, Image-Publish und Installation bleiben bis zu Bennis neuem Go gesperrt.

## 1.0.0a6 — Korrekturen nach UX12 (2026-10-16)

- HA-/Bridge-Status entspricht dem Bedarf der aktiven Konfiguration, auch nach Zurücksetzen.
- Typ und Einheit von Quellen bleiben ab der ersten Übernahme unveränderlich; Wertelisten
  dürfen wachsen. HA-Verknüpfungen erhalten eine ausdrückliche passende Typumwandlung;
  Altbestand kann sie per „Umwandlung ergänzen“ hinzufügen. Prüfung nennt Quelle und Eingang.
- Abläufe zeigen fehlende Neustart-Bedingungen und Warnungen bei konstant Nein. Nach einem
  Kontextwechsel erfolgt Wiederherstellung ausschließlich mit gültigen Daten und erfüllter
  Bedingung; zustandslose Befehle melden `state_unknown`. B2 bleibt ADR-0004-Entwurf.
- Sichtbare Dialogbestätigung, korrekte Konflikt-Kopie, aktuelle Version/Assistentenaussage,
  Neu-Synchronisierungszähler, Feldsprünge und benannte Kreisverweise korrigiert.
- ID-Grenzen, verständliche Import-/Entwurfslimit-Meldungen, angemessene Prüffehler-Logs,
  passende Auswahllisten und deutsche Zahlen-/Zeit-/Einheitenanzeige.
- Oberfläche vollständig über `de.json`/`t()`, vorbereitete leere `en.json`, deutsche
  Code-Tabellen, Terra/Einstellungen; AST-Sprachscan und JSX-Lint in CI. Keine neue Navigation.
- [Alpha-6-Umfang und Nachweise](docs/releases/1.0.0a6.md). K7 wird ausschließlich als
  Runbook vorgelegt. Merge, Tag, Pre-release und beide Images wurden nach Bennis Go
  veröffentlicht und anonym geprüft; Installation, DB-Reset und Live-Abnahme bleiben getrennte Gates.

## 1.0.0a5 — Terra Workbench (2026-10-14)

- New React 19 / TypeScript / Vite 8 / Tailwind 4 administration UI replacing the Svelte engineering UI:
  manual-first, capability-driven editors for all Alpha-4 definitions, rules, state machines, sources,
  bindings, catalogs and contracts; Registry Studio (drafts, validation, diff/impact, activation,
  rollback, OCC conflict handling); graph; diagnostics, history, explain, commands; administration.
- First-run assistant ported without functional or security changes.
- Frontend only: no backend, API, schema or legacy change. `dev/workbench_demo.py` is a local review aid.
- Independent review fixes T1B-01 through T1B-07 and UX-01: packaged frontend fixtures,
  safe draft selection, exact validated activation candidates, typed nested JSON values and
  catalogs, dynamic/recursive schemas, token cache isolation and direct text-catalog authoring.
- Additional corrections C1–C8: preserve edits across delayed saves; bind activation to draft
  version and active revision; shared request budget and 429 handling without write retries;
  typed enums/ref/allOf/null/open-object editing; honest incomplete explain data; sequenced
  live/resync/unknown states; member order/unknown metadata/node-ID preservation; saved freshness defaults.
- Flexible panels: collapsible fixed navigation, drag-and-drop and keyboard ordering, panel widths,
  installation-scoped layout persistence and reset without losing editor state or writing registry data.
- Release authorized by Benni; publication evidence is recorded in the GitHub Alpha pre-release.
  Visible Firefox/Touch, real HA-Ingress/Supervisor embedding, real discovery, accessibility and
  Live acceptance remain **not verified**. No automatic installation or registry activation.
- [Workbench evidence](docs/workbench/codex-review-fix.md) and [Alpha 5 release notes](docs/releases/1.0.0a5.md).

## 1.0.0a4 — Declarative Platform (prepared, 2026-10-12)

- Declarative Core Platform: closed, versioned rule language on the existing engines
  (three-valued boolean logic, compare, map, first-match, bucket, formulas, fusion,
  stable_for/dwell/grace/edge/delta/age) and data-defined state machines with typed commands.
- Manual-first authoring: draft CRUD with OCC and metadata, unsaved aggregate validation
  with JSON-Pointer issues, semantic diff and static impact, explicit activation, rollback,
  export and re-import through the same public APIs.
- Workbench APIs: capabilities and schemas, reason catalog, contract diagnostics and explain,
  bounded history with cursors, exact evidence resolution, read-only HA entity discovery,
  server time, readiness reasons on WebSocket, administrative audit.
- Alpha-3 compatibility: config schema 1, API/Bridge protocol 1, DB migrations and
  installation ID unchanged; pure v1 documents keep the released storage shape; declarative
  definitions require explicit `fingerprint_version: 2`. Downgrade only via a matching backup pair.
- Opus review corrections OPUS-A4-01–A4-17 and OPUS-A4-D2-01/D2-02 included; follow-ups F1
  (retention/indexes/production scale) and F2 (large graphs) remain open.
- Release preparation only; publication and HA/Supervisor Live acceptance remain separate gates.
- [Alpha 4 scope, publication and upgrade notes](docs/releases/1.0.0a4.md).

## 1.0.0a3 — Phase 1A (prepared, 2026-10-11)

- Reusable producer lifecycle, temporal/state-machine orchestration and multi-field contracts.
- Multistage graph/restore coverage, dependency monitoring, declared refresh and typed commands.
- Commands reject producer evaluation failures atomically; replay remains idempotent.
- Lifecycle regressions for semantic changes, removal, resume and ordered shutdown.
- MQTT-only readiness and visible diagnostics for invalid Supervisor options.
- Release preparation only; publication and Live acceptance remain separate gates.
- [Alpha 3 scope, publication and upgrade notes](docs/releases/1.0.0a3.md).

## 1.0.0a2 — First-Run-Wizard (2026-10-10)

- Ingress-only first-run wizard before database/identity, CSRF-protected setup API.
- Private resumable connection authority, local LXC provisioning and secret import.
- Existing Alpha identity/configuration retained, explicit initialize/adopt gates.
- Bridge onboarding through HACS with honest missing/restart ambiguity and release blocker.
- Explicit confirmed Bridge config-entry setup; persistent wizard completion separate from readiness.
- Alpha release authorized after Opus GO with limitations; no automatic live installation.
- Upgrade, backup, rollback and deferred review tasks: [Alpha 2](docs/releases/1.0.0a2.md).

## 1.0.0a1

Platform Alpha 1 Foundation, tracked in issue #1. See the app changelog and
`docs/platform-alpha1/completion-report.md` for exact evidence and open gates.
