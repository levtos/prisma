# Prisma 1.2.0 – Schlaf, Taster und Mailbox

Entwurf für #286 und #281, eine Beta. Stand 18.12.2026, Basis 501512c.
Grundlagen sind [Somnus §§2–6](https://github.com/Levtos/somnus/blob/main/docs/lastenheft-somnus.md),
[#287](https://github.com/Levtos/prisma/issues/287#issuecomment-7753677864),
[MBO §§4, 6, 13](https://github.com/Levtos/mbo/blob/main/docs/lastenheft-mbo.md)
und [#61 A1](A1.md). Die Zeilennamen A/P/S/W unten beziehen sich auf A1.

## Bestand und Änderung

Heute laufen Plan und Maschine in `sleep.flow`. Die Ansichten für Schlaf und
Weckplan bleiben Projektionen dieser Entscheidung. Der Operator in
`extensions/wake/operator.py` wendet Schutzgrenzen auch auf die Handzeit an.
`WakeSettings` kennt ein Muster. Das Tagesfenster der Vorlage enthält eine
zweite Phasenkurve. Diese drei Stellen ändern wir. Der reine Plan-Port bleibt
Vergleichsbasis. Für Gesten ergänzen wir die Ausgabe des bestehenden P3-Wegs.
Der Kern kennt keine Wake-Kartusche. Fachregeln bleiben in Vorlage und
registriertem Operator, generische Reihenfolge und Commit beim Processor.

## Ein Druck, ein Auftrag, ein Fakt (S14–15)

Switch Manager wertet die physischen Tasten aus. Je fertiger Geste führt
genau **eine** Aktion `traber.send_command` aus. Vorgeschlagene Eingabe
für den Bettschalter, ohne reale Gerätebezeichner

```yaml
contract_id: sleep.flow
command: button_gesture
arguments:
  source: bedside
  button: on_key
  gesture: long
```

- Quelle ist ein stabiler logischer Schlüssel aus der aktiven Zuordnung.
  `bedside` ist eigenständig. Raumtaster und Rollotaster erhalten je einen
  eigenen Schlüssel. Keine Zuordnung aus Anzeigenamen ableiten.
- Tasten starten mit `on_key, off_key, dim_down, dim_up, up, down, stop`.
  Gesten starten mit `short, long, double, hold, release`. Erweiterbare
  registrierte Schlüssel, pro Quelle nur freigegebene Kombinationen.
  Unbekannte Kombinationen ablehnen. Kein Rohwert, Zeitmesser oder
  Zusammenfassen in Prisma. Double ist ein Ergebnis. Hold und Release sind
  zwei getrennte Meldungen. Für dieselbe lange Aktion nie zusätzlich Hold
  oder den alten direkten Schlafbefehl senden.
- Traber erzeugt pro neuem Aufruf eine UUID. Eine vorhandene stabile UUID
  kann als `request_id` mitgegeben werden. Bei Wiederholung ausschließlich
  dieselbe ID verwenden. Keine automatische Wiederholung bei unklarem
  Ergebnis. `adapters/ha.py:incoming_command` prüft Installation, HA-Epoche,
  Gültigkeit und Identität. `event_id = command_id = request_id`.
  `occurred_at` ist der UTC-Zeitpunkt der fertigen Meldung am P3-Eingang
  (`issued_at`), keine geschätzte Zeit des physischen Kontakts.
- Serialisiert mit anderen Übergängen, auch bei Konkurrenz mit einem Timer.
  Pro akzeptierter ID in einem Commit Command-Ergebnis, Zustand und
  Ereignisdatensatz samt Sequenz festschreiben. Vorzustand direkt vor der
  Auswertung, Nachzustand direkt nach dem Command, jeweils mit Episode,
  Qualität und Revision. Bei unbekannter Lage keine bestätigte Wachlage
  erfinden. Auch ein Druck ohne Übergang ergibt ein Ereignis. Ein gesonderter
  Folgetakt darf erst danach den Pegel neu prüfen. Rollback veröffentlicht
  nichts. Dieselbe ID liefert das gespeicherte Ergebnis, anderer Inhalt
  führt zum Konflikt. Kein zweiter Versand aus dem Command-Log.
- Nur die zugewiesenen Bettgesten erhalten die Schlafbedeutung unten.
  `wake_only=true` für langes An aus Schlaf oder Waking. Verbraucher
  entscheiden anhand desselben Datensatzes, auch wenn der neueste Zustand
  längst awake ist. Ein separates langes An mit bestätigtem Vorzustand
  awake ist ein neuer Fakt. Licht und Rollos bleiben bei Luma und Umbra.

### Geordnete Ausgabe für Kaleido

Lesende, authentisierte Ereignisfolge `button.events.v1` getrennt vom
Zustandssnapshot. Datensatz enthält obige Felder plus Quelle, Taste, Geste,
`stream_epoch, seq, valid_until`. Beginn einer Laufzeit erzeugt eine neue
Epoche. Sequenz pro Epoche in Commit-Reihenfolge, auch bei identischer Zeit.
Eine Änderungsmeldung darf zusammenfallen, die Datensätze bleiben einzeln.

1. Beim ersten Verbinden, Restore, Reconnect oder Resync aktuelle Oberkante
   atomar mit der Snapshot-Grenze aufnehmen. Ab dieser Marke lesen. Alte
   Einträge weder im Snapshot ausliefern noch als neue Aktion markieren.
2. Im laufenden Bezug liefert `after=(epoch,seq)` streng größere Nummern
   aufsteigend, seitenweise samt Folgemarke. Je Leser eigene Marke erst
   nach Verarbeitung fortschreiben. Überlappungen anhand ID und Sequenz
   verwerfen. Ein langsamer Leser verschiebt keinen anderen.
3. Vorschlag für Betriebswerte in Prisma: 256 Plätze, 30 Sekunden maximale
   Gültigkeit ab Eingang, höchstens bis zur P3-Frist. Abgelaufene Einträge
   entfernen. Bei voller Folge vor Annahme mit `busy` ablehnen, keine
   unbemerkte Verdrängung, kein Warten auf Verbraucher. Bei Lücke,
   fremder Epoche oder ungültiger Marke explizit `resync_required` mit
   neuer Oberkante, keine Teilfolge als vollständig ausgeben. Keine
   Wiederholung über Sitzungsgrenzen. Die Zusage gilt für angenommene
   Gesten im gültigen Live-Bezug, nicht für externe Gerätewirkungen.

P3 liest keine MQTT-Rohdaten. Retained und Wiederanmeldung müssen vor der
Dienstaktion ausgesondert sein. Ein nachträglich neu erzeugter Aufruf mit
frischer UUID ist für Prisma von einem echten Druck ununterscheidbar.
Daher Eingang mit synthetischer retained Zustellung und Wiederanmeldung
prüfen. Prisma nimmt Gesten normal an. Benni prüft live retain: false, reine action-Trigger und Neustarts von HA und Zigbee2MQTT.
Keine Offline-Warteschlange. Traber braucht nach heutigem Stand keine neue
Nachrichtenform. Das wird mit einem Vertragstest geprüft.

## Zeit, Tagesart und Plan

**S1–4.** Für jedes lokale Weckdatum D die zentrale Phase für D lesen.
Ende ist exklusiv das Ende von `early_morning`, nach der separaten
Live-Umstellung #266 das zentrale Ende von Frühmorgen. Keine Kopie von
`phase_curves/end_phase` in `daily.window`. Alte Werte aus der
Schlafvorlage beim Umstieg entfernen und im Änderungsvergleich zeigen.
Der Beginn liegt für Abendzeiten am Vortag, für 00:00 und Nachtzeiten
auf D. Zur eindeutigen Eingabe schlagen wir 12:00 als Trennpunkt vor
(12:00–23:59 am Vorabend, 00:00–11:59 am Wecktag). Striktes HH:MM,
Beginn ab Ende ergibt kein Fenster und einen Hinweis. Keine Verlängerung
um einen Tag. Lokale Grenzen in der konfigurierten Zone bilden, in UTC
vergleichen. Bei Zeitlücke am automatischen Beginn erste gültige Minute,
bei Wiederholung erstes Vorkommen. Ohne nutzbare Grenze kein neuer
Automatikstart. Laufender Zustand und Knöpfe bleiben unabhängig.

Für [Beginn, Ende) bleibt D fest, auch beim Wechsel des Betriebstags.
`day.context_at(D)` ist gemeinsame Funktion für Freigabe und Mindestschlaf.
Heute, morgen und Planhorizont lesen dieselbe datierte Auswertung ohne
Rückkante aus dem Schlafzustand. Arbeitstag startet standardmäßig um 23:00,
freier Tag um 00:00. Wochenende, Feiertag, manuelles Intervall oder Treffer
bei ganztägiger Abwesenheit ergeben frei. Mehrtägige Termine bis exklusiv
Enddatum. Mindestschlaf an jedem freien Tag ab erstem tatsächlichen Schlaf
der Episode in verstrichener UTC-Zeit. Vor dem ersten Schlaf kein erfundener
Anker. Unbrauchbare Pflichtdaten ergeben unknown für betroffene Automatik.

`calendar` bleibt MBO, `holidays` bleibt der lokale Feiertagskalender.
Erfolgreich leer ist gültig. Fehlgeschlagener Abruf liefert keine leere
Ersatzliste. Voriger vollständiger, passender Bestand gilt nur bis zu seiner
bestehenden Frist, danach unknown. Fehlende Abdeckung ebenso. Kein Eingriff
in Adapter, ADR 0013 oder Abdeckungsprüfung. Keine Termininhalte in Diagnosen.

**S5–7.** Die bestätigte datierte Hand-Ausnahme wird vor automatischen
Ausschlüssen aufgelöst. Sie ersetzt für D Regeln, Kalender-Skip und Konflikte.
Kein Floor und kein Mindestschlaf, auch bei unbrauchbaren Kalendern oder
Schlafanker. Andere automatische Tage bleiben bei fehlender Grundlage
unknown. Bewusster manueller Skip und automatische Kalendermarken behalten
ihre Semantik. Lokales Datum, Uhrzeit, Ausnahme-ID und UTC-Ziel speichern.
Lokale Zeit per UTC-Rückvergleich prüfen. Lücke und vergangenes Ziel mit
Hilfetext ablehnen, bei Doppelstunde ersten Zeitpunkt nehmen. Vorschau,
Status, Fenster und Beleg benutzen dieselbe Entscheidung. Widerruf entfernt
die Ausnahme, Restore erhält das Ziel, Ablauf berücksichtigt S8.

**S8–10, S19.** Schlüssel ist (ursprüngliches Weckdatum, effektiver
UTC-Zeitpunkt, Quellart, Hand-ID oder null). Kein Hash aller Einstellungen.
Schlafnacht ist das Intervall vom zentralen Frühmorgenbeginn bis zum
nächsten Beginn. Die Zuordnung beim Schlafkontext festhalten. Wechsel der
Grenze setzt weder Episode noch Kandidaten zurück. Verschobene Kandidaten
mit ursprünglichem Datum bis zur Fälligkeit mitführen, auch wenn die
Tagesliste weiterrollt. Bei fachlicher Änderung noch offene Entscheidungen
neu berechnen. Früheste effektive Zeit gewinnt, Gleichstand deterministisch
nach Schlüssel. Beim Wecken Verbrauch für die Nacht und Gewinner atomar
sichern. Spätere Kandidaten derselben Nacht, auch nach Neuplanung, wecken
kein zweites Mal. Widerruf vor Fälligkeit und belanglose Settings-Änderung
getrennt testen.

Bei Rückkehr aus Hold oder Neustart auch das zurückliegende Fenster prüfen,
bevor alte Einträge entfallen. Für geplanten Beginn T gilt [T,T+60 min).
Nur im Schlafkontext nachholen, auch bei erst jetzt bekannter oder manueller
Zeit. Ende bleibt T+60 min, tatsächlicher Eintritt ist der Nachholzeitpunkt.
Geplantes T separat für den Rampenfortschritt ausgeben. Ab Fensterende
`missed` belegen, niemals ein neues volles Fenster starten. Bereits laufendes
Waking behält seinen Eintritt und endet bei abgelaufener Frist sofort.

## Übergänge und Wiederherstellung (S11–18, S20)

Jede Zeile und jede genannte Alternative bekommt einen synthetischen Test.
Ohne Treffer bleiben Zustand, Episode, Beginn und Frist unverändert.
Schlafknopf = Aus lang, Vorschlafknopf = Helligkeit runter lang.
Knöpfe wirken unabhängig von Zeit, Ort, TV und PC.

| Ausgang | Auslöser | Ergebnis |
|---|---|---|
| awake | Schlafknopf / Vorschlafknopf | sleep bestätigt / pre_sleep bewusst, neue Episode, 45 min |
| awake | Freigabezeit aktiv, TV an, PC aus, eindeutig zuhause | pre_sleep vermutet, neue Episode, 45 min |
| awake | eine Bedingung fehlt oder unbekannt | kein Automatikstart |
| pre_sleep | 45 min abgelaufen | sleep durch Zeitablauf, keine neue Frist |
| pre_sleep | Schlafknopf | sleep bestätigt, 45 min |
| pre_sleep | Vorschlafknopf oder jede erlaubte Interaktion aus #61 §3 | volle 45 min, Beginn und Episode bleiben |
| pre_sleep | PC-an-Flanke / away nach Grace | awake |
| pre_sleep | TV aus / zusätzliches Wecksignal | unverändert |
| pre_sleep | TV oder PC unbekannt | halten, Uhr läuft, Fälligkeit bei Rückkehr prüfen |
| pre_sleep / sleep | gültiger Weckbeginn | waking, gleiche Episode, Ende nach S8 |
| sleep | Schlafknopf | bestätigt, volle 45 min, Schlafbeginn bleibt |
| sleep | Vorschlafknopf | pre_sleep bewusst, neue Episode und neuer Anker erst bei sleep, 45 min |
| sleep | bestätigte Frist endet | Frist einmal verarbeiten, weiter sleep |
| sleep | Lautstärke, Badlicht, Toilette, Flur, TV, PS5, Apple TV | unverändert |
| sleep / waking | erstes gültiges Wecksignal oder away | awake |
| waking | Ende erreicht | awake |
| waking | Schlafknopf / Vorschlafknopf | sleep bestätigt / pre_sleep bewusst, gleiche Episode, 45 min |
| alle | kurz, doppelt, Hold, Release, sonstige unzugeordnete Schlafaktion | nur Tasterfakt |
| alle | Fokus an oder Anwesenheit unbekannt | kein Übergang dadurch |
| awake / pre_sleep | An lang oder Fokus aus | kein Schlafübergang dadurch |

Weckgruppe umfasst Fenster, Terrassentür, Kaffeemaschine, PC wie bisher,
An lang, Fokus aus und einzeln aktivierbare Zusatzsignale. iOS sendet
einmal je Ausschalten des Schlaf-Fokus über P3 an `sleep.flow` den Command
`sleep_focus_off` mit leeren Argumenten und neuer Request-ID. Kein
Fokuspegel. Nur frische Meldungen nach Zustandsbeginn. Zusatzsignale sind
aktive Warmwasserentnahme über Schwelle, Etagentür geöffnet oder aufgeschlossen
und Nintendo Switch aktiv (Anbindung später). Keine Relaispegel. Nur
belegte Flanken aus dem aktuellen Eingang mit passender Epoche und neuer
Identität. Ausfall, erster Stand nach Lücke, verspätete, doppelte oder
retained Meldung bewirken nichts und blockieren nichts. PC-an unverändert,
auch bei Datenlücke. Keine Erweiterung der Vorschlaf-Interaktionsliste.

Jeder Übergang nach awake beendet die Episode. Sofortige erneute Prüfung
ohne Sperrzeit oder neue Flanke kann eine neue Episode mit 45 min starten.
Zeitgleiche Eingänge folgen ADR 0032. Alte Timer-Generationen bleiben wirkungslos.

`sleep.state_view` veröffentlicht Zustand, Qualität, Episode, Herkunft,
Frist und `since_at` konsistent. Nur echter Eintritt setzt den Beginn.
`last_sleep_entered_at` und zugehörige Episoden-ID beim letzten echten
Eintritt in sleep gemeinsam sichern, auch bei erneutem Eintritt in gleicher
Episode. Über awake hinweg behalten. Kein Ersatz für den ersten Anker.
Reset, Parameteränderung und Restore erzeugen keinen Eintritt. Fehlende
Historie bleibt unbekannt. Fabulas Fristen und Herkunft bleiben erhalten.

**Erstinstallation nur in bestätigtem awake ohne laufende Hand-Ausnahme.**
Vor Update und Vorlagenaktivierung prüfen, bei unbekanntem Zustand oder
aktiver Ausnahme verschieben. Übersicht und Schlafseite zeigen bis zur automatischen Übernahme „Umstellung auf 1.2.0 wartet, bis du wach bist“. Alte Daten belegen weder letzten Wiedereintritt
noch den neuen Verbrauchsschlüssel sicher. Daher keine Rekonstruktion einer
laufenden Alt-Episode. Vorher sichern, bei Fehlstart alten Stand mit passender
Konfiguration wiederherstellen. Kein automatisches Wachsetzen. Für spätere
Restarts derselben Version gelten die regulären Restore-Regeln inklusive
Fristen, Verbrauch, offener Verschiebung und Handziel. Keine DB-Migration
als Voraussetzung angenommen.

## Bedienung und Parameter

`somnus.parameters.v1` ist eine explizite Feldliste über bestehenden
Prisma-Werten. Ein Eigentümer pro Wert. Keine parallele Speicherung.

| Gruppe | Inhalt und Pflege |
|---|---|
| Freigabe | `before_workday`, `before_free_day` als lokale Uhrzeiten im Schlafbereich |
| Wecksignale | `hot_water_enabled`, `floor_door_enabled`, `nintendo_enabled` einzeln im Schlafbereich, initial aus bis zur Zuordnung |
| Tagesart | `vacation_pattern` einmal beim gemeinsamen Parametersatz für Tagesart und Plan, Editor unter Mailbox |
| Weckplanung | bestehende Profile, Regeln, Mindestschlaf, Untergrenze, Kalenderregeln und manuelle Intervalle über geprüfte Fachfelder, datierte Laufzeitausnahmen separat |

Prisma validiert serverseitig und zeigt Änderungen vor der Übernahme im
bestehenden Konfigurationsweg. Veraltete Revisionen ablehnen. Quellbindungen,
Berechtigungen, Transport, Maschinenstruktur und Prozessoptionen sind
ausgeschlossen. Kein Schreibrecht und kein neuer Schreibendpunkt für Somnus.
Vorlagen und Weckplanparameter zusammen aktualisieren. Bestehende individuelle
Werte beim Import zeigen und erhalten.

**Mailbox › Kalender** ist die erste Kindroute der neuen Hauptgruppe.
Nur diesen Eintrag registrieren. Bestehende Navigation, Fokusführung,
Designsystem und deutsche Du-Texte gemäß control ADR 0001 und control#17.
Alle aktiven `ha_calendar`-Bindungen nach Binding-ID auflisten, auch mehrere
pro Quelle und solche ohne Status. Bestehende Abfrage `sources/calendar-status`
und `CalendarSourceStatus` gemeinsam verwenden. Qualität, letzter Prisma-Abruf,
gültig bis, Abdeckung und Fehlercode wie unter Quellen. Fehlender Status
bleibt unbekannt. Lade-, Leer- und Fehleransicht trennen. „Quelle bearbeiten“
führt über den bestehenden Objektlink zur passenden Zuordnung unter Quellen.

Ein Listenfeld für alle Muster mit Hinzufügen, Ändern, Entfernen und
Speichern. Hilfetext „Ein Muster sucht im Namen eines ganztägigen Termins.
Der Stern steht für beliebigen Text. Passt ein Muster, ist der Tag frei.
Löschst du alle Muster, erkennt Prisma keine Urlaubs- oder Kranktage mehr aus deinem Kalender. Wochenende und Feiertage bleiben frei.“
Alter Standard `*Urlaub*` wird zu [`*Urlaub*`, `*Krank*`]. Individueller
Altwert bleibt allein, mit Hinweis auf den neuen Standard. Listen auch leer
unverändert übernehmen. Leerraum außen entfernen, ohne Beachtung der
Großschreibung deduplizieren und vergleichen, Treffer mit ODER verbinden.
Leere Einzelwerte, falsche Typen und mehr als 256 Zeichen je Muster ablehnen.
Übernahme erneut ausführen darf nichts ergänzen. Keine Kopie unter Quellen.

## Bau und Nachweis (S21–22)

Nach Review und Go auf einem Zweig in dieser Reihenfolge bauen.

1. Datierte Tagesart, Freigabe, Parameterübernahme und Vorlagen inklusive
   `examples/sleep-templates-v1.json`. Grenzen davor, genau darauf und danach,
   Mitternacht, beide Zeitwechsel, Wechsel des Betriebstags, fehlende Phase,
   Feiertage, mehrere Muster, gültig leer, Fehler mit und ohne Restgültigkeit.
2. Plan und Restore. Unveränderter Drei-Jahres-Vergleich aus #61.
   Separat Laufzeitabweichungen für Handzeit 03:00 am Wochenende, Skip,
   Konflikt, Ausfall, Sommerzeitlücke, Doppelstunde, freie Tage und Mindestschlaf.
   T, T+59:59 und T+60, Hold, Neustart, Kollision, Änderung jeder
   Schlüsselkomponente und Änderung eines fremden Parameters prüfen.
3. P3 und Ereignisfolge, danach Übergänge und Wecksignale. Zwei identische
   schnelle Drücke, Double, Hold/Release, gleichzeitiger Timer, ID-Konflikt,
   verlorene Antwort, Rollback, Überlauf, Cursorwechsel, Snapshot, Restore,
   Resync und retained Eingang prüfen. E6/E10 für Levtos/kaleido#11 und
   Levtos/luma#19 mit synthetischem Leser belegen, einschließlich erneutem
   Schlafeintritt, stabiler Rampe und einmaligem Verbrauch ohne Geräteaktion.
4. Schlafeditor und Mailbox mit Tastatur, schmaler Ansicht, Statusfehlern,
   allen Bindungen, Quelllinks und Speichern samt Neuladen prüfen.
   Privates Importpaket ausschließlich im Codex-Ausgabeordner. Deutscher
   CHANGELOG für 1.2.0. Kein Plugin, M1′, #266, MBO- oder Legacy-Umbau.

Tests je Paket schreiben, erst nach allen Paketen gezielt lokal ausführen,
dazu Lint und Typprüfung. Vollständige Suite in CI. Nur fehlgeschlagene Jobs
erneut starten, maximal drei Versuche. Korrektheit und HA-Stabilität sind
Freigabekriterien. Nach grüner CI und Claudes Build-Abnahme Merge und
Veröffentlichung einschließlich Traber, falls geändert. Benni prüft danach
Installation, reale Gestenzuordnungen und Live-Verhalten separat.
