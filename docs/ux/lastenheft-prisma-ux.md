# Prisma · UX-Lastenheft

Stand 22.12.2026 · Entwurf zur Prüfung · Grundentscheidung von Benni am 19.12.2026

[Bestand](#2-bestandsaufnahme) · [Navigation und Bedienung](#3-so-bedienst-du-prisma) · [Übersicht](#4-übersicht) · [Verträge](#5-verträge) · [Quellen](#6-quellen) · [Kalender und Tagesphase](#7-kalender-und-tagesphase) · [Änderungen](#8-änderungen) · [Einstellungen](#9-einstellungen) · [Expertenbereich](#10-expertenbereich) · [Spiegelung](#11-was-kaleido-für-die-spiegelung-können-muss) · [Abnahme](#12-gemeinsame-abnahme) · [Geklärte Kalenderfrage](#13-bisherige-kalenderwörter)

**Gezielte Neuentwürfe vom 26.12.2026 (#340, #259):** [Mediathek und Werkzeuge – Klickmodell, Bilder und Abnahme](mockups/mediathek-und-werkzeuge/README.md). Dieser Entwurf zur Freigabe ersetzt nach Bennis Zustimmung die bisherigen Katalogbilder (§ 6.2) und den Einstieg in den Werkzeugkasten (§ 9.1); alle übrigen Festlegungen einschließlich § 7.2a bleiben erhalten.

**Bildprüfung vor dem Bau** · [Vorlagen und Abnahme je Ansicht](mockups/README.md) · [Klickmodell](mockups/index.html) · [Bauauftrag #303](https://github.com/Levtos/prisma/issues/303)

Die Bilder stehen zur Freigabe durch Benni. Erst danach dienen sie als Vergleich für Claude Code. Ein Farbwechsel allein erfüllt keine Abnahme.

## 1. Was du mit Prisma tun kannst

Du öffnest Prisma am 21. Juni im Beispieljahr 2027 und siehst „Der Frühmorgen beginnt heute um 05:15 Uhr“. Du willst wissen, warum. Ein Tipp zeigt dir, wie der Sonnenaufgang den Beginn bestimmt. Du probierst eine andere Verteilung aus und siehst, welche Tage sich ändern. Du kannst jederzeit zurück, ohne etwas zu ändern.

**Verbindlich.** Ein Kind von sechs bis zehn Jahren ohne Technikwissen soll Prisma bedienen können. Kaleido ist der normale Einstieg. Fällt Kaleido aus, öffnest du dieselbe Oberfläche direkt in Prisma. Prisma bestimmt die Werte, ihre Verlässlichkeit und die Wirkung jeder Änderung. Beide Einstiege verwenden das Kaleido-UI-Kit. Handy ab 360 px, Tablet und Desktop sind ab der ersten Fassung gleichwertig.

**Was hier entschieden ist.** Der Auftrag vom 19.12., die Freigabe zu M9.2 und die ausdrücklich verlinkten Fachentscheidungen gelten. Die Aufteilung der Seiten, ihre Texte und die Bedienfolgen sind der Entwurf für die Abnahme. § 2 beschreibt den heutigen Bestand. § 13 hält die Entscheidung zu früheren Kalenderwörtern fest. Dieses Heft erteilt keine Freigabe für Bau, Umstellung oder Betrieb.

**Was sich gegenüber früher ändert**

- Der Beschluss zur begrenzten Überarbeitung aus [#151](https://github.com/Levtos/prisma/issues/151#issuecomment-6913210375) galt für die damalige Version. Die neue Oberfläche löst den bisherigen Look und den früheren Maßstab „Teenager“ ab. Alte Befunde sind Prüffälle, keine Liste heute nachgewiesener Fehler.
- [ADR 0001](https://github.com/Levtos/control/blob/main/docs/adr/0001-ux-frontend-standard.md) und [control #17](https://github.com/Levtos/control/issues/17) bleiben Grundlage für gemeinsame Bedienung, Zustände, Lesbarkeit und Datenschutz. Hier gelten die konkrete Gestaltung von Kaleido und die drei gleichwertigen Breiten. Desktop-Vorrang, eine eigene dunkle Prisma-Optik und technische Kennungen in der Fehlersuche entfallen.
- [Kaleido #16](https://github.com/Levtos/kaleido/issues/16) löste die reine Verlinkung aus [ADR 0003, Punkt 5](https://github.com/Levtos/control/blob/main/docs/adr/0003-kaleido-app.md) ab. Die bisherige Teilverwaltung ist ein Zwischenstand. § 11 verlangt dieselben Aufgaben an beiden Einstiegen.
- [#295](https://github.com/Levtos/prisma/issues/295) und [#266](https://github.com/Levtos/prisma/issues/266#issuecomment-7858404381) gehören in einen Auftrag und dieselbe Version. Die Handybedienung umfasst alle Seiten und Dialoge.

## 2. Bestandsaufnahme

Prisma 1.2.0, geprüft am [Quellstand vom 19.12.](https://github.com/Levtos/prisma/tree/d59f2cb9c8d9ad2e77343020ef1b80cc04b96ba0/frontend/src) anhand von [Navigation](../../frontend/src/lib/navigation.ts), [Seiten](../../frontend/src/Workbench.tsx), [Rahmen](../../frontend/src/components/Shell.tsx), [Einrichtung](../../frontend/src/setup/SetupWizard.tsx), [Fachansichten](../../frontend/src/features) und [Eingabeformularen](../../frontend/src/editors). Das ist eine Bestandsaufnahme der angebotenen Wege, keine Live-Prüfung. Manche Aktionen erscheinen nur bei passendem Vertrag, Recht oder älterem Datenbestand.

### 2.1 Seiten und Teilansichten

| Heute | Wozu die Ansicht dient | Ziel und Verbleib |
| --- | --- | --- |
| Erststart · Willkommen, Datenbank verbinden und einrichten, HA-Anbindung einrichten, Abschluss | Verbindung prüfen, Einrichtung fortsetzen, Ergebnis lesen | Bleibt als geführter Erststart, erneut über Einstellungen › Einrichtung (§ 9) |
| Übersicht | Bereitschaft, fehlende Angaben, gestörte Signale, Schnellaktionen, letzte Ereignisse | Bleibt, Ursachen vor Zählern (§ 4) |
| Verträge › Meine Verträge und Kategorieeinstiege | Suchen, ordnen, anlegen, Werte vergleichen | Eine Liste mit Kategorie- und Bereichsfiltern (§ 5) |
| Vertragsdetail › Zustand einschließlich Verlauf, Konfiguration, Abhängigkeiten | Werte erklären, Eingänge und Regeln ändern, Verwendung finden | Zustand, Verlauf und Einstellungen. Abhängigkeiten unter „Warum?“ und „Wer nutzt das?“ (§ 5) |
| Verträge › Zusammenhänge | Abhängigkeiten ab Quelle oder Vertrag verfolgen | Lesbare Kette am jeweiligen Objekt, Gesamtansicht im Expertenbereich (§ 10) |
| Eigene Vorlagen, Eingebaute Vorlagen, Vorlagendetail mit Verwendung und Bearbeitung | Regel, Ablauf, Version und Nutzer prüfen | Regel am Vertrag lesbar, beide Listen und Bearbeitung unter „Vorlagen“ für Experten |
| Quellen › Meine Quellen, Verknüpfungen, Abhängigkeiten samt Einzelansichten | Herkunft, Zuordnung und benötigte Werte pflegen | Gemeinsam in Quellen › Quelle ansehen, Sonderfälle unter „Mehr“ (§ 6) |
| Quellen › Aktualität | Meldedauer, Erreichbarkeit, Typen und Ausnahmen zuordnen | Am Wert und als gemeinsame Pflege unter Quellen |
| Quellen › Wertelisten | Werte, Zuordnungen, Versionen und Verwendung pflegen | Am Ursprung verlinkt, Pflege mit Katalogen unter „Mehr“ |
| Mailbox › Kalender | Abrufe prüfen, Quelle öffnen, gemeinsame Suchliste für Urlaub und Krankheit verwalten | Bleibt mit getrennten Listen im Zielbild (§ 7) |
| Katalogpflege › Alle Kataloge und Einzelkataloge | Einträge suchen, zuordnen, prüfen, frühere Inhalte lesen | Quellen › Kataloge, Pflege im Alltag erreichbar (§ 6) |
| Katalogpflege › Klassen, Titel abgleichen | Bedeutung und Zuordnung pflegen, Unterschiede zur früheren Sammlung prüfen | Klassen beim Katalog, Umzüge und Abgleich unter Experten › Übertragen |
| Entwürfe & Konfigurationen › Entwürfe, Entwurfsdetail | Offene und erledigte Arbeiten finden, prüfen, vergleichen, fortführen und übernehmen | Änderungen › Entwürfe mit Detail (§ 8) |
| Konfigurationen | Aktiven und frühere Gesamtstände ansehen und vergleichen | Änderungen › Versionen, getrennt von Vorlagenversionen |
| Import & Export | Sicherung, Einlesen, Titelübernahme, Konflikte | Änderungen › Dateien, Sonderfälle unter Experten › Übertragen |
| Aufträge über die Kopfleiste | Laufende Arbeit, Ergebnis, Abbruch und Wiederaufnahme finden | Bleibt über den Kopf und Änderungen › Aufträge erreichbar |
| Einstellungen › System, Systemzustand | Betriebsbereitschaft, Gründe, Start, Verbindungen, Last und Wartezeiten | Zusammen unter „Wie geht es Prisma?“, Messwerte in der Fehlersuche |
| Einrichtung, Verbindungen | Installation, Anbindung, Datenempfang, Ausgabe und Erzeuger prüfen | Gemeinsame Gruppe in Einstellungen, seltene Eingriffe unter Experten |
| Benachrichtigungen, Aufbewahrung, Betrieb | Meldungen, Verlaufsdauer und Werte nach Neustart festlegen | Meldungen und Aufbewahrung bleiben, Betrieb unter Experten |
| Zugangsschlüssel, Protokoll | Zugänge erneuern, Verwaltungsaktionen und Ausgang nachsehen | Experten › Zugänge und Protokoll, Ereignisse auch von der Übersicht |
| Fehlersuche › Aktueller Zustand, Vertrag genauer prüfen, Verlauf | Gründe, Wiederherstellung, Durchläufe und Zeitregeln nachvollziehen | Kernaussage beim Vertrag, Vertiefung unter Experten › Fehlersuche |
| Fehlersuche › Gespeicherte Stände und Lücken, Nachweis, Befehle | Unterbrechungen erklären, Herkunft nachsehen, erlaubte Aktionen auslösen | Experten › Fehlersuche mit Rückweg zum Vertrag |
| Tagesphase im Vertragsdetail und in Vorlagen | Bisherige Jahreskurven lesen und bearbeiten | Eigene Seite mit Jahresvorschau (§ 7.2), ein gemeinsamer Einstieg auch vom Vertrag |

Frühere Adressen für Vertragswahl, Vertragsimport, Vorlagen, Quellen, Register, Entwürfe, Übertragung, Zusammenhänge, Verwaltung und Diagnose leiten heute weiter. „Katalogpflege“ ist auch über eine frühere Einstellungsadresse erreichbar. Diese Wege behalten ein passendes Ziel. Sie erzeugen keine weiteren Menüpunkte.

### 2.2 Dialoge, Assistenten und Bestätigungen

Wiederkehrende Schritte sind einmal für alle Aufruforte aufgeführt. Die letzte Spalte nennt den künftigen Ort. Aufklappbare Hilfen und eingebettete Eingaben sind mit erfasst.

| Heute | Zweck | Künftig |
| --- | --- | --- |
| Offene Bedingungen, Verbindungshinweise, Ausgabe pausiert, Speicherauftrag wiederfinden | Grund, Abhilfe und ausstehenden Vorgang öffnen | Kopf, Übersicht und betroffene Stelle |
| Anordnung anpassen, verschieben, Breite ändern, zurücksetzen | Eigene Lesereihenfolge wählen | Seitenmenü, auch mit Pfeilen, zurück zur Grundansicht |
| Einrichtung bestätigen, Anbindung anlegen, Ergebnis prüfen | Bestehende Einrichtung schützen, Doppelanlage vermeiden | Geführte Einrichtung, eigene Bestätigung vor Änderung |
| Neuer Vertrag mit Gerät, ohne Gerät oder aus Vorlage, Gerät beim Verknüpfen hinzufügen | Quelle und passende Eingänge wählen | Ein Assistent unter Verträge und Quellen |
| Vertrag bearbeiten und entfernen, Kategorie und Bereich ändern | Werte, Schwellen, Zuordnung und Folgen prüfen | Vertrag › Einstellungen |
| Weckplanung bearbeiten, Wecksignale aus Datei zuordnen | Regeln pflegen und zwei Signale verbinden | Gemeinsam beim Schlafablauf (§ 5.4) |
| Vorlage anlegen, mitgelieferte als eigene übernehmen, bearbeiten, entfernen | Regel lesen, eigene Fassung vorbereiten | Vorlagen im Expertenbereich |
| Neue Vorlagenversion, Verträge umstellen | Kopie erstellen und Nutzer auswählen | Zwei getrennte Schritte mit Folgen für Fristen und Zustände |
| Regel-, Feld-, Werte- und Ablaufeditor, Jahreskurve, Fristen, erneute Abfrage | Bedingungen, Herkunft, Zeitpunkte und Übergänge pflegen | Geführte Fachfelder, komplexe Regeln unter Vorlagen, Tagesphase nur in § 7.2 |
| Gerät suchen, Eintrag und Eigenschaft aus Home Assistant wählen | Messwert zuordnen | Suchauswahl mit Name, Art und Bereich (§ 6) |
| Manuelle Quelle oder Kalender hinzufügen, Angabe eintragen oder zurücknehmen, Weckausnahme | Herkunft einrichten oder eine zeitlich gültige Angabe machen | Quelle, passende Handangabe auch am Vertrag |
| Quelle, Verknüpfung, Werteliste oder Abhängigkeit anlegen, bearbeiten, duplizieren, entfernen | Bausteine pflegen, Löschfolgen prüfen | Am gewählten Eintrag, gemeinsame Vorschau |
| Zuordnung ändern, Quelle umziehen | Gleichartigen Eingang ersetzen oder Werteart mit betroffenen Verträgen wechseln | Zwei erklärte Wege an der Quelle |
| Aktualität bearbeiten, Quellen zuordnen, Sensortyp bestätigen oder verwalten, gleiche Regeln bündeln | Einzelwert oder gemeinsame Frist ändern | Quelle › Aktualität, gemeinsame Pflege mit betroffener Liste |
| Eintrag umbenennen, ein- und ausschalten, Einzel- und Sammeländerungen prüfen | Namen, Folgen und Umfang vor dem Speichern erkennen | Gemeinsame Vorschau (§ 3.3) |
| Titeldetails, Zuordnung bearbeiten, speichern, löschen, Hauptrolle wechseln | Bedeutung, Herkunft und Folgen für Varianten prüfen | Katalog › Eintrag |
| Gemeinsam pflegen, Varianten prüfen, Klasse wechseln und bestätigen | Mehrere Einträge zuordnen oder überspringen | Auswahl im Katalog mit genauer Stückzahl |
| Frühere Katalogfassung ansehen oder übernehmen, neue Katalogversion, Nutzer umstellen | Frühere Inhalte von neuen Regeln trennen | Katalog › Änderungen, nur erlaubte Schritte |
| Klassen und Werte verwalten, Klassen umziehen, Titel abgleichen | Bedeutung ändern, bestehende Zuordnungen erhalten | Katalog und Experten › Übertragen |
| Duplikate und Struktur prüfen, Übergangseinträge bereinigen, Bereiche korrigieren oder leeren | Fehler suchen und ausgewählte Altlasten entfernen | Experten › Katalogpflege mit eigener Löschwarnung |
| Entwurf wählen, neu anlegen, kopieren, weiterarbeiten, wechseln oder schließen | Richtigen Arbeitsstand bestimmen | Entwürfe und Leiste des geöffneten Entwurfs |
| Bearbeitung abbrechen, Eingaben verwerfen, speichern und wechseln, Versionskonflikt | Lokale Eingaben schützen, abweichende Stände vergleichen | Direkt beim Verlassen oder Speichern |
| Prüfergebnis, Entwurf fortführen, Änderungen abstimmen, Übernahme bestätigen | Fehler finden, Konflikte lösen, geprüften Stand aktivieren | Entwurfsdetail und Vorschau |
| Entwurf verwerfen, veraltete Entwürfe aufräumen | Einzelne oder mehrere Entwürfe endgültig löschen | Entwürfe mit namentlicher Vorschau |
| Konfiguration ansehen, zwei Stände wählen und vergleichen, zurücksetzen | Unterschiede und Folgen einer Rückkehr prüfen | Versionen, Rückkehr nur soweit unterstützt |
| Sicherung, Vertrag exportieren, Datei einlesen, Titel übernehmen, Konflikte entscheiden | Umfang, Ziel und Ausnahmen bestimmen | Dateien und Übertragen, direkte Rohtextbearbeitung entfällt |
| Benachrichtigungen, Aufbewahrung, Erzeuger bearbeiten, Betriebswerte prüfen und zurücksetzen | Meldungen, Speicherdauer, Datenlieferung und Neustartwirkung ändern | Einstellungen und Experten › Betrieb |
| Schlüssel erneuern, einmalig sichern, ausblenden | Folgen für bisherige Zugriffe bestätigen | Geschützter Bereich „Zugänge“ |
| Vertrag auswählen, Nachweis anzeigen, Befehl bestätigen, Ablauf neu starten, Ergebnis abfragen | Ursache belegen oder bewussten Eingriff prüfen | Beim Vertrag verlinkt, Eingriffe in der Fehlersuche |

## 3. So bedienst du Prisma

### 3.1 Navigation und Grundrisse

[Abnahme je Ansicht](mockups/README.md#bedienung)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Mehr](mockups/bilder/mehr.webp) · [HTML](mockups/index.html#mehr)
- [Reihenfolge ändern](mockups/bilder/anordnung.webp) · [HTML](mockups/index.html#anordnung)

</details>


| Einstieg in Prisma | Darunter findest du |
| --- | --- |
| Übersicht | Jetzt, offene Punkte, Ereignisse |
| Verträge | Liste, Zustand, Verlauf, Einstellungen, Weckplanung |
| Quellen | Meine Quellen, Aktualität; Wertelisten ohne Titel im Expertenbereich |
| Mediathek (Neuentwurf #340) | Titel nach Art, offene Titel, Apps und Geräte, gemeinsame Pflege |
| Mailbox | Kalender |
| Tagesphase | Heute, Zeiten ändern, Jahresvorschau |
| Werkzeuge | Baupläne, Hilfen, Beispiele, Entwürfe |
| Änderungen | Entwürfe, Versionen, Dateien, Aufträge, Wartet auf dich, KI-Aktivierungen |
| Einstellungen | Wie geht es Prisma?, Einrichtung und Verbindungen, Meldungen, Aufbewahrung, Personen, Aussehen, Zugänge, Expertenbereich |

Werkzeuge sind seit [#346](https://github.com/Levtos/prisma/issues/346) ein eigener Bereich. Alte Adressen unter Einstellungen leiten weiter.

**Keine linke Leiste in Prisma** ([#357](https://github.com/Levtos/prisma/issues/357)). Die linke Leiste gehört allein zu Kaleido. Prisma direkt geöffnet zeigt nur sich selbst, auch am Handy ohne Menüknopf: dort bleiben Titel, Status, Hell/Dunkel und Suche. „Erscheinungsbild“ liegt unter Einstellungen. Die Bilder der Entwürfe zeigen die Leiste noch als Rahmen von Kaleido. Waagerechte Reiter zeigen die Bereiche. Was nicht hineinpasst, bleibt über „Mehr“ mit ausgeschriebenem Namen erreichbar. Der aktive Bereich ist immer sichtbar. Keine zweite Seitenleiste im Inhalt. Zurück führt zum Ausgangspunkt mit Auswahl, Suchtext, Filtern, Position und Tastaturfokus.

Die Grundrisse lesen sich spaltenweise von oben nach unten. Eckige Klammern markieren Aktionen. Am Desktop stehen links die Aufgabe und rechts die dazugehörigen Angaben. Am Tablet mit 768 px gilt die Reihenfolge der Handyspalte. Kurze Paare wie Zeit und Wert dürfen nebeneinanderstehen. Listen öffnen Details in der ganzen Breite. Bei genug Platz bleibt die Liste neben dem Detail. Keine Bedienung setzt Drehen oder eine Maus voraus. Die [Bilder und klickbaren Vorlagen](mockups/README.md) zeigen jede Breite.

Gestaltung nach [Kaleido UX-01](https://github.com/Levtos/kaleido/issues/8), [PR #9](https://github.com/Levtos/kaleido/pull/9) und den [fünf Referenzbildern](https://github.com/Levtos/kaleido/blob/main/docs/ux/README.md#visuelle-referenz). Eine Hauptüberschrift, ein kurzer Satz zur Aufgabe, eine hervorgehobene Hauptaktion, ruhige Gruppen mit feinen Linien. Glas nur in der Navigation. Systemschrift, einfarbige Symbole mit Text, gut sichtbarer Fokus, ausreichender Kontrast, reduzierte Bewegung. Poppy One und Graphit, System, Hell und Dunkel wie in Kaleido. Daneben legst du eigene Farbwelten an: Hintergrund, Flächen, Schrift, Akzent und Hinweise, je hell und dunkel, mit sofortiger Vorschau. Sie liegen in Prisma, welche gilt, wählst du je Gerät. Schlecht lesbare Farben erklärt die Seite, kaum erkennbare Schrift lässt sich nicht speichern ([#346](https://github.com/Levtos/prisma/issues/346)). Eigene Farben verändern keine fachliche Bedeutung.

**Logos und Personen · Entscheidung vom 19.12.2026.** Logos reichen aus. Maskottchen und Einhörner entfallen überall, auch als Modulbild, Seitenfigur, Platzhalter und in Dialogen, beim Laden und bei Fehlern. Die Personen an der Tagesleiste bleiben. Sie zeigen, wer wo ist (§ 7.2a). Links stehen ausschließlich Kaleido-Module und der Systemzugang. Die Prisma-Bereiche stehen oben (mit der Mediathek im Neuentwurf neun).

**Alle Dialoge** zeigen oben die Aufgabe und den betroffenen Namen, darunter Eingaben, Folgen und Fehler, am Ende „Abbrechen“ und die genaue Aktion. Am Handy bekommen lange Formulare die ganze verfügbare Fläche. Der Inhalt lässt sich senkrecht bewegen. Bildschirmtastatur und Fußleiste verdecken weder Eingabe noch Abschluss. Am Desktop bleibt der Hintergrund bis zum Schließen inaktiv. Tabulator bleibt im Dialog, Escape folgt demselben Abbruchweg wie Schließen. Danach steht der Fokus wieder am Auslöser. Tippflächen mindestens 44 × 44 px. Jede Hilfe funktioniert durch Tippen und Tastatur.

### 3.2 Wörter, Werte und Fehler

[Abnahme je Ansicht](mockups/README.md#zustände) · [Willkommen bei Prisma](mockups/bilder/leer.webp) · [HTML](mockups/index.html#leer)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Verbindung wird geprüft](mockups/bilder/laedt.webp) · [HTML](mockups/index.html#laedt)
- [Keine Verbindung](mockups/bilder/offline.webp) · [HTML](mockups/index.html#offline)
- [Du darfst nur nachsehen](mockups/bilder/gesperrt.webp) · [HTML](mockups/index.html#gesperrt)
- [Dieses Feld kann ich nicht anzeigen](mockups/bilder/feldfehler.webp) · [HTML](mockups/index.html#feldfehler)
- [Noch keine Messung](mockups/bilder/messung.webp) · [HTML](mockups/index.html#messung)
- [Dieser Vertrag ist ausgeschaltet](mockups/bilder/ausgeschaltet.webp) · [HTML](mockups/index.html#ausgeschaltet)
- [Diese Frage gibt es erst im Entwurf](mockups/bilder/entwurf-ohne.webp) · [HTML](mockups/index.html#entwurf-ohne)
- [Noch kein Kalender](mockups/bilder/leer-kalender.webp) · [HTML](mockups/index.html#leer-kalender)
- [Nichts gefunden](mockups/bilder/leer-suche.webp) · [HTML](mockups/index.html#leer-suche)
- [Die Uhrzeit fehlt](mockups/bilder/quelle-fehlt.webp) · [HTML](mockups/index.html#quelle-fehlt)
- [Letzten Vertrag entfernen?](mockups/bilder/letzter.webp) · [HTML](mockups/index.html#letzter)
- [Prisma speichert gerade](mockups/bilder/wartend.webp) · [HTML](mockups/index.html#wartend)

</details>


Beim ersten Gebrauch erklärt Prisma die Begriffe.

| Wort | Erklärung |
| --- | --- |
| Vertrag | Ein Vertrag beantwortet eine Frage wie „Ist das Fenster offen?“ |
| Quelle | Eine Quelle liefert dazu eine Angabe. |
| Vorlage | Die Vorlage erklärt die Regel. |
| Entwurf | Ein Entwurf ist dein Plan. Er gilt noch nicht. |

Für alle Texte gelten diese Regeln. Kurze Sätze in Du-Form, deutsche Auswahlwerte, Uhrzeiten in Ortszeit mit Datum bei Tageswechsel. Aus 1.284 Minuten wird „21:24 Uhr“. Einträge ohne Namen bekommen eine verständliche Beschreibung aus Art, Bereich und Herkunft. Bleiben zwei gleich, verlangt Prisma vor einer Änderung eine eindeutige Auswahl.

Keine Kennungen, internen Feldnamen, Rohdaten, Programmtexte oder JSON, auch unter „Mehr“, in der Suche, in Fehlermeldungen und im Expertenbereich. Geschützte Inhalte bleiben geschützt. Eine Meldung erklärt **in einem Satz**, was los ist und was du tun kannst. Sie bleibt am betroffenen Ort stehen. Bei mehreren Fehlern führt jeder Hinweis zu den zugehörigen Feldern.

| Situation | Was du siehst und tun kannst |
| --- | --- |
| Wird geladen oder erneut verbunden | „Ich prüfe die Verbindung.“ Den letzten bestätigten Stand mit Zeitpunkt kennzeichnen. |
| Bereit oder erfolgreich leer | „Alles bereit“ nur nach Bestätigung. „Noch keine Quellen“ bietet Hinzufügen, „Keine Treffer“ bietet Filter zurücksetzen. |
| Unbekannt oder noch nicht bestimmt | „Mir fehlt der Sonnenaufgang – prüfe die Sonnenzeiten.“ „Nein“, die Zahl Null und eine leere Liste sind eigene Ergebnisse. |
| Gilt hier nicht oder freiwillige Angabe fehlt | „Das brauchst du hier nicht“ oder „Du hast dazu nichts eingetragen“. Ein gesunder Vertrag bleibt gesund. |
| Eingeschränkt oder vorübergehend beibehalten | Betroffenen Teil nennen und, wenn bekannt, „Der letzte Wert gilt noch bis 10:15 Uhr“ zeigen. |
| Veraltet oder widersprüchlich | „Der Wert ist zu alt – prüfe die Quelle.“ Bei Widerspruch beide Angaben zeigen und die Entscheidung von Prisma erklären. Kein selbst gewählter Ersatz. |
| Quelle nicht erreichbar, Gerät offline oder Prisma ausgefallen | Ausfallort und letzten Stand trennen. „Prisma ist gerade nicht erreichbar – versuche es noch einmal.“ |
| Gesperrt oder nur lesbar | „Du darfst hier nur lesen – bitte jemanden mit Zugriff um die Änderung.“ Bei einer Schutzsperre den konkreten Grund und den nächsten erlaubten Schritt nennen. |
| Fehler oder Ausgang unklar | „Ich konnte den Verlauf nicht laden – versuche es erneut.“ Oder „Ich weiß noch nicht, ob es geklappt hat – prüfe den Auftrag.“ |

### 3.3 Bearbeiten und „Was ändert sich?“

[Abnahme je Ansicht](mockups/README.md#vorschau) · [Änderungen prüfen](mockups/bilder/pruefung.webp) · [HTML](mockups/index.html#pruefung)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Alles bleibt wie bisher](mockups/bilder/unveraendert.webp) · [HTML](mockups/index.html#unveraendert)
- [Was ändert sich?](mockups/bilder/unterschied.webp) · [HTML](mockups/index.html#unterschied)
- [Der Stand hat sich geändert](mockups/bilder/neuer-stand.webp) · [HTML](mockups/index.html#neuer-stand)
- [Fertig](mockups/bilder/ergebnis.webp) · [HTML](mockups/index.html#ergebnis)
- [Hat das Speichern geklappt?](mockups/bilder/antwort.webp) · [HTML](mockups/index.html#antwort)

</details>


**Ziel.** Du kannst vor jedem Speichern sagen, was danach anders ist und wann es gilt.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| Name · Gilt nach dem Speichern<br>Dusche neu verbunden<br>Tür neu verbunden<br>[Zurück] [Jetzt speichern] | Was ändert sich?<br>Dusche → Duschen erkannt<br>Tür → Tür geöffnet | Gilt nach dem Speichern<br>Folgen für das Wecken<br>[Zurück] [Jetzt speichern] |

1. „Bearbeiten“ öffnet den gespeicherten Stand. Daneben steht je nach Vorgang „Gilt nach dem Speichern“, „Bleibt erst im Entwurf“ oder „Gilt nach dem nächsten Neustart“. Öffnen erzeugt keinen Entwurf. Eine Sofortaktion nennt ihre Folge vor dem Auslösen.
2. „Prüfen“ zeigt **nur Unterschiede**. Neue und entfernte Zuordnungen einzeln benennen, Änderungen als „Vorher 10 Minuten → jetzt 15 Minuten“. Bei Listen zählt der Inhalt, bei Regeln auch eine wirksame Änderung der Reihenfolge. Unveränderte Einträge bleiben weg. Betroffene Verträge und Warnungen stehen getrennt darunter. Bei keiner Änderung steht „Alles bleibt wie bisher“, ohne Speicheraktion.
3. „Zurück“ behält die Eingaben. „Bearbeitung abbrechen“ verwirft nach Rückfrage nur diese Bearbeitung. Beim Verlassen des Formulars gilt derselbe Schutz für Zurück, Schließen, Tippen außerhalb und Wechsel des Bereichs. Vor dem Neuladen bei möglichen Verlusten warnen. Nach einem Neustart begonnene Arbeit zur Prüfung erhalten, ohne sie ungefragt zu übernehmen. Ein gespeicherter Entwurf bleibt bestehen.
4. „Jetzt speichern“, „Im Entwurf speichern“ und „Jetzt übernehmen“ sind getrennte Entscheidungen. Löschen, Verlust von Verlauf, neu beginnende Abläufe und verworfene Fristen brauchen eine sichtbare Folge und bewusste Bestätigung. Der sichere Ausweg hat zuerst den Fokus. Während der Ausführung ist ein zweites Auslösen gesperrt.
5. Ändert sich eine Eingabe oder der betroffene gespeicherte Stand, verfällt die Bestätigung. „Der Wert hat sich inzwischen geändert – vergleiche beide Angaben.“ Eigene Eingabe erhalten, Unterschiede neu prüfen. Eine bloße neue Messung entwertet keine unabhängige Änderung.
6. Erst das bestätigte Ergebnis zählt. Bei Unterbrechung denselben Vorgang nachsehen, auch nach Rückkehr oder Neustart. Keine automatische Wiederholung. Eine abgebrochene Vorschau hat keine Wirkung. Eine bereits laufende Arbeit kann beim Schließen weiterlaufen.

**Abnahme.** Zwei neue Verknüpfungen in einer langen Liste ergeben genau zwei verständliche Zeilen. Eine entfernte Zuordnung erscheint als entfernt. Zwei vertauschte Regeln nennen die neue Reihenfolge. Eine leere Differenz löst keine Warnung über verlorene Verträge aus. Ist eine Folge unvollständig, bleibt die Übernahme gesperrt und „Erneut prüfen“ erreichbar.

## 4. Übersicht

[Abnahme je Ansicht](mockups/README.md#übersicht) · [Übersicht](mockups/bilder/uebersicht.webp) · [HTML](mockups/index.html#uebersicht)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Warum fehlt der Weckplan?](mockups/bilder/grund.webp) · [HTML](mockups/index.html#grund)
- [Welche Quelle meinst du?](mockups/bilder/quelle-wahl.webp) · [HTML](mockups/index.html#quelle-wahl)
- [Alle Ereignisse](mockups/bilder/ereignisse.webp) · [HTML](mockups/index.html#ereignisse)

</details>


**Ziel.** „Was ist gerade los?“ Du erkennst zuerst, ob du etwas tun musst.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| Prisma · Stand 08:10 Uhr<br>Ein Kalender fehlt<br>[Kalender prüfen]<br>Jetzt · Morgen<br>[Vertrag suchen]<br>Letzte Ereignisse | Offene Punkte nach Ursache<br>[Kalender prüfen] [Angaben ergänzen]<br>[Neuer Vertrag] [Dateien] | Jetzt · Tagesphase · nächster Wechsel<br>Letzte Ereignisse [Alle ansehen]<br>[Aufträge] |

Ein Problem mit mehreren Folgen erscheint einmal mit den betroffenen Verträgen. Störung, unvollständige Einstellung und noch offene Zuordnung bleiben getrennt. „Warum?“ öffnet die Kette bis zur belegten Ursache. „Prüfen“ führt zur genauen Stelle oder, bei mehreren Treffern, zu deren Auswahl. Ereignisse nennen Zeitpunkt, Handlung und Ausgang. Der sichtbare Zeitraum steht dabei.

**Abnahme.** Bei fünf betroffenen Verträgen und einer fehlenden Kalenderquelle führt ein Tipp zu dieser Quelle. Ohne Nachweis wird keine Ursache behauptet. Ein leerer Erststart bietet Einrichtung oder den ersten Vertrag an. Ein Wechsel zurück aus dem Hintergrund zeigt bis zum Abgleich „Verbindung wird geprüft“, keinen erfundenen Systemausfall.

## 5. Verträge

### 5.1 Meine Verträge

[Abnahme je Ansicht](mockups/README.md#verträge) · [Verträge](mockups/bilder/vertraege.webp) · [HTML](mockups/index.html#vertraege)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Verträge filtern](mockups/bilder/filter.webp) · [HTML](mockups/index.html#filter)
- [Neuer Vertrag](mockups/bilder/neu.webp) · [HTML](mockups/index.html#neu)
- [Ohne Gerät beginnen](mockups/bilder/ohne.webp) · [HTML](mockups/index.html#ohne)
- [Was soll ich prüfen?](mockups/bilder/eingang.webp) · [HTML](mockups/index.html#eingang)
- [Neuen Vertrag prüfen](mockups/bilder/neu-pruefen.webp) · [HTML](mockups/index.html#neu-pruefen)

</details>


**Aufbau.** Die Frage steht vorn. Die Antwort steht auf dem Handy darunter, der Vertragsname bleibt klein. Am Desktop zeigt die Auswahl daneben die Antwort mit Herkunft und „Öffnen“. Ein Tipp auf die Zeile öffnet das Detail. Die Übersicht beginnt mit einem konkreten Satz über den Handlungsbedarf. Die bisherige Reihenfolge von Zählern und Verwaltungstabellen ist keine Vorlage.

**Ziel.** Du findest die Frage, die dich interessiert, oder legst eine neue an.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| [Suchen] [Filter] [Neu]<br>Schlaf und Wecken · 2 Treffer<br>Schlafablauf · Wach<br>Stand und Grund [Öffnen] | Suche · Kategorie · Bereich · Zustand<br>Treffer mit Name, Wert, Stand und Quelle | Gewählter Vertrag<br>[Zustand] [Verlauf] [Einstellungen] |

Suche nach lesbarem Namen, Vorlage, Quelle oder Bereich. Zeige den Treffergrund und auf Wunsch Gruppierung, Ein/Aus und weitere Filter. Lange Namen umbrechen. „Neu“ fragt „Woher kommt der Wert?“ und bietet Gerät, vorhandene Quelle oder Vorlage ohne Gerät. Nur passende Eingänge anbieten. Pflicht und freiwillige Angaben erklären. Fehlende Voraussetzungen führen zum passenden Schritt. Vor Abschluss gilt § 3.3.

**Abnahme.** Ein Treffer über eine Quelle erklärt, warum er erscheint. Zurück hält die gefilterte Liste. Ein Vertrag ohne Gerät lässt sich mit passenden Eingängen vorbereiten und ohne Restentwurf abbrechen. Fehlende Werte erscheinen weder als „Aus“ noch als leere Trefferliste.

### 5.2 Vertragsdetail · Zustand und Verlauf

[Abnahme je Ansicht](mockups/README.md#zustand-und-verlauf) · [Vertragsdetail · Zustand](mockups/bilder/vertrag.webp) · [HTML](mockups/index.html#vertrag)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Warum ist ein Fenster offen?](mockups/bilder/fenstergrund.webp) · [HTML](mockups/index.html#fenstergrund)
- [Wer nutzt das?](mockups/bilder/nutzer.webp) · [HTML](mockups/index.html#nutzer)
- [Ist jemand zu Hause?](mockups/bilder/anwesenheit.webp) · [HTML](mockups/index.html#anwesenheit)
- [Ist die Wohnungstür zu?](mockups/bilder/tuer.webp) · [HTML](mockups/index.html#tuer)
- [Wie warm ist es im Bad?](mockups/bilder/waerme.webp) · [HTML](mockups/index.html#waerme)
- [Fenster · Verlauf](mockups/bilder/verlauf.webp) · [HTML](mockups/index.html#verlauf)
- [Wechsel als Liste](mockups/bilder/wechsel.webp) · [HTML](mockups/index.html#wechsel)
- [Schlafablauf · Zustand](mockups/bilder/schlaf.webp) · [HTML](mockups/index.html#schlaf)
- [Schlafablauf · Verlauf](mockups/bilder/schlafverlauf.webp) · [HTML](mockups/index.html#schlafverlauf)
- [Vor dem Schlafen](mockups/bilder/vorschlaf.webp) · [HTML](mockups/index.html#vorschlaf)
- [Zeit verlängern?](mockups/bilder/frist.webp) · [HTML](mockups/index.html#frist)

</details>


**Ziel.** Du verstehst, was gerade gilt, seit wann und warum es sich geändert hat.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| [Zurück] Schlafablauf<br>[Zustand] [Verlauf] [Einstellungen]<br>Du bist wach · seit 07:10 Uhr<br>[Warum?] [Quelle ansehen] | **Zustand** · Wert, seit wann, Stand, gültig bis<br>Verlässlichkeit · [Warum?] | Auslöser und benutzte Angaben<br>[Quelle ansehen] [Wer nutzt das?] |
| **Verlauf** · [24 Stunden] [7 Tage]<br>Zustand · nächstes Wecken<br>[07:10 Uhr] [Weitere Werte] | **Verlauf** · Zeitraum und Zeitachse<br>[Als Liste] [Weitere Werte] | Gewählter Wechsel<br>Vorher, danach, Uhrzeit und Grund |

„Zustand“ trennt Wert, Alter der letzten Meldung, Beginn des Zustands, Verlässlichkeit und Anwendbarkeit. „Warum?“ nennt den maßgeblichen Auslöser, die Regel und die verwendeten Quellen. Bei unbekannter Herkunft bleibt der Auslöser offen. Direkte und indirekte Nutzer sind anklickbar. Eigene Ausgaben zählen nicht als weitere Nutzer. Ausgeschaltet, nur im Entwurf und noch ohne Messung sind drei verschiedene Fälle.

„Verlauf“ beginnt mit der Antwort des Vertrags. Beim Schlafablauf sind das **Zustand und nächstes Wecken zum damaligen Zeitpunkt**, bei Öffnungen der Öffnungszustand, bei Tagesphase Haupt- und Detailphase, bei einem Messwert die Größe mit Einheit. Weitere Angaben nur über „Weitere Werte“. „Nur Kernwerte“ stellt die kurze Ansicht wieder her. Ein Zeitraum gilt für alle Reihen. Wechsel lassen sich antippen, mit der Tastatur auswählen und als Liste lesen. Lücken bleiben sichtbar. Fehlende Gründe werden als „Grund nicht aufgezeichnet“ ausgewiesen.

**Beispiel für einen laufenden Timer.** Beim Vor-Schlaf siehst du „Noch 12 Minuten“. Eine bestätigte Verlängerung zeigt wieder 45 Minuten. Der ursprüngliche Beginn bleibt stehen. Nach einem Neustart zeigt Prisma die tatsächlich verbleibende Zeit. Es beginnt keine neue Frist allein durch das Öffnen der Seite. Sind Beginn oder Ende unbekannt, erscheint keine erfundene Restzeit.

**Abnahme.** Auch bei zwanzig verfügbaren Angaben starten beim Schlafablauf genau zwei Reihen. Ein Wechsel nennt Zeit und belegten Grund. Eine Messlücke ergibt weder eine durchgezogene Linie noch „Aus“. Eine fehlende freiwillige Angabe löst keine Störmeldung für den ganzen Vertrag aus.

### 5.3 Vertragsdetail · Einstellungen

[Abnahme je Ansicht](mockups/README.md#vertrag-ändern) · [Vertrag · Einstellungen](mockups/bilder/vertrag-anpassen.webp) · [HTML](mockups/index.html#vertrag-anpassen)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Wo bist du zu Hause?](mockups/bilder/grenzen.webp) · [HTML](mockups/index.html#grenzen)
- [Mehr für „Fenster“](mockups/bilder/mehr-vertrag.webp) · [HTML](mockups/index.html#mehr-vertrag)
- [Kennung ändern](mockups/bilder/kennung.webp) · [HTML](mockups/index.html#kennung)
- [Rufnamen prüfen](mockups/bilder/rufname.webp) · [HTML](mockups/index.html#rufname)
- [Fenster ausschalten](mockups/bilder/aus.webp) · [HTML](mockups/index.html#aus)
- [Fenster entfernen](mockups/bilder/entfernen.webp) · [HTML](mockups/index.html#entfernen)

</details>


**Ziel.** Du findest den Wert dort, wo du seine Wirkung siehst.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| Was soll gelten?<br>Grenze · Wert mit Einheit<br>[Ändern] [Standard]<br>[Woher kommt der Wert?]<br>[Regel ansehen] | Einstellungen mit Zweck, Wert, Einheit, zulässigem Bereich und Standard<br>[Prüfen] | Herkunft · Vorlage und Version<br>[Regel ansehen] [Wer nutzt das?]<br>[Mehr] |

Name, Beschreibung, Bereich und Kategorie direkt ändern. Bei jeder Regel zeigen, ob sie nur hier oder für mehrere Verträge gilt. Verknüpfungen, Schwellen, Fristen, Kontaktmeldungen und erneute Abfragen haben einen direkten Bearbeitungsweg. Beispiele sind „Ab welcher Leistung gilt etwas als an?“ und „Wie lange darf eine Meldung fehlen?“. Bei festen Regeln den Grund und die zuständige Vorlage zeigen. „Mehr“ enthält Umbenennen, Ausschalten, Entfernen und Export, soweit erlaubt.

**Abnahme.** Eine innere Grenze von 1.000 m bei äußerer Grenze 150 m markiert beide Felder mit „Die innere Grenze ist größer als 150 m – wähle höchstens 150 m.“ Abbruch erhält frühere Änderungen außerhalb des Formulars. Der Vorlagenlink öffnet genau die verwendete Fassung. Eine gemeinsame Änderung nennt vorab alle betroffenen Verträge.

**Geschützter Rufname nach [#250](https://github.com/Levtos/prisma/issues/250).** „Kennung ändern“ ist eine eigene Aufgabe unter „Mehr“. Die Erklärung spricht vom Rufnamen für andere Programme. Normales Umbenennen löst sie nie aus. Nur lesbare Namen zeigen. Ist ein Rufname belegt, muss der Hinweis zum Feld führen. Vor Bestätigung alle betroffenen Verweise zeigen. Derselbe Vertrag, seine bisherigen Namen, der Verlauf und die bisherigen Zugriffe bleiben erhalten. Es entsteht keine zweite Antwort.

### 5.4 Schlafablauf · Weckplanung

[Abnahme je Ansicht](mockups/README.md#weckplanung) · [Weckplanung](mockups/bilder/weckplan.webp) · [HTML](mockups/index.html#weckplan)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Weckplanung bearbeiten](mockups/bilder/regeln.webp) · [HTML](mockups/index.html#regeln)
- [Welche Regel gilt zuerst?](mockups/bilder/regelwechsel.webp) · [HTML](mockups/index.html#regelwechsel)
- [Welche Regel zählt jetzt?](mockups/bilder/reihenfolge.webp) · [HTML](mockups/index.html#reihenfolge)
- [Nur für einen Tag](mockups/bilder/ausnahme.webp) · [HTML](mockups/index.html#ausnahme)
- [Zeit für morgen prüfen](mockups/bilder/handzeit.webp) · [HTML](mockups/index.html#handzeit)
- [Wecksignale importieren](mockups/bilder/signale.webp) · [HTML](mockups/index.html#signale)
- [Diese Datei passt nicht](mockups/bilder/falsch.webp) · [HTML](mockups/index.html#falsch)
- [Wecksignale verbinden](mockups/bilder/zuordnen.webp) · [HTML](mockups/index.html#zuordnen)

</details>


**Ziel.** Du findest die Weckzeit, ihre Regel und die Signale, die zeigen, dass du wach bist.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| Nächstes Wecken · [Warum?]<br>[Weckplanung bearbeiten]<br>[Wecksignale importieren]<br>Signale · An oder Aus<br>[Prüfen] | Zeiten, Tagesarten, Regeln und Reihenfolge<br>Mindestschlaf · Vor-Schlaf · Ausnahmen<br>[Kalender ansehen] | Woran erkenne ich, dass du wach bist?<br>Signale und Zuordnungen<br>[Wecksignale importieren] |

Die Schaltfläche „Wecksignale importieren“ steht neben „Weckplanung bearbeiten“, auf dem Handy direkt darunter. „Wähle die Datei für deine Dusche und deine Tür.“ Erst jetzt öffnet sich die Dateiauswahl. Prüfe nur die erlaubten Zuordnungen zu aktiven, passenden Signalen. Verknüpfen und Einschalten bleiben getrennt. Ein ungeeignetes Signal erklärt „Diese Zuordnung passt nicht – wähle die Datei für deine Wecksignale.“ Andere Eingaben bleiben erhalten.

Die Weckplanung zeigt gespeicherte Zeiten, Profile, Regeln, Kalenderhinweise und freie Zeiträume. Die erste passende eingeschaltete Regel zählt. Beim Verschieben ist sichtbar, welche Regel danach greift. Eine Ausnahme nennt genau ein Datum und zeigt „Nicht wecken“, eine von Hand gewählte Zeit oder die Rückkehr zur Regel. Die Tagesart kommt aus § 7.1.

Die automatische Untergrenze im [Somnus-Zielbild](https://github.com/Levtos/somnus/pull/1) ist der Beginn des Frühmorgens am Weckdatum. Ein automatischer Vor-Schlaf darf nur **bis zum Ende** des Frühmorgens beginnen. Der Endzeitpunkt selbst zählt nicht mehr. Fehlt die Phase, startet kein neuer automatischer Vor-Schlaf. Nur eine von Prisma bestätigte Weckgrenze mit Grund anzeigen. Die Oberfläche setzt keine feste Ersatzzeit. Ein laufender Zustand bleibt bei einer fehlenden Phase sichtbar. Die Tasten bleiben bedienbar.

**Abnahme.** Der Import ist als beschrifteter Knopf bei der Weckplanung erreichbar. Über der Überschrift steht kein Dateifeld. Abbruch verändert nichts. Bei zwei neuen Signalen nennt die Vorschau genau diese beiden. Die Schalter bleiben unverändert. Eine von Hand gesetzte Weckzeit um 03:00 Uhr bleibt von Frühmorgen und Mindestschlaf unberührt. Ein bestätigter Weckwunsch ist kein Beleg dafür, dass tatsächlich geweckt wurde.

## 6. Quellen

### 6.1 Meine Quellen und Aktualität

[Abnahme je Ansicht](mockups/README.md#quellen) · [Meine Quellen](mockups/bilder/quellen.webp) · [HTML](mockups/index.html#quellen)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Fenster in der Küche](mockups/bilder/quelle.webp) · [HTML](mockups/index.html#quelle)
- [Quelle hinzufügen](mockups/bilder/hinzu.webp) · [HTML](mockups/index.html#hinzu)
- [Gerät suchen](mockups/bilder/geraet.webp) · [HTML](mockups/index.html#geraet)
- [Von Hand eintragen](mockups/bilder/angabe.webp) · [HTML](mockups/index.html#angabe)
- [Ohne Ende verwenden?](mockups/bilder/dauerhaft.webp) · [HTML](mockups/index.html#dauerhaft)
- [Angabe zurücknehmen?](mockups/bilder/zurueck.webp) · [HTML](mockups/index.html#zurueck)
- [Andere Art verwenden](mockups/bilder/umziehen.webp) · [HTML](mockups/index.html#umziehen)
- [Verknüpfung](mockups/bilder/verknuepfung.webp) · [HTML](mockups/index.html#verknuepfung)
- [Benötigte Quellen](mockups/bilder/abhaengig.webp) · [HTML](mockups/index.html#abhaengig)
- [Quelle bearbeiten](mockups/bilder/pflege.webp) · [HTML](mockups/index.html#pflege)
- [Verbindung entfernen?](mockups/bilder/trennen.webp) · [HTML](mockups/index.html#trennen)
- [Aktualität](mockups/bilder/aktualitaet.webp) · [HTML](mockups/index.html#aktualitaet)
- [Art bestätigen](mockups/bilder/typ.webp) · [HTML](mockups/index.html#typ)
- [Gemeinsame Frist](mockups/bilder/frist-regel.webp) · [HTML](mockups/index.html#frist-regel)
- [Nur in der Küche](mockups/bilder/einzeln.webp) · [HTML](mockups/index.html#einzeln)
- [Gleiche Regeln verbinden](mockups/bilder/buendeln.webp) · [HTML](mockups/index.html#buendeln)

</details>


**Ziel.** Du siehst, woher eine Angabe kommt, wie lange sie gilt und wer sie braucht.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| [Suchen] [Hinzufügen]<br>[Meine Quellen] [Aktualität] [Kataloge]<br>Quelle öffnen · letzter Wert<br>[Verbindung prüfen] [Ändern] | Quellen nach Art, Bereich und Zustand<br>Filter „Typ noch offen“<br>[Hinzufügen] | Wert · letzte Meldung · gültig bis<br>Verknüpfungen · benötigte Quellen · betroffene Verträge |
| **Aktualität** · Art wählen<br>Gemeinsame Regel · eigene Ausnahme<br>[Quellen ansehen] [Prüfen] | Typen mit Anzahl und Abweichungen | Meldedauer · Erreichbarkeit · erneute Abfrage<br>[Nur hier ändern] [Für alle ändern] |

- Hinzufügen führt über Gerät, Kalender, eigene Angabe oder eine Quelle ohne Gerät. Bei einer Handangabe Beginn, Ende und Einheit erläutern. „Bis ich die Angabe ändere“ gesondert bestätigen. Eine künftige oder abgelaufene Angabe gilt jetzt nicht. Zurücknehmen zeigt, was danach bekannt bleibt.
- „Verbindung ändern“ ersetzt bei passender Art die Herkunft. „Andere Art verwenden“ führt über neue Quelle, Einheit, passende Umwandlung und Auswahl der umzustellenden Verträge. Den bisherigen Weg bis zur Bestätigung erhalten. Pflichtverbindungen und indirekte Folgen zeigen.
- „Aktualität“ erklärt den Unterschied zwischen letzter Meldung und Erreichbarkeit. Gleichartige Regeln lassen sich bündeln. Eigene Ausnahmen sichtbar behalten. Bei erneuter Abfrage Auslöser, Versuche, Wartezeiten, Ende und frühesten nächsten Versuch erklären. Eine Anfrage macht einen alten Wert nicht frisch.

**Abnahme.** Jeder Typ öffnet genau seine Quellen oder „Bisher keine Quelle“. Ein ungeklärter Typ wird nicht still zugeordnet. Wechselst du von einer gemeinsamen Regel zu einer Ausnahme, ändert sich nur diese Quelle. Der Weg Vertrag → Quelle → Verknüpfung → Vertrag erhält die Auswahl. Eine ungültige Umstellung lässt den alten Weg bestehen.

### 6.2 Kataloge und Wertelisten

**Neuentwurf #340 – zur Bildfreigabe:** [Mediathek](mockups/mediathek-und-werkzeuge/README.md#bild--und-klickregister) · [Klickmodell](mockups/mediathek-und-werkzeuge/index.html#mediathek). Die flache Liste und Einzelfeldpflege unten sind der frühere Entwurf, nicht mehr Ziel für die Alltagspflege nach Freigabe. Lichtwahl, Lautstärke, Dämpfen, Soundmodus und Spielart, Geräte-/App-Vorgaben und sichtbare Vererbung richten sich nach #340 und dem letzten Beschluss in #259. Technische Wertelisten bleiben im Expertenbereich.

[Abnahme je Ansicht](mockups/README.md#kataloge) · [Kataloge](mockups/bilder/katalog.webp) · [HTML](mockups/index.html#katalog)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Wolkengarten](mockups/bilder/eintrag.webp) · [HTML](mockups/index.html#eintrag)
- [Haupteintrag wählen](mockups/bilder/variante.webp) · [HTML](mockups/index.html#variante)
- [Gemeinsam ändern](mockups/bilder/gruppe.webp) · [HTML](mockups/index.html#gruppe)
- [Zwei Einträge ändern](mockups/bilder/beispiel-auswahl.webp) · [HTML](mockups/index.html#beispiel-auswahl)
- [Wertelisten](mockups/bilder/werte.webp) · [HTML](mockups/index.html#werte)
- [Klassen verwalten](mockups/bilder/klassen.webp) · [HTML](mockups/index.html#klassen)
- [Katalog · Änderungen](mockups/bilder/katalogstand.webp) · [HTML](mockups/index.html#katalogstand)

</details>


**Ziel.** Du findest einen Eintrag und erkennst, welche Zuordnung tatsächlich gilt.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| [Katalog wählen] [Suchen]<br>Offen · Klasse · Trefferzahl<br>[Eintrag ansehen]<br>[Zuordnen] [Als geprüft markieren] | Einträge, Filter und Auswahl<br>[Gemeinsam ändern] [Weitere Filter] | Rolle · gehört zu · gespeicherte Klasse<br>Wirksame Klasse und Grund · Prüfstand<br>[Änderungen] [Klassen] |

„Haupteintrag“ erklärt die bisherige Rolle „Master“. Varianten können dessen Klasse erben. „Keine Zuordnung“, eigener Wert, geerbter Wert, Katalogstandard und unbekanntes Ergebnis bleiben unterscheidbar. Bei gleichen Namen helfen Herkunft und erste oder letzte Sichtung. Rollenwahl, Zugehörigkeit, Klasse und Prüfabschluss sind getrennt. „Überspringen“ lässt die Entscheidung offen. „Eigenständig lassen“ löst keine Gruppierung aus.

Die Suche zeigt passende Haupteinträge und deren Herkunft, bei Bedarf auch das zugehörige Studio. Ein vorhandener Haupteintrag kann bleiben. Beim Wechsel die gesamte betroffene Gruppe samt Klassenfolge zeigen. Reine Einzeltitel brauchen keine Gruppe. Wertelisten nennen direkte Verknüpfungen, verwendende Vorlagen, indirekte Verträge und Versionen. Eine neue Fassung stellt erst ausdrücklich ausgewählte Nutzer um.

**Abnahme.** Ein offener Eintrag mit wirksamem Standard bleibt als offen erkennbar. Derselbe Haupteintrag erzeugt keine Änderung. Nach Löschen, Seitenwechsel, Filtern oder Aktualisierung enthält die Vorschau exakt die noch gültige, sichtbare Auswahl. Abbruch schützt die bisherige Gruppe. Unzulässige Sammelaktionen erklären den Grund.

## 7. Kalender und Tagesphase

### 7.1 Mailbox › Kalender

[Abnahme je Ansicht](mockups/README.md#mailbox) · [Mailbox · Kalender](mockups/bilder/kalender.webp) · [HTML](mockups/index.html#kalender)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Hauptkalender](mockups/bilder/kalenderquelle.webp) · [HTML](mockups/index.html#kalenderquelle)
- [Tag wählen](mockups/bilder/kalendertag.webp) · [HTML](mockups/index.html#kalendertag)
- [Reicht der Kalender?](mockups/bilder/kalenderstatus.webp) · [HTML](mockups/index.html#kalenderstatus)
- [Wörter für „Urlaub“](mockups/bilder/urlaub.webp) · [HTML](mockups/index.html#urlaub)
- [Wörter für „Krank“](mockups/bilder/krank.webp) · [HTML](mockups/index.html#krank)
- [Wörter für „Abwesend“](mockups/bilder/abwesend.webp) · [HTML](mockups/index.html#abwesend)
- [Letztes Wort entfernen?](mockups/bilder/wort-loeschen.webp) · [HTML](mockups/index.html#wort-loeschen)
- [Wohin gehört „Auszeit“?](mockups/bilder/altwort.webp) · [HTML](mockups/index.html#altwort)

</details>


**Ziel.** Du kannst prüfen, ob der Kalender für einen bestimmten Tag reicht und wie Prisma diesen Tag erkennt.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| [Tag wählen] · Tagesart [Warum?]<br>Kalender · zuletzt gelesen · gültig bis<br>[Quelle bearbeiten]<br>[Urlaub] [Krank] [Abwesend]<br>[Wort hinzufügen] | Kalender mit allen Zuordnungen<br>Abruf, abgedeckte Tage, Lücken und Gültigkeit<br>[Quelle bearbeiten] | Gewählter Tag und Gründe<br>Drei Suchlisten mit Beispiel<br>[Ändern] [Entfernen] [Prüfen] |

**Kalender prüfen.** Jede aktive Zuordnung erscheint, auch mehrere derselben Quelle und solche ohne bisherigen Abruf. Persönliche ganztägige Termine stammen aus dem Hauptkalender über MBO. Gesetzliche Feiertage kommen aus dem lokalen Feiertagskalender. „Quelle bearbeiten“ öffnet die konkrete Verbindung mit Rückblick, Vorschauzeitraum, Abrufabstand, Gültigkeit und gegebenenfalls Feiertagsprüfung. Reichweite der Prüfung und erlaubte Lücke getrennt erklären. Eine spätere Lücke sagt allein nichts über heute aus. Für den gewählten Tag zeigt Prisma gesondert, ob die Angaben reichen.

**Tage erkennen.** 1.2.0 führt Urlaub und Krankheit zusammen. Das [abgestimmte Ziel für Somnus](https://github.com/Levtos/somnus/pull/1#issuecomment-7858194847) unterscheidet je Datum Arbeitstag, Wochenende, Feiertag, Urlaub, Krank und Abwesend. Prisma erklärt alle Treffer und welche Regel gilt. „Werktag“ und persönlicher Arbeitstag sind nicht dasselbe. Kein zweiter Satz Suchlisten in Weckplanung oder Kaleido.

- „Schreibe ein Wort, das im Namen eines ganztägigen Termins vorkommt.“ Für Urlaub, Krank und Abwesend je eine Liste mit Hinzufügen, Ändern und Entfernen. Vorgaben für die ersten beiden Listen sind „enthält Urlaub“ und „enthält Krank“. Für „Abwesend“ wählst du selbst ein Wort. „Ein Stern steht für beliebigen Text.“ Großschreibung und Leerraum am Rand ergeben keine doppelten Einträge. Keine leeren Einzelzeilen. Beim Leeren einer Liste vorab erklären, welche Erkennung entfällt.
- Nur ganztägige Treffer zählen, bei mehreren Tagen bis vor das ausgeschlossene Enddatum. Ein passender Eintrag genügt. Eigene bisherige Muster erhalten, zweifelhafte Zuordnungen sichtbar lassen (§ 13). Kalendertermine werden hier weder verändert noch in Fehlermeldungen wiedergegeben.
- „Abwesend“ verhindert automatisches Wecken und automatischen Vor-Schlaf, auch bei gleichzeitigem Urlaub oder fehlender Anwesenheitsmeldung. Die Erkennung der tatsächlichen Anwesenheit schützt zusätzlich. Eine [ausdrücklich gesetzte Handzeit](https://github.com/Levtos/somnus/pull/1#issuecomment-7858354084) hat auch bei „Abwesend“ Vorrang im Plan. Geweckt wird nur zu Hause aus dem Schlaf.
- „Keine Termine“ setzt einen erfolgreichen Abruf für den gewählten Zeitraum voraus. Bei Fehler bleibt nur der passende letzte vollständige Stand bis zur bisherigen Frist verwendbar. Danach oder außerhalb der Abdeckung ist die betroffene Aussage unbekannt. „Ich kann den Tag nicht prüfen – sieh dir die Kalenderquelle an.“

**Abnahme.** Ohne Kalender erscheint „Kalender hinzufügen“. Bei fehlendem Status steht „Noch nicht bekannt“. Ein leerer Abruf, ein Fehler mit noch gültigem Stand und ein abgelaufener Stand sind unterscheidbar. Ein ganztägiger Eintrag für zwei Tage gilt an genau diesen Tagen, ein einstündiger gleicher Bezeichnung an keinem. Beim Entfernen der letzten Urlaubsregel bleiben Krank, Wochenende und Feiertage unberührt.

### 7.2 Tagesphase · Heute und Zeiten ändern

[Abnahme je Ansicht](mockups/README.md#tagesphase) · [Tagesphase · Heute](mockups/bilder/tagesphase.webp) · [HTML](mockups/index.html#tagesphase)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Alle 12 Phasen](mockups/bilder/phasen.webp) · [HTML](mockups/index.html#phasen)
- [Warum diese Zeiten?](mockups/bilder/sonne.webp) · [HTML](mockups/index.html#sonne)
- [Welche Tageszeit ist gerade?](mockups/bilder/unbekannt.webp) · [HTML](mockups/index.html#unbekannt)
- [Wer ist gerade da?](mockups/bilder/viele.webp) · [HTML](mockups/index.html#viele)
- [Heute in Somnus](mockups/bilder/somnus.webp) · [HTML](mockups/index.html#somnus)
- [Zeiten ändern](mockups/bilder/zeiten.webp) · [HTML](mockups/index.html#zeiten)
- [Alle Zeiten zurücksetzen?](mockups/bilder/standard.webp) · [HTML](mockups/index.html#standard)

</details>


**Ziel.** Du verstehst, warum eine Phase heute zu dieser Zeit beginnt, und kannst die Verteilung selbst ändern.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| Jetzt · Tag · Nachmittag<br>Seit … · danach …<br>[Warum?] [Tag wählen]<br>[Zeiten ändern] [Jahresvorschau] | Heute vom Frühmorgen bis zum nächsten Frühmorgen<br>Alle Wechsel in Ortszeit | Sonnenaufgang und Sonnenuntergang<br>Was bestimmt die Zeiten?<br>[Zeiten ändern] |
| [Sommer] [Übergang] [Winter]<br>Von Sonnenaufgang bis Sonnenuntergang<br>Phase · Teile · Anteil<br>[Jahr prüfen] [Standard wiederherstellen] | Form wählen · beide Abschnitte<br>Teile je Phase mit Standardwert | Anteile und Dauer am gewählten Tag<br>Feste Startpunkte · [Jahr prüfen] |

Die [Freigabe M9.2](https://github.com/Levtos/prisma/issues/266#issuecomment-7740721768) ersetzt die alten Jahreskurven, getrennte Arbeits- und Freizeitprofile und das Brückenmodell. Zu jedem bekannten Zeitpunkt gilt genau eine Hauptphase und eine zugehörige Detailphase. „Frühe Nacht“ gehört zum Abend. Es gibt keine „späte Nacht“.

| Hauptphase | Detailphasen in zeitlicher Reihenfolge |
| --- | --- |
| Morgen | Frühmorgen · Morgen · Spätmorgen |
| Tag | Vormittag · Mittag · Nachmittag · später Nachmittag |
| Abend | früher Abend · Abend · Spätabend · frühe Nacht |
| Nacht | Nacht |

„Warum?“ zeigt die nötigen Sonnenzeiten von gestern, heute und morgen aus Sun2. „Im Sommer beginnt der Frühmorgen mit dem Sonnenaufgang. Im Winter ist der Morgen dann schon vorbei.“ Die Übergangsform gilt für Frühling und Herbst. Wie hoch die Sonne im Jahreslauf steht, bestimmt die gleitende Mischung. Unter „Warum?“ ist die Sonnendeklination als Grundlage erklärt. Bei den reinen Formen gelten die folgenden festen Starts.

| Form | Bei Sonnenaufgang beginnt | Bei Sonnenuntergang beginnt |
| --- | --- | --- |
| Sommer | Frühmorgen | Spätabend |
| Übergang | Morgen | Abend |
| Winter | Vormittag | später Nachmittag |

**Verteilen.** „Du verteilst Zeit in Teilen. Gibst du einer Phase mehr Teile, bleibt für die anderen im selben Abschnitt weniger Zeit.“ Je Form sind beide Abschnitte erreichbar, vom Aufgang zum Untergang und vom Untergang zum nächsten Aufgang. Alle zwölf Gewichte je Form sind als „Teile“ änderbar, auch mit Komma. Jeder Wert muss größer als null sein. Die Summe ist frei. Die Prozentanteile liest du nur ab, zum Beispiel rund 19 Prozent der Winternacht für die drei Morgenphasen zusammen. Grundlage sind die exakten Gewichte der [freigegebenen Standardwerte](https://github.com/Levtos/prisma/issues/266#issuecomment-7740724795).

Bei der mitgelieferten Tagesphase sind Reihenfolge, Gruppen, Sonnenanker und Mischung fest. Wer andere Zeiten möchte, nimmt den Bauplan „Tagesphase“ aus den Werkzeugen: Dort beginnt jede Phase automatisch, zur Sonne oder zu einer festen Uhrzeit. Diese Seite zeigt immer die Zeiten des Vertrags, der gerade gilt (#346). Es gibt keinen pauschalen Zeitversatz und keine zweite Einstellung beim Schlafen. Ein früher Wecktermin verschiebt keine Phase. Die Tagesphase misst keine Helligkeit. Licht und Helligkeit steuert Luma.

**Abnahme.** Alle 36 Gewichte sind ohne Hilfe erreichbar. Erhöhst du im Sommer die Teile des Frühmorgens von 110 auf 120, dauert er am 21. Juni länger. Die Zeit bis zum Sonnenuntergang bleibt gleich. Ein Prozentwert lässt sich nicht überschreiben. Null führt am Feld zu „Diese Phase braucht Zeit – gib eine Zahl größer als null ein.“ Die bisherige Verteilung gilt weiter.

### 7.2a Baustein „Tagesleiste“ und Personenfiguren

**Ziel.** Du siehst auf einen Blick, in welcher Tagesphase du gerade bist, was als Nächstes kommt und wo die Sonne steht. Derselbe Baustein erscheint in Prisma unter „Tagesphase · Heute“ (nur die Leiste) und in Somnus auf „Heute“ (Leiste plus Schlafzeilen, Somnus-UX §2). Kaleido spiegelt ihn (§11). Entwurf von Benni, 19.12.2026.

| Handy | Desktop |
| --- | --- |
| Spätmorgen · seit 07:31 · bis 08:33<br>„In 10 Min. beginnt der Vormittag“<br>Leiste Frühmorgen → Frühmorgen<br>Zeiten: Beginn · 12 Uhr · Ende<br>[‹] Jetzt · Spätmorgen [›]<br>[Alle 12 Phasen] [Warum?] | Kopf wie Handy, rechts der nächste Wechsel<br>Leiste mit Aufgang und Untergang<br>Zeiten: Beginn · 12 · 18 · 0 Uhr · Ende<br>Legende der vier Hauptphasen<br>[‹] Jetzt · Spätmorgen 07:31–08:33 [›]<br>[Alle 12 Phasen] [Warum?] |

- **Leiste:** ein Betriebstag vom Frühmorgen bis zum nächsten Frühmorgen (M9.2). Zwölf Abschnitte, eingefärbt nach den vier Hauptphasen (Morgen, Tag, Abend, Nacht), mit Legende. Farbe ist nie das einzige Merkmal: Name und Zeit stehen immer in Text daneben.
- **Sonne:** Aufgang und Untergang als kleine Sonnensymbole mit Uhrzeit an der Leiste, aus Sun2. Fehlt ein Wert, fehlt das Symbol, es wird nichts geschätzt.
- **Jetzt:** ein senkrechter Zeitstrich mit Uhrzeit. Er gehört zur Uhrzeit, nicht zu einer Person.
- **Auswahl:** Jeder Abschnitt ist antippbar und zeigt Name und Zeit. Die Pfeile ‹ › wechseln zur vorherigen bzw. nächsten Phase, auch für sehr kurze Abschnitte auf dem Handy. Ein Strich unter der Leiste markiert die gewählte Phase. „Jetzt“ springt zurück.
- **„Warum?“** erklärt die Zeiten wie in §7.2. Kein zusätzlicher Knopf „Wechsel ansehen“.
- **Handy (360 px):** Die Leiste bleibt, darunter nur drei Zeitangaben. Die Legende darf umbrechen.

**Personenfiguren (für mehrere Personen vorbereitet).**
- Am Jetzt-Strich hängt **je Person ein Kreis**. Heute ist es einer (Benni). Weitere Personen kommen ohne Umbau der Karte dazu. Fachliche Grundlage sind die personenbezogenen Anwesenheitsverträge (`presence.<person>.…`).
- **Je Person** (geändert mit [#346](https://github.com/Levtos/prisma/issues/346)): Name, Umrissfarbe und Bild. Ohne Bild steht der Anfangsbuchstabe im Kreis. Die gezeichneten Figuren und ihre Auswahl entfallen. Als Bild wählst du ein JPG, PNG oder WebP, auch mit mehr als 10 MB, und legst den Ausschnitt fest. Prisma verkleinert es selbst und speichert weder Aufnahmeort noch andere Angaben aus dem Foto. Vorhandene Bilder bleiben. Zwei Namen mit gleichem Anfang unterscheidest du an Umrissfarbe oder Bild.
- **Zustand am Kreis**, auch bei eigenen Bildern als Überlagerung: zu Hause normal; weg mit gestricheltem, blasserem Umriss und kleinem Haus-Symbol; schläft mit kleinem Mond. Unbekannt mit Fragezeichen. Zustand nie allein über Farbe.
- Einstellort: Prisma › Einstellungen › Personen (mit Vorschau). Schlaf und Wecken je weitere Person sind **nicht** Teil dieses Bausteins. Das kommt erst, wenn es gebraucht wird.

**Abnahme.** Am 21.12.2027 (Beispieldaten) zeigt die Leiste Frühmorgen ab 05:29, Aufgang 08:33, Untergang etwa 16:25 und den Vormittag ab 08:33. Antippen und Pfeile erreichen auch die kürzeste Phase auf 360 px. Bei fehlender Tagesphase steht „Noch unbekannt“ ohne geschätzte Leiste. Zwei Personen mit gleichem Anfangsbuchstaben sind an Umrissfarbe oder Bild unterscheidbar. „Weg“ und „schläft“ sind ohne Farbe erkennbar.

### 7.3 Jahresvorschau · „Was passiert im ganzen Jahr?“

[Abnahme je Ansicht](mockups/README.md#jahresvorschau) · [Jahresvorschau](mockups/bilder/jahr.webp) · [HTML](mockups/index.html#jahr)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Anderen Tag ansehen](mockups/bilder/datum.webp) · [HTML](mockups/index.html#datum)
- [Eine Phase ist zu kurz](mockups/bilder/kurz.webp) · [HTML](mockups/index.html#kurz)
- [Was ändert sich im Jahr?](mockups/bilder/jahrdiff.webp) · [HTML](mockups/index.html#jahrdiff)

</details>


**Ziel.** Vor der Übernahme siehst du auch die Folgen an kurzen, langen und ungewöhnlichen Tagen.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| [Jahr] · 365 Tage geprüft<br>[Phase wählen] · kürzeste und längste Dauer<br>[Stichtage] [Monat wählen]<br>Tag · vorher → neu<br>[Zur Stelle] [Änderungen prüfen] | Jahresüberblick mit allen Phasen und Spannweiten<br>Stichtage · Zeitumstellungen · Monate<br>[Nur Probleme] | Ausgewählter Tag · Beginn, Ende und Dauer<br>Abweichungen und betroffene Phase<br>[Zur Stelle] [Änderungen prüfen] |

1. „Jahr prüfen“ zeigt das geprüfte Jahr, den Fortschritt und das Ergebnis für **alle 365 oder 366 Tage**. Beide Zeitumstellungen, der Schalttag und der Übergang ins nächste Jahr gehören dazu. Für jede Phase erscheinen frühester und spätester Beginn sowie kürzeste und längste tatsächliche Dauer mit Datum. Eine Liste macht dieselben Angaben wie die grafische Übersicht zugänglich.
2. Direkt erreichbar sind 21. März, 21. Juni, 23. September und 21. Dezember sowie beide Zeitumstellungen. Monat und Tag führen zu allen zwölf Wechseln. Auf dem Handy stehen sie untereinander. Zeiten nach Mitternacht tragen „am nächsten Tag“, doppelte Uhrzeiten den Zusatz „erstes Mal“ oder „zweites Mal“. Die Dauer berücksichtigt die tatsächlich verstrichene Zeit.
3. Der vollständige Jahresplan dient der Prüfung. Die anschließende Speichervorschau zeigt ausschließlich Unterschiede zum gültigen Stand, nach Phase und Datum aufklappbar, mit bisheriger und neuer Zeit oder Dauer. Neue Eingaben machen die alte Jahresprüfung ungültig.
4. Prisma prüft Reihenfolge und Mindestdauer jeder Phase, standardmäßig 30 Minuten. Bei nur 24 Minuten etwa „Am 7. April dauert der Morgen nur 24 Minuten – gib ihm mehr Teile.“ Der Hinweis führt zur betroffenen Einstellung. Ein ungeprüfter, unvollständiger oder ungültiger Jahreslauf erlaubt keine Übernahme.
5. „Standard wiederherstellen“ setzt in einem Schritt alle drei Formen zur Prüfung auf M9.2 zurück. Jahresprüfung und Bestätigung schützen auch hier vor versehentlicher Übernahme. Abbrechen behält die gültigen Werte. Übernommene Einstellungen überstehen Neustarts und Updates.

**Wiederanlauf.** Ein Tag der Tagesphase reicht vom Beginn des Frühmorgens bis zum nächsten Frühmorgen. Nach Mitternacht bleibt bis dahin die Verteilung des Vortags maßgeblich. Fehlende oder ungültige notwendige Sonnenzeiten ergeben „Noch unbekannt“. Keine geschätzte Phase. Sobald die Daten stimmen, aktualisiert sich die Anzeige von selbst. Fehlende ältere Angaben, die jetzt keine Rolle spielen, blockieren nicht.

**Abnahme.** Mit den Referenzbedingungen aus [#266, Jahrestabelle 2027](https://github.com/Levtos/prisma/issues/266#issuecomment-7740725328) stimmen alle zwölf Phasenbeginne an allen 365 Tagen auf ±1 Minute. Am 21. Juni beginnt der Frühmorgen um 05:15 Uhr und die Nacht um 00:48 Uhr am Folgetag. Am 21. Dezember beginnt der Vormittag um 08:33 Uhr. Zusätzlich 2028 mit 366 Tagen prüfen. Ein einzelner zu kurzer Abschnitt stoppt die Übernahme. Nach Neustart um 01:00 Uhr bleibt die richtige Nacht erhalten. Fehlt nur der hier entbehrliche Sonnenuntergang von vorgestern, erscheint die Phase trotzdem.

## 8. Änderungen

### 8.1 Entwürfe und Versionen

[Abnahme je Ansicht](mockups/README.md#entwürfe-und-versionen) · [Änderungen · Entwürfe](mockups/bilder/entwuerfe.webp) · [HTML](mockups/index.html#entwuerfe)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Längere Wartezeit](mockups/bilder/entwurf.webp) · [HTML](mockups/index.html#entwurf)
- [Entwurf anlegen](mockups/bilder/kopie.webp) · [HTML](mockups/index.html#kopie)
- [Du hast noch Eingaben](mockups/bilder/verlassen.webp) · [HTML](mockups/index.html#verlassen)
- [Im Entwurf speichern?](mockups/bilder/entwurfdiff.webp) · [HTML](mockups/index.html#entwurfdiff)
- [Dein Entwurf ist gespeichert](mockups/bilder/gespeichert.webp) · [HTML](mockups/index.html#gespeichert)
- [Entwurf übernehmen?](mockups/bilder/uebernahme.webp) · [HTML](mockups/index.html#uebernahme)
- [Welche Zeit soll gelten?](mockups/bilder/konflikt.webp) · [HTML](mockups/index.html#konflikt)
- [Alte Entwürfe löschen?](mockups/bilder/aufraeumen.webp) · [HTML](mockups/index.html#aufraeumen)
- [Versionen · Gesamtstände](mockups/bilder/versionen.webp) · [HTML](mockups/index.html#versionen)
- [Was ist anders?](mockups/bilder/vergleich.webp) · [HTML](mockups/index.html#vergleich)
- [Versionen · Werkzeuge](mockups/bilder/stand-werkzeug.webp) · [HTML](mockups/index.html#stand-werkzeug)
- [Versionen · Baupläne](mockups/bilder/stand-bauplan.webp) · [HTML](mockups/index.html#stand-bauplan)
- [Versionen · Verträge](mockups/bilder/stand-vertrag.webp) · [HTML](mockups/index.html#stand-vertrag)
- [Wechsel zurück prüfen](mockups/bilder/rueckweg.webp) · [HTML](mockups/index.html#rueckweg)

</details>


**Ziel.** Du weißt jederzeit, was gerade gilt und was du nur vorbereitet hast.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| [Entwürfe] [Versionen]<br>Jetzt gültig · Stand vom …<br>[Offen] [Erledigt]<br>Entwurf · [Weiterarbeiten] | Entwürfe mit Name, Grundlage, Datum und Prüfstand<br>[Neu] [Kopie anlegen] | Gewählter Entwurf · Änderungen · Probleme<br>[Prüfen] [Im Entwurf speichern]<br>[Übernahme prüfen] |
| **Versionen** · zwei Stände wählen<br>[Vergleichen]<br>Änderungen untereinander | Übernommene Stände mit Zeitpunkt und Anlass<br>Aktueller Stand markiert | Gewählter Stand · Unterschiede<br>[Betroffenen Vertrag öffnen] |

**Entwürfe.** Im heutigen Regelfall werden einzelne Änderungen nach der Vorschau direkt gespeichert. Vorlagen haben eigene Entwürfe. Die Leiste eines offenen Entwurfs gilt nur für die zugehörige Arbeit. Sie zeigt ungespeicherte Eingaben, Rückgängig, Wiederholen, Prüfen und Schließen. Beim Wechsel kannst du bleiben, Eingaben verwerfen oder nach Vorschau speichern und wechseln. Aufräumen listet die ausgewählten alten Entwürfe vor dem endgültigen Löschen auf. Erledigte Arbeit bleibt vom offenen Bestand getrennt.

**Detail.** Fehler führen zur genauen Stelle. Ist die Grundlage überholt, zeigt „Auf aktuellen Stand bringen“ den damaligen Stand, deine Änderung und den heutigen Wert. Widersprüche einzeln entscheiden, später fortsetzen oder Vergleich neu beginnen. Keine fremde Änderung still einbeziehen. Speichern eines Entwurfs und Übernehmen sind zwei bestätigte Vorgänge. Vor dem Übernehmen die vollständige Wirkung des gespeicherten Entwurfs seit dem gültigen Stand prüfen, einschließlich neuer Durchläufe, wegfallender Zustände, Fristen und kürzerer Aufbewahrung.

**Versionen.** „Gesamtstände“ zeigt übernommene Konfigurationen. Daneben stehen die einzelnen Fassungen aus § 8.3. Vorlagen- und Programmversionen tragen immer ihren Zusatz. Ein Vergleich zeigt pro Änderung Name, alten und neuen Wert und den Weg zum betroffenen Eintrag. Keine neue Gesamtwiederherstellung versprechen. Bei älteren Beständen nur dort „Als Entwurf“ oder „Zurücksetzen“ anbieten, wo Prisma es zulässt. Rückkehr erfordert eigene Prüfung und Bestätigung.

**Abnahme.** Nach „Im Entwurf speichern“ und Abbruch der Übernahme ist der Entwurf vorhanden und der bisherige Stand aktiv. Zwei identische Stände melden „Alles bleibt wie bisher“. Ein wirklich leerer Zielbestand nach Entfernen des letzten Vertrags warnt ausdrücklich. Die zweite Sitzung kann die erste nicht unbemerkt überschreiben.

### 8.2 Dateien und Aufträge

[Abnahme je Ansicht](mockups/README.md#dateien-und-aufträge) · [Dateien](mockups/bilder/dateien.webp) · [HTML](mockups/index.html#dateien)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Sicherung prüfen](mockups/bilder/sichern.webp) · [HTML](mockups/index.html#sichern)
- [Datei einlesen](mockups/bilder/einlesen.webp) · [HTML](mockups/index.html#einlesen)
- [Aufträge](mockups/bilder/auftraege.webp) · [HTML](mockups/index.html#auftraege)
- [Jahresprüfung läuft](mockups/bilder/auftrag.webp) · [HTML](mockups/index.html#auftrag)
- [Prüfung abbrechen?](mockups/bilder/stopp.webp) · [HTML](mockups/index.html#stopp)

</details>


**Ziel.** Du kannst die passende Sicherung wählen und siehst, ob die Arbeit abgeschlossen ist.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| [Sichern] [Einlesen]<br>Was möchtest du sichern?<br>[Datei wählen] [Prüfen]<br>Offene Entscheidungen | Einzelner Vertrag, gültiger Stand, gespeicherter Entwurf oder frühere Fassung | Ziel und Abweichungen<br>[Behalten] [Aus Datei übernehmen] [Als Kopie] |
| **Aufträge** · Läuft seit …<br>[Ergebnis prüfen] | Wartend · läuft · beendet · ungeklärt | Gewählter Auftrag und Folge<br>[Öffnen] [Abbrechen] |

Vor dem Export Umfang und Stand zeigen. Beim Einlesen die Auswahl und Konflikte in Worten darstellen. Eigene Angaben, Bereich, Kategorie, Aktualität und Klassenzuordnung schützen. Nur erlaubte Entscheidungen anbieten. Geänderte Auswahl verlangt erneute Prüfung. Titelübernahme und laufender Titelabgleich sind getrennte Aufgaben. Der Wecksignalimport bleibt direkt beim Schlafablauf.

Aufträge zeigen Beginn, Dauer, Fortschritt soweit bekannt und Ergebnis. „Ausblenden“ ändert den Auftrag nicht. „Abbrechen“ nur anbieten, solange es möglich ist. Bei verzögerten Werten erklären, welcher Stand sichtbar ist. Nach Antwortverlust gilt § 3.3.

**Abnahme.** Ein ungelöster Konflikt blockiert nur die unvollständige Übernahme. Nach Schließen und Wiederöffnen ist derselbe laufende Auftrag auffindbar. Ein fehlender Abschlussbeleg ergibt weder Erfolg noch einen zweiten Auftrag.

### 8.3 Wartet auf dich und KI-Aktivierungen

[Abnahme je Ansicht](mockups/README.md#entscheidungen) · [Wartet auf dich](mockups/bilder/wartet.webp) · [HTML](mockups/index.html#wartet)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Prüfung fehlgeschlagen](mockups/bilder/fehlgeschlagen.webp) · [HTML](mockups/index.html#fehlgeschlagen)
- [Ein Teil ist noch unklar](mockups/bilder/luecke.webp) · [HTML](mockups/index.html#luecke)
- [Alle Prüfungen bestanden](mockups/bilder/schutz.webp) · [HTML](mockups/index.html#schutz)
- [Die KI darf selbst wechseln](mockups/bilder/freie-ki.webp) · [HTML](mockups/index.html#freie-ki)
- [Die KI hat ihr Limit erreicht](mockups/bilder/limit.webp) · [HTML](mockups/index.html#limit)
- [KI-Aktivierungen](mockups/bilder/ki.webp) · [HTML](mockups/index.html#ki)
- [Durch KI-Zugang „Werkstatt“](mockups/bilder/ki-detail.webp) · [HTML](mockups/index.html#ki-detail)

</details>


**Ziel.** Du erkennst, was die künstliche Intelligenz (KI) vorbereitet hat, was sie schon geändert hat und wann nur du entscheiden darfst.

| Handy und Tablet | Desktop links | Desktop rechts |
| --- | --- | --- |
| Wartet auf dich · Absender und Zeit · Änderung · Grund · nächster Schritt | Wartende Vorgänge mit dem Grund | Genaue Folgen und erlaubte Entscheidung |
| KI-Aktivierungen · durch KI-Zugang · Grund · betroffene Verträge · zurücknehmen | Verlauf mit Schlüsselname und Zeitpunkt | Vorher und nachher · geprüfter Rückweg |
| Versionen · Art · aktive und ältere Fassung · Unterschiede · Vorschau | Gesamtstände nur vergleichen | Einzelnes Werkzeug, Bauplan oder Vertrag nach Prüfung wechseln |

| Ergebnis | Was du siehst | Wer übernehmen darf |
| --- | --- | --- |
| Fehlgeschlagen | „Eine Phase ist zu kurz“ mit Weg zum Fehler. Aktivieren ist gesperrt. | Niemand, auch Benni nicht. Erst beheben und neu prüfen. |
| Unvollständig beurteilbar | „Ein Teil ist noch unklar“ mit konkreter fehlender Zeit und der nicht beurteilbaren Folge. | Die KI stellt nur bereit. Nach der Vorschau kann Benni mit einem Klick aktivieren oder zurücknehmen. |
| Grün und geschützt | „Alle Prüfungen bestanden“ und der Grund für den Schutz. | Nur Benni nach sichtbarer Vorschau mit einem Klick. |
| Grün und ungeschützt | Anlass, Zeitpunkt, betroffene Antworten und Rückweg. | Die freigegebene KI darf mit freiem Platz selbst aktivieren und zurücknehmen. |

Die drei Prüfergebnisse aus [Prisma 2.0](../lastenheft-prisma-2.0-werkzeugkasten.md) gelten auch beim Rückweg. Ein unbekannter Leser bei gleicher Art und gleichem möglichen Wertebereich ist nur ein Hinweis. Indirekter Schutz gilt mit. Ein unteilbarer Vorgang wartet als Ganzes. Eine geänderte Vorschau macht die frühere Zustimmung ungültig.

**Abnahme.** Standardmäßig zählen höchstens 20 erfolgreiche KI-Wechsel in den jeweils letzten 60 Minuten über alle KI-Zugänge zusammen. Rücknahmen zählen mit, doppelte Bestätigung derselben Ausführung nur einmal. Nach dem zwanzigsten bleibt der nächste mit Grund und frühestem Zeitpunkt bereitgestellt. Kein automatischer Nachholstart. Proben und Bennis Entscheidung bleiben möglich. Neustart und Schlüsselwechsel setzen die Grenze nicht zurück. Unter „Versionen“ alle erhaltenen Einzelfassungen finden und einen Wechsel samt Rückweg vor dem Abschluss abbrechen können.

## 9. Einstellungen

[Abnahme je Ansicht](mockups/README.md#einstellungen) · [Einstellungen](mockups/bilder/einstellungen.webp) · [HTML](mockups/index.html#einstellungen)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Wie geht es Prisma?](mockups/bilder/status.webp) · [HTML](mockups/index.html#status)
- [Ausgabe pausiert](mockups/bilder/pause.webp) · [HTML](mockups/index.html#pause)
- [Prisma einrichten](mockups/bilder/einrichten.webp) · [HTML](mockups/index.html#einrichten)
- [Wo liegen deine Angaben?](mockups/bilder/ablage.webp) · [HTML](mockups/index.html#ablage)
- [Ist alles bereit?](mockups/bilder/anbindung.webp) · [HTML](mockups/index.html#anbindung)
- [Anbindung ersetzen?](mockups/bilder/ersetzen.webp) · [HTML](mockups/index.html#ersetzen)
- [Verbindungen](mockups/bilder/verbindung.webp) · [HTML](mockups/index.html#verbindung)
- [Personen](mockups/bilder/personen.webp) · [HTML](mockups/index.html#personen)
- [Eigenes Bild für Mika](mockups/bilder/bild.webp) · [HTML](mockups/index.html#bild)
- [Aussehen](mockups/bilder/darstellung.webp) · [HTML](mockups/index.html#darstellung)
- [Wann soll ich Bescheid sagen?](mockups/bilder/meldungen.webp) · [HTML](mockups/index.html#meldungen)
- [Wie lange bleiben deine Werte?](mockups/bilder/aufbewahrung.webp) · [HTML](mockups/index.html#aufbewahrung)
- [Ältere Werte verlieren?](mockups/bilder/verlust.webp) · [HTML](mockups/index.html#verlust)

</details>


**Ziel.** Du erkennst, was Prisma noch braucht, und kannst Meldungen und gespeicherte Verläufe steuern.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| Wie geht es Prisma?<br>[Offene Punkte] [Einrichtung]<br>[Verbindungen] [Meldungen]<br>[Aufbewahrung] [Expertenbereich] | Bereitschaft · Verbindungen · letzte Bestätigung<br>Gruppen mit kurzer Erklärung | Ausgewählte Gruppe · gültige Werte<br>Wirkung · [Bearbeiten] [Prüfen] |
| **Einrichtung** · Schritt und Ziel<br>Bestehende Verbindung<br>[Zurück] [Prüfen] [Weiter] | Erledigtes und noch offene Schritte | Eingaben, Prüfergebnis und nächster Schritt |

- „Wie geht es Prisma?“ fasst Bereitschaft, Programmversion, Anbindung an Home Assistant und Ausgabe der Werte zusammen. „Ausgabe pausiert“ bleibt sichtbar, solange die Ausgabe ruht. Eine wartende Verwaltungsaufgabe bedeutet für sich keine Pause.
- „Einrichtung“ erkennt den vorhandenen Stand. Bereits erledigte Schritte lassen sich überspringen. Verbindung prüfen, neue oder vorhandene Ablage wählen, Anbindung prüfen, Ergebnis bestätigen. Bestehende Einrichtung nur bewusst ersetzen. Kein zweiter Eintrag bei Wiederholung. Ein Ausfall nennt den nächsten prüfbaren Schritt.
- „Meldungen“ trennt fehlende Signale von fehlenden Einstellungen. Einschalten, Wartezeit bis zur Meldung, Entwarnung, Abstand zwischen Hinweisen und Anzahl mit Beispielen erklären.
- „Aufbewahrung“ trennt Einzelmessungen und Stundenwerte. Grenzen und Folgen in Tagen anzeigen. Vor Verkürzung erklären, welche älteren Werte verloren gehen können, und gesondert bestätigen lassen. Betriebswerte mit Neustartwirkung bleiben im Expertenbereich.

**Abnahme.** Ein Ausfall einer einzelnen Verbindung lässt die übrigen Angaben lesbar. Ein neuer Aufruf der Einrichtung bewahrt vorhandene Werte. Eine ungültige Kombination der Aufbewahrungszeiten markiert beide Felder. Weder die Vorschau noch der Abbruch verkürzt den Verlauf.

### 9.1 Werkzeuge und Baupläne

Seit [#340](https://github.com/Levtos/prisma/issues/340) stehen eigene Dateien und
Ordner vor den mitgelieferten Themenordnern. Leere Themenordner erscheinen erst,
wenn sie Dateien enthalten. „Titel von heute“ liegt unter Medien. Die Suche findet
Namen, Beschreibungen, Hilfetexte und Anschlüsse. Die Karten zeigen Ein- und
Ausgänge und führen direkt zur Probe. Eigene Ordner speichern Verweise für den
Haushalt und ändern die Dateien und ihre mitgelieferte Zuordnung nicht.

**Neuentwurf – zur Bildfreigabe:** [Werkzeuge und vollständige Ordnerzuordnung](mockups/mediathek-und-werkzeuge/README.md) · [Klickmodell](mockups/mediathek-und-werkzeuge/index.html#werkzeuge). Thematische Ordner, eigene Werkzeuge zuerst, Suche und Vorschau ersetzen den flachen Einstieg. Bestehende Funktionswege und die nachfolgenden fachlichen Abnahmeregeln bleiben erhalten.

[Abnahme je Ansicht](mockups/README.md#werkzeuge) · [Werkzeuge](mockups/bilder/werkzeuge.webp) · [HTML](mockups/index.html#werkzeuge)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Bauplan aus Datei](mockups/bilder/werkdatei.webp) · [HTML](mockups/index.html#werkdatei)
- [Tagesphase mit 24 Abschnitten](mockups/bilder/editor.webp) · [HTML](mockups/index.html#editor)
- [Bauplan speichern?](mockups/bilder/bauentwurf.webp) · [HTML](mockups/index.html#bauentwurf)
- [Schritte und Tests](mockups/bilder/schritte.webp) · [HTML](mockups/index.html#schritte)
- [Tagesphase ausprobieren](mockups/bilder/maske.webp) · [HTML](mockups/index.html#maske)
- [Weitere Eingaben](mockups/bilder/felder.webp) · [HTML](mockups/index.html#felder)
- [Warum gerade dieser Abschnitt?](mockups/bilder/werkgrund.webp) · [HTML](mockups/index.html#werkgrund)
- [Auswirkungen zeigen](mockups/bilder/folgen.webp) · [HTML](mockups/index.html#folgen)
- [Wer soll wechseln?](mockups/bilder/umstellen.webp) · [HTML](mockups/index.html#umstellen)
- [Was ändert sich für andere?](mockups/bilder/ketten.webp) · [HTML](mockups/index.html#ketten)

</details>


**Ziel.** Du kannst eine neue Antwort ausprobieren und erklären, was sich für die bisherigen Verträge ändern würde. Grundlage ist [Prisma 2.0, Kapitel 5](../lastenheft-prisma-2.0-werkzeugkasten.md). Die neue Art mit 24 Abschnitten ist ein Lehrbeispiel. Die freigegebene Tagesphase behält zwölf Abschnitte nach der Sonne.

| Aufgabe | Handy und Tablet von oben nach unten | Desktop links | Desktop rechts |
| --- | --- | --- | --- |
| Werkzeuge | Suche · Neu anlegen · Datei wählen · Baupläne · Hilfen · Beispiele | Frage und Beispielantwort | Hilfe und Zahl der Verwendungen |
| Editor | Bisheriger Vertrag bleibt · Eingänge · Regel · Tests · Entwurf | Wenn-dann-Schritte mit Erklärungen | Beispielantwort · selbst ausprobieren · Auswirkungen |
| Automatische Eingabemaske | „Nur eine Probe“ · Beginn · Ende · Genauigkeit · Probezeit | Passende Felder mit Einheit und Grenzen | Antwort · nächster Wechsel · „Warum?“ |
| Auswirkungen zeigen | Neu oder Wechsel · Jetzt · bisheriger Verlauf · wer nutzt das? | Eigene Auswahl und Unterschiede | Folgen bis zum letzten betroffenen Vertrag |
| Warum? | Verwendete Zeiten · Regel · Ergebnis · nächste Änderung | Rechenweg in Sätzen | Genaue Fassungen von Vertrag, Bauplan und Werkzeug |

„Ein Bauplan legt fest, wie Prisma eine Frage beantwortet.“ Eingänge, Fragen, Reihenfolge, Wiederholungen, freiwillige und abhängige Angaben, Rechenschritte, Ausgaben, Grenzen und Proben lassen sich einzeln prüfen. Eine Zahl hat Einheit und Bereich. Ja und Nein sind eigene Antworten. Zeit, Dauer, Datum und passende Quellen sind auswählbar. Ein eigenes Rechenverfahren bleibt ein benannter Schritt. Eine Änderung daneben lässt es unberührt. Unbekannte Eingaben blockieren die Übernahme mit Erklärung am Feld.

**Spielwiese** (ergänzt mit [#346](https://github.com/Levtos/prisma/issues/346)). Unter „Werkzeuge“ legst du Baupläne und Werkzeuge selbst an, ohne auf eine neue Version zu warten:

- **Neu anlegen:** mit einer erklärten Startdatei oder als Kopie von Vorhandenem. Bearbeiten geht in Feldern oder direkt im Text.
- **Mit echten Werten ausprobieren:** mit dem, was gerade gemeldet wird, oder mit bis zu sieben vergangenen Tagen. Dabei ändert sich nichts. Erst „Aktivieren“ macht daraus eine Wahrheit.
- **Was du benutzen kannst:** alle Quellen und Antworten mit ihrem jetzigen Wert.
- **Deine Wechsel:** was du aktiviert hast, mit dem Weg zurück.
- **Was ein Update braucht:** neue Verbindungswege, neue Arten von Seiten, neue Python-Bibliotheken und Sicherheitskorrekturen.

**Abnahme.** Eine Testperson findet beide Arten von Tagesphase und kann sie unterscheiden. „Nur eine Probe“ bleibt bis zum Ergebnis sichtbar. 12:30 Uhr ergibt Abschnitt 13, 13:00 Uhr Abschnitt 14. Bei einer neuen Art steht „0 Verträge betroffen“. Beim Wechsel sind alle Folgen samt Lücken zu sehen. Keine Vorauswahl erteilt eine Freigabe. Ein fehlender Eingang führt zum Korrigieren oder zum Beispiel. Ein ungültiges Ende löscht den Beginn nicht.

### 9.2 Zugänge und Notbremse

[Abnahme je Ansicht](mockups/README.md#zugänge) · [Zugänge](mockups/bilder/zugaenge.webp) · [HTML](mockups/index.html#zugaenge)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Zugang „Werkstatt“](mockups/bilder/zugang.webp) · [HTML](mockups/index.html#zugang)
- [Notbremse für „Werkstatt“](mockups/bilder/notbremse.webp) · [HTML](mockups/index.html#notbremse)
- [Nur bereitstellen](mockups/bilder/bereit.webp) · [HTML](mockups/index.html#bereit)
- [Zugang gesperrt](mockups/bilder/gesperrt-ki.webp) · [HTML](mockups/index.html#gesperrt-ki)
- [Schlüssel erneuern?](mockups/bilder/erneuern.webp) · [HTML](mockups/index.html#erneuern)
- [Neuen Schlüssel sichern](mockups/bilder/einmal.webp) · [HTML](mockups/index.html#einmal)
- [Grenze für die KI](mockups/bilder/grenze.webp) · [HTML](mockups/index.html#grenze)

</details>


**Ziel.** Du kannst einem einzelnen Zugang sofort Grenzen setzen und erkennen, was mit laufenden Aufgaben passiert.

| Handy und Tablet | Desktop links | Desktop rechts |
| --- | --- | --- |
| Zugang · Rechte · Notbremse · bisherige Änderungen | Name und Rolle · Nutzung der gemeinsamen Grenze | „Sofort sperren“ · „Nur bereitstellen“ · Folgen für laufende Aufträge |
| Erneuern · Warnung · Bestätigung · einmalige Übergabe | Bisheriger Zugriff | Neuer Zugriff · „Gesichert und ausblenden“ |

**Abnahme.** Sperren verweigert jeden weiteren Zugriff. „Nur bereitstellen“ erlaubt Vorbereiten und Prüfen. In beiden Fällen darf auch ein bereits laufender Auftrag nicht mehr selbst übernehmen. Beim Abschluss zählen die dann geltenden Rechte, der Schutz, die Empfänger und die freie Zahl an Wechseln. Geschehene Änderungen bleiben sichtbar und über den geprüften Weg rücknehmbar. Die KI kann ihre Rechte, die Notbremse und die Grenze nicht ändern. Nach dem Wechsel verliert der alte Schlüssel seine Wirkung. Weder Bilder noch Meldungen oder Verlauf enthalten Zugangsdaten.

## 10. Expertenbereich

[Abnahme je Ansicht](mockups/README.md#expertenbereich) · [Expertenbereich](mockups/bilder/experten.webp) · [HTML](mockups/index.html#experten)

<details><summary>Weitere Bilder und Klickvorlagen</summary>

- [Vorlagen](mockups/bilder/vorlagen.webp) · [HTML](mockups/index.html#vorlagen)
- [Öffnung](mockups/bilder/vorlage.webp) · [HTML](mockups/index.html#vorlage)
- [Wie wechselt der Schlafzustand?](mockups/bilder/ablauf.webp) · [HTML](mockups/index.html#ablauf)
- [Was gehört zusammen?](mockups/bilder/zusammenhang.webp) · [HTML](mockups/index.html#zusammenhang)
- [Fehlersuche](mockups/bilder/diagnose.webp) · [HTML](mockups/index.html#diagnose)
- [Was war damals bekannt?](mockups/bilder/nachweis.webp) · [HTML](mockups/index.html#nachweis)
- [Weckplan neu starten?](mockups/bilder/eingriff.webp) · [HTML](mockups/index.html#eingriff)
- [Wie viel Zeit bleibt?](mockups/bilder/wiederanlauf.webp) · [HTML](mockups/index.html#wiederanlauf)
- [Protokoll](mockups/bilder/protokoll.webp) · [HTML](mockups/index.html#protokoll)
- [Einträge übertragen](mockups/bilder/uebertragen.webp) · [HTML](mockups/index.html#uebertragen)
- [Katalogpflege](mockups/bilder/katalogpflege.webp) · [HTML](mockups/index.html#katalogpflege)
- [Eintrag entfernen?](mockups/bilder/bereinigen.webp) · [HTML](mockups/index.html#bereinigen)
- [Bereich leeren?](mockups/bilder/leeren.webp) · [HTML](mockups/index.html#leeren)
- [Betrieb](mockups/bilder/betrieb.webp) · [HTML](mockups/index.html#betrieb)
- [Beim nächsten Start](mockups/bilder/neustart.webp) · [HTML](mockups/index.html#neustart)

</details>


**Ziel.** Du bekommst die ganze Erklärung und die selteneren Werkzeuge, ohne im Alltag danach suchen zu müssen. „Expertenbereich“ gibt keine zusätzlichen Rechte. Die Sprach- und Schutzregeln gelten weiter.

| Handy | Desktop links | Desktop rechts |
| --- | --- | --- |
| [Vorlagen] [Zusammenhänge]<br>[Fehlersuche] [Protokoll]<br>[Übertragen] [Katalogpflege]<br>[Betrieb] [Zugänge] | Aufgabe und gewählter Gegenstand<br>Suche und passende Filter | Informationen und Wirkung<br>Erlaubte Schritte · [Zurück zum Ursprung] |

Die folgenden Arbeitsansichten öffnen sich am gewählten Gegenstand. Auf dem Handy folgt die Erklärung der Auswahl. Am Desktop bleibt sie daneben. Jede Zeile ist zugleich ein eigener Grundriss und Prüffall.

| Ansicht und Ziel | Handy von oben nach unten | Desktop links | Desktop rechts | Verhalten und Abnahme |
| --- | --- | --- | --- | --- |
| Vorlagen · Regel verstehen und ändern | Herkunft · Regel · [Eigene Kopie] · [Neue Version] | Eigene und mitgelieferte Fassungen, Verwendung | Eingänge, Ergebnisse, Grenzen und Fälle | Ein Beispiel zeigt auch fehlende oder widersprüchliche Eingänge. Keine Nutzer vorab zur Umstellung auswählen. Eine Kopie lässt das Original unverändert. |
| Ablauf in der Vorlage · Wechsel erklären | Zustand · [Übergang] · Bedingung · Zeit | Zustände und Reihenfolge der Übergänge | Auslöser, Vorrang, Frist und Wiederanlauf | Pro Übergang Start, Erhalt, Neubeginn oder Ende der Frist, Beginn und Ende des Durchlaufs, Verhalten bei fehlendem Wert und nach Neustart erkennen und soweit freigegeben ändern. |
| Zusammenhänge · Herkunft verfolgen | [Start wählen] · braucht · wird genutzt von | Quelle oder Vertrag, gültig oder Entwurf | Lesbare Kette und Gesamtbild | Dieselben Wege durch Antippen und Tastatur. Ein Entwurf ohne aktuelle Messung erscheint nicht als ausgeschaltet. |
| Fehlersuche · Grund belegen | [Vertrag] · [Zeitraum] · [Warum?] · [Nachweis] | Zustände, Ereignisse, Durchläufe, Fristen, gespeicherte Stände und Lücken | Gründe, gewählte Regel, Beobachtung und Wiederherstellung | Fehlender, abgelaufener und unlesbarer Nachweis sind unterscheidbar. Eine fortgesetzte Frist behält ihr Ende. Wenn der frühere Zustand nicht mehr passt, zeige die fehlende Voraussetzung statt eines neuen Beginns. |
| Eingriff in der Fehlersuche · Folge prüfen | Aktion · Ziel · Folgen · [Abbrechen] | Zulässige Befehle und Eingaben | Startzustand, betroffene Verträge und Bestätigung | Manueller Neustart nur bei Freigabe mit Grund und eigener Bestätigung. Ändert sich der Zustand, erneut prüfen. Bei Antwortverlust Ergebnis abfragen. |
| Protokoll · Handlung wiederfinden | Zeit · Handlung · [Details] | Ereignisse und Verwaltungsaktionen | Rolle, betroffener Eintrag und Ausgang | Bei fehlender Information „Damals nicht erfasst“ zeigen. Ein alter unklarer Ausgang ist kein aktueller Ausfall. |
| Übertragen · Zuordnungen erhalten | Datei · Auswahl · Konflikte · [Prüfen] | Klassenwechsel, Titelübernahme oder Abgleich | Bisherige und neue Bedeutung, Ausnahmen, Folgen | Ausschlüsse, manuelle Pflege und unklare Zuordnung sichtbar halten. Überspringen überschreibt nichts. |
| Katalogpflege · Fehler bereinigen | [Prüfen] · Fund · Auswahl · Folgen | Doppelte Einträge, Gruppen und Übergangseinträge | Bereich, Korrektur und betroffene Einträge | Eine Prüfung löscht nichts. Vor Bereinigung oder Leeren exakte Auswahl und Folgen separat bestätigen. Neuere Änderungen schützen. |
| Betrieb · Last und Wirkung verstehen | [Stand] · Messung · [Ändern] · [Standard] | Start, Wartezeiten, Speicherzeiten, Lastschutz, Erzeuger und Ausgabe | Wirksam, gespeichert, nächster Neustart | Fehlende Messung bleibt unbekannt. Nur belegte Sperrgründe zeigen. Einzel- und Gesamtreset prüfen. Ein geänderter Betriebswert gilt erst nach dem Neustart. |
| Zugänge · Zugriff erneuern | Rolle · Folgen · [Erneuern] · [Gesichert] | Rollen und Zugriffsstatus | Folgen für bisherige Zugriffe, geschützte Übergabe | Erneuern getrennt bestätigen, einmalige Übergabe schützen, danach ausblenden. Bei unklarem Ergebnis keine automatische Wiederholung. Keine Zugangsdaten in Verlauf, Meldungen oder Abnahmebildern. |

## 11. Was Kaleido für die Spiegelung können muss

Der [bisherige Verwaltungsbereich](https://github.com/Levtos/kaleido/blob/main/docs/prisma-ux-handoff.md) bietet Vertragsliste, Detail, Diagnose und begrenzte Änderungen an Namen, Beschreibungen und Vorlagen. Die damalige Suche über Kennungen und die Beschränkung auf einzelne Verwaltungswege reichen für dieses Ziel nicht aus.

| Situation | Erwartetes Verhalten an beiden Einstiegen |
| --- | --- |
| Einstieg | Kaleido zeigt „Prisma“ bei eingerichteter Verbindung in seiner linken Leiste und füllt die Fläche daneben mit der echten Prisma-Oberfläche ([kaleido#38](https://github.com/Levtos/kaleido/issues/38)); die Adresse liefert Prisma als `ui_path`. Bei Ausfall bleibt er mit dem Grund sichtbar. Ohne Einrichtung gibt es dort keine vorgetäuschten Prisma-Daten. Der direkte Erststart bleibt möglich. |
| Gleiche Aufgabe | Gleiche Navigation innerhalb von Prisma, Wörter, Reihenfolge, Daten, Dialoge, Vorschau, Tastaturwege und Ergebnisse auf allen drei Breiten. Genau eine linke Leiste, die von Kaleido; Prisma zeichnet keine. Ein Link allein erfüllt die Spiegelung nicht. |
| Darstellung | Kaleido und Prisma nutzen dieselbe gespeicherte Darstellung (`prisma.appearance.v1`, `prisma.colours.v1`); eine Änderung gilt sofort in beiden. Direkt stehen dieselben Vorlagen, Modi und Bedienelemente ohne laufendes Kaleido bereit. |
| Leserechte | Erlaubte Werte, Suche, Gründe und Verlauf verständlich zeigen. Fehlende verständliche Namen oder Rechte erklären. Keine Kennung als Ersatz, keine Abfrage von Zugangsschlüsseln als Ausweg. |
| Verwaltung | Nur die von Prisma erlaubten Aktionen für die jeweilige Berechtigung. Sichtbarkeit verleiht keine Rechte. Fehlende Voraussetzungen direkt an der Handlung erklären. Keine Freigabe durch Wechsel des Einstiegs. |
| Wechsel während der Arbeit | Gespeicherte Entwürfe, gültige Werte und laufende Aufträge sind dasselbe Arbeitsmaterial. Eine Änderung am anderen Einstieg macht eine betroffene alte Vorschau ungültig. Ungespeicherte Eingaben nie als übertragen darstellen. |
| Kaleido fällt aus | Prisma bleibt direkt mit allen dort erlaubten Aufgaben bedienbar. Beim Wiederverbinden den bestätigten Stand einschließlich laufender Vorgänge zeigen. Keine doppelte Übernahme. |
| Prisma fällt aus | Beide Wege kennzeichnen den letzten Stand und sperren unbestätigte Änderungen. Kaleido erfindet keine Werte, berechnet keine Phasen und sammelt keine Befehle zur späteren Ausführung. |
| Antwort fehlt | „Status prüfen“ verfolgt denselben Vorgang. Eine laufende oder ungeklärte Übernahme sperrt eine zweite. Nur wenn Prisma das Fehlen von Auftrag und Beleg bestätigt und die Vorschau noch gilt, ist die ausdrücklich erlaubte einmalige manuelle Wiederholung desselben Vorgangs möglich. |

**Abnahme.** Auf dem Handy in Kaleido einen Vorlagenentwurf speichern, direkt in Prisma öffnen und die Übernahme abbrechen. Der Entwurf bleibt an beiden Orten erhalten. Änderst du dieselbe Quelle direkt, verlangt Kaleido vor dem Speichern eine neue Prüfung. Beide Ausfallrichtungen und einen rein lesenden Zugang getrennt vorführen.

## 12. Gemeinsame Abnahme

Alle Grundrisse sind Anforderungen. Die Nachweise entstehen erst an der gebauten Oberfläche. Nur erfundene Beispiele verwenden. [Somnus](https://github.com/Levtos/somnus/blob/c542b1f50c40f859049cda6b2bbcff59efe37c34/docs/lastenheft-somnus-ux.md) ist die Referenz für Sprache und Textgrundrisse. Die Fachgrenzen aus [Prisma 1.2.0](../beta/bereich-4/somnus-1.2.0.md) gelten, soweit die neueren Entscheidungen sie nicht ausdrücklich ändern.

| Prüfung | Bestanden, wenn … |
| --- | --- |
| Ohne Einweisung | Ein Kind der Zielgruppe findet mit Beispieldaten die aktuelle Tagesphase, erklärt den nächsten Wechsel, findet eine gestörte Quelle und sagt vor dem Speichern, welche beiden Zuordnungen sich ändern. Es kann abbrechen und erkennt, was weiter gilt. |
| [#294](https://github.com/Levtos/prisma/issues/294) · U1 bis U3 | Import beim Schlafablauf, Unterschiede für einzelne und gemeinsame Änderungen und nur Kernwerte im ersten Verlauf funktionieren auch mit langen Listen. |
| [#295](https://github.com/Levtos/prisma/issues/295) · 360, 768 und ab 1280 px | Alle Seiten und Dialoge sind lesbar, änderbar und abschließbar. Keine seitliche Seitenbewegung, abgeschnittenen Namen oder nur per Maus erreichbaren Aktionen. Auch bei 1280 × 720 im schmaleren Home-Assistant-Rahmen prüfen. |
| Nachweise je Breite | Aufnahmen und Bediennachweise für Übersicht, Verträge, Detail mit allen Reitern und Weckplanung, Quellen, Kalender, Entwürfe, Versionen, Einstellungen und Tagesphase mit Jahresvorschau. Hell, Dunkel, Tastatur, lange Namen, Bildschirmtastatur und Abbruch einbeziehen. Benni prüft auf dem iPhone in Home-Assistant-App und Browser. |
| [#151](https://github.com/Levtos/prisma/issues/151) · F01–F23, K01–K07, L01–L06 | Vom Problem zur exakten Quelle, zur Regel und zurück gelangen. Gültige und ungültige Änderungen, lokale Rücknahme, Rollenwechsel im Katalog, ältere Stände, Schutzsperre, Tabwechsel und Wiederanlauf mit den Gegenbeispielen in §§ 3–10 prüfen. |
| M9.2 und Ausfälle | Jahresvergleich, kürzeste Phase, Mitternacht, Schaltjahr, beide Zeitwechsel, fehlende Eingänge, Rückkehr und Standard nach § 7 prüfen. Ergebnisse an beiden Einstiegen nach § 11 vergleichen. |

### 12.1 Bildfreigabe und Nachweis in #303

1. Benni prüft die [Bildliste](mockups/README.md) vor dem Bau. Die Bilder ergänzen die Grundrisse. Wo der Grundriss nur Stichwörter nennt, zeigt das freigegebene Bild den genauen sichtbaren Wortlaut und die Reihenfolge. Die fachlichen Bedingungen bleiben maßgeblich.
2. Claude Code stellt jeder Zeile die gebaute Ansicht mit denselben Beispieldaten gegenüber. Jeweils 360, 768 und 1280 px prüfen, zusätzlich bei 1280 × 720 und in beiden Farbschemata. Festhalten, welche Fassung, Ansicht, Breite, Einstieg und Bedienfolge geprüft wurden. Pro Abweichung Bild und Grund oder Korrektur angeben.
3. Ohne Farben vergleichen. Stehen Anlass, Frage und Antwort zuerst? Sind die acht Reiter oben und keine zweite Modulwahl links? Bleibt am Handy der aktive Reiter sichtbar? Haben alle Wörter einschließlich Auswahl, Hilfen, Fehler und Dialoge verständliche deutsche Namen? Keine dekorative Figur. Eine unveränderte Altseite mit neuen Farben fällt durch.
4. Über beide Einstiege dieselbe Aufgabe mit Tastatur und Berührung erledigen. „Zurück“, Abbruch, Schließen, Eingabefehler, Sperre und unterbrochene Bestätigung einschließen. Schmale Zeitabschnitte haben zusätzlich Pfeile und die vollständige Liste mit großen Zielen.
5. Ohne Vorsagen die Ursache eines fehlenden Weckplans erklären, die Quelle korrigieren, eine Phase antippen, zwei Wecksignale zuordnen, die 24er-Probe vom echten Wechsel unterscheiden und einen Wechsel zurücknehmen. Wo eine zehnjährige Testperson raten muss, Text und Weg überarbeiten. Breitentests und Bilder allein belegen keine Verständlichkeit.

## 13. Bisherige Kalenderwörter

Die frühere Frage ist im [Design für Prisma 2.0](../design-prisma-2.0.md) geklärt. Ein bisher mehrdeutiges Wort wie „Auszeit“ bleibt bis zu deiner Zuordnung erhalten und bedeutet weiter nur „frei“. Prisma rät weder Urlaub noch Krankheit oder Abwesenheit. [Zuordnung ansehen](mockups/bilder/altwort.webp)
