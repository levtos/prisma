# Prisma 1.3.0 · Gemeinsamer Entwurf

**Zur Prüfung durch Claude und zur Entscheidung durch Benni in #266.**
Basis ist Prisma 06955b3. Dieser PR enthält ausschließlich den Entwurf.
Der [Paketbeschluss](https://github.com/Levtos/prisma/issues/266#issuecomment-7864599712)
grenzt die zehn Issues gegenüber der [Sammlung #284](https://github.com/Levtos/prisma/issues/284) ab.
Prisma berechnet und erklärt Fakten. Luma entscheidet über Licht, Kaleido sendet,
Somnus gestaltet Abläufe. Keine neuen Schreibrechte, keine Änderung an HA,
Traber, alten Integrationen oder Verbrauchern in fremden Repositories.

## Schnitt und Reihenfolge nach dem Go

Jede Zeile ist getrennt prüfbar. Die Reihenfolge schützt insbesondere die
Fehlersuche im unveränderten Schlafablauf und die Abhängigkeit der Lux-Berechnung
vom tatsächlich leuchtenden Bestand. Alle Zeilen gehören zu einer Version.

| Schritt | Änderung und Einstieg im Repository | Nachweis zum Abschluss |
| --- | --- | --- |
| 1 · #290 | PC und Schlaf nach Restore, `runtime.py`, `statemachine.py`, Medien- und Schlafvorlagen | Fehler auf 1.2.0 reproduziert, entscheidender Eingang belegt, dieselbe Folge nach Korrektur grün in `test_restore`, `test_beta_media`, `test_beta_sleep` |
| 2 · #266 | Zentrale Zeitrechnung, Sun2-Bindungen, `dated_rules.py`, `declarative_models.py`, Zeitvorlagen und Gewichtseditor | Jahresvergleich, Zeitwechsel, Ausfall und Konfigurationsprüfung in und neben `test_time_templates`. Altwerte unverändert |
| 3 · #297 | Datierter Kalender, `extensions/wake/{operator,settings,upgrade,day}.py`, Mailbox und Regelauswahl | Sechs Tagesarten und wiederholbare Übernahme in `test_beta_sleep_calendars` und Editortests |
| 4 · #266 und #297 | Schlaf, Weckplan, Simulation, Umstiegsvergleich in `examples/`, `extensions/wake/` und Zustandsautomat | Beide Zeitmodelle isoliert getestet, Grenzen und Verbrauch in `test_beta_sleep_boundaries`, `test_beta_wake` und `test_wake_port` |
| 5 · #277 → #276 → #275 | Ressourcenbindung, Herkunft, Gruppen und Raumvorlagen in Produzenten, Verwaltung und Consumer-Projektion | Wechsel unter Last, Ausfälle, Kalibrierung und Rückfall im Consumer-Test und in Vorlagentests |
| 6 · #278 → #283 | Geordnete Bewegung, Türfolge und Arbeitslicht im Ereignispfad von `runtime.py`, Anwesenheits- und Aktivitätsvorlagen | Reihenfolge, Wiederanlauf und Fristen in `test_presence_templates` und Stromtests |
| 7 · #285 → #279 | Medienvorlagen, `extensions/catalog/interface_upgrade.py` und Verbraucherprojektion | Reproduktion, Gerätewahl, Pause und Identität in `test_beta_media` und Importtests |
| 8 · Paket | Zusammenspiel, Vertragsdokumentation, Versionsdateien und `CHANGELOG.md` gemeinsam | Bestandsimport und neuer Aufbau, vollständige Release-CI, Build-Review durch Claude und Abnahme vor Merge und Veröffentlichung |

Die Backend-Pfade sind relativ zu `src/core_contracts/`. Neue Regelarten über
die bestehenden Steckplätze registrieren. Die Zeitrechnung ist eine gemeinsame
reine Funktion unterhalb der Erweiterungen. Der Kern importiert keine Kartusche.
Neue Typversionen mit geänderter Wertemenge erhalten explizite Bindungen und
eine geprüfte Übernahme. Importe, gespeicherte Definitionen und bereits laufende
Instanzen gehören zum Testumfang, ein Vorlagentausch allein genügt nicht.

## 1 · Fehler zuerst eingrenzen

**#290.** Der Verlauf im Auftrag belegt wechselnde Leistung bei gleichbleibendem
PC-Wert. Ein gleichbleibender Wert beweist keinen ausgefallenen Rechenlauf.
In [device.pc_state](../examples/media-templates-v1.json) wählt `first_usable`
zuerst den Host mit `host_grace`. Auch ein gültiges Nein gewinnt vor Watt.
Erst danach greift der zustandsbehaftete Watt-Vergleich. Das erklärt einen
möglichen Verlauf, noch keine Ursache auf der Installation.

1. Vor dem Umbau dieselbe synthetische Folge kalt, durchgehend und über Restore
   fahren. Für jeden Schritt Quelle, Bindungsrevision, Eingangsqualität,
   Frist, gewählten Zweig, Auswertungs- und Publikationsfolge vergleichen.
   Im zulässigen Diagnosebeleg gezielt den ersten abweichenden Schritt suchen.
   Ein erneutes Rechnen ohne Wertwechsel ist von einer fehlenden Zustellung zu trennen.
2. Host gültig an/aus, fehlend, gehalten und nach Fristablauf mit Watt unter,
   zwischen und über den konfigurierten Schwellen kreuzen. Bei unbrauchbarem Host
   muss der Watt-Zweig nach Ablauf auch ohne weiteren Hostwechsel übernehmen.
   Bei gültigem falschem Host zuerst Zuordnung und Normalisierung prüfen.
   Nur die belegte Ursache korrigieren. Kein globaler Tausch der Fusionspriorität.
3. Über `device.pc.power` hinaus `media.pc.state`, `media.pc.session` und das
   Wecksignal verfolgen. Unabhängig davon frischen langen Bettdruck nach Start
   bis Vor-Schlaf und Schlaf prüfen, einschließlich Freigabe, Frist und neuer
   PC-Flanke. Alte Betätigung beim Start darf nichts auslösen. Getrennte
   Ursachen getrennt belegen. Die Annahme über fehlende Live-Verbraucher bleibt
   bis zum Abgleich der tatsächlichen Bindungen offen.

## 2 · Tagesphase M9.2

Verbindlich sind [Freigabe](https://github.com/Levtos/prisma/issues/266#issuecomment-7740721768),
[Rechnung](https://github.com/Levtos/prisma/issues/266#issuecomment-7740724795)
und [CSV 2027](https://github.com/Levtos/prisma/issues/266#issuecomment-7740725328).
Eine neue Version von `day.phase` liefert Detail, Hauptphase, Betriebstag,
Beginn, nächste Grenze, Modell- und Parameterrevision sowie Qualität und Grund.
Für HA zwei getrennte neue Projektionen vorsehen. Der alte Sensor behält seinen Katalog.

| Hauptphase | Detail-IDs in Reihenfolge |
| --- | --- |
| Morgen · `morning` | `early_morning`, `morning`, `late_morning` |
| Tag · `day` | `forenoon`, `midday`, `afternoon`, `late_afternoon` |
| Abend · `evening` | `early_evening`, `evening`, `late_evening`, `early_night` |
| Nacht · `night` | `night` |

Jede Zelle beginnt bei der genannten Phase und läuft zyklisch in Tabellenreihenfolge.
Die 36 Teile sind exakte Vorgaben. Nur die Anteile werden gerundet angezeigt.

| Form | Aufgang bis Untergang | Untergang bis nächster Aufgang |
| --- | --- | --- |
| Sommer | Frühmorgen · 110 / 111 / 110 / 111 / 126 / 142 / 72 / 71 / 142 | Spätabend · 89 / 89 / 267 |
| Übergang | Morgen · 1 / 1 / 1 / 1,2 / 1,4 / 0,7 / 0,7 | Abend · 1 / 1 / 1 / 2,6 / 1,4 |
| Winter | Vormittag · 188 / 126 / 157 | später Nachmittag · 54 / 54 / 108 / 107 / 108 / 354 / 61 / 61 / 62 |

**Zeitbasis.** Sun2-Aufgang und -Untergang jeweils für gestern, heute und
morgen über logische Quellen mit Datum und Zone normalisieren. Beim Tageswechsel
neu zuordnen. Fremdes Datum, fehlender Offset, unmögliche Reihenfolge,
abgelaufene Gültigkeit oder widersprüchliche Stände dürfen keine Grenze liefern.
Frische der Quellmeldung und Zeitpunkt des Sonnenereignisses getrennt beurteilen.
Pro Strecke [A,B) in UTC liegt der Beginn bei
`A + (B − A) × Summe der vorherigen Teile / Streckensumme`.
Frühmorgen im Übergang und alle drei Wintermorgen stammen aus der vorherigen
Nacht, die anderen Grenzen aus Tag und Folgenacht. Keine Rundung vor der Anzeige.

Für das lokale Datum D die Sonnendeklination um 12 Uhr UTC berechnen
(Vorschlag Astral, Julianisches Jahrhundert und Sonnen-Deklination wie in der
Referenz nachprüfen). `s = clamp(δ / 23,44°, −1, 1)`.
Pro Beginn die UTC-Zeitpunkte `U + abs(s) × (G − U)` mischen, G bei s ≥ 0
Sommer, sonst Winter. Kein Mischen von Uhrzeiten oder Gewichten. Letzter
erreichter Beginn zählt, Ende exklusiv. Der nächste Frühmorgen verwendet
das Gewicht von D+1. Kalenderprofil und Weckzeit ändern diese Rechnung nie.

**Laufzeit.** Grenzen je Datum, Quellenstand und Konfigurationsrevision einmal
berechnen. Bei Änderungen invalidieren, nächste Grenze, Quellenablauf und lokalen
Tageswechsel über die vorhandenen Fristen einplanen. Nur die zum Beweis des
aktuellen Intervalls nötigen Anker verlangen. Um 01:00 können frühe Nacht oder
Nacht noch zu gestern gehören. Untergang gestern und Aufgang heute genügen für
diese Nachtgrenzen mit gestrigem Gewicht und für den heutigen Frühmorgenbeginn.
Kein Zwang zu vorgestern oder einem gespeicherten alten Phasenwert.
Fehlt ein notwendiger Anker, bleiben die betroffenen Aussagen unbekannt mit
Ursache. Automatisch bei gültiger Meldung neu rechnen. Keine geschätzte Live-Phase.

**Prüfung vor Übernahme.** Sun2 liefert keinen ganzen Jahreslauf. Für die
Validierung getrennt eine lokale astronomische Jahresreihe am konfigurierten
Standort und in der Installationszone erzeugen. Nur serverseitig, keine
Standortdaten in Export, Diagnose oder Repository. Eine fehlende Grundlage
für die Prüfung sichtbar melden. Keine Übernahme eines ungeprüften Entwurfs.
Beide Wege nutzen dieselbe Teilungsfunktion. Die Jahresreihe ersetzt nie Sun2.
Prüfung außerhalb der HA-Ereignisverarbeitung, begrenzt auf einen Lauf je Entwurf.
Alle Werte endlich und positiv, freie Summen, strikte Folge und jede Dauer
mindestens 30 Minuten als Vorgabe, einschließlich letzter Nacht bis zum nächsten
Frühmorgen. Prüfstand an Eingaben, Jahr, Zone, Standortrevision und Modell
binden, bei Änderung verwerfen. Fehler mit Tag, Phase und Dauer zurückgeben.
Standard wiederherstellen lädt alle 36 Werte zur erneuten Prüfung. Gültiger Stand
bleibt bis zur bestätigten Übernahme und über Neustarts und Updates erhalten.
Die interaktive Jahresvorschau folgt mit #295.

**Abnahme.** Alle 365 CSV-Zeilen unabhängig als Referenz lesen, nicht aus
der zu prüfenden Funktion erzeugen. Mit ungerundeten astronomischen Eingängen
alle 4.380 Beginne einzeln auf ±1 Minute prüfen. Ortszeiten nach Mitternacht
auf den Folgetag legen. Am 21. Juni 05:15 und 00:48 am Folgetag, am
21. Dezember Vormittag 08:33. Zusätzlich 366 Tage 2028 mit 29. Februar,
Jahresrändern, jeweils beiden Zeitwechseln in Europe/Berlin, jeder Grenze
unmittelbar davor, darauf und danach. Keine Lücke oder Doppelbelegung in UTC.
Sun2 fehlt, veraltet, verspätet, falsches Datum, Erholung ohne Neustart und
Nachtstart mit reduzierten Ankern testen. Bei 110 → 120 Sommerteile wächst
der Frühmorgen, der Untergang bleibt fest. Null, zu kurze Phase, abgebrochene
Prüfung und konkurrierende Änderung lassen die gültige Revision unangetastet.

## 3 · Eine Tagesart je lokalem Datum

[Somnus §§3, 9, 10 im PR #1](https://github.com/Levtos/somnus/blob/41dfdab4d968b4746c1014fba8e6b40582bb4c3c/docs/lastenheft-somnus-ux.md)
und [Prisma-UX §§5.4 und 7](ux/lastenheft-prisma-ux.md) bestimmen Verhalten und Texte.
Benni hat die Reihenfolge bei mehreren Treffern für diesen Entwurf bestätigt.

| Vorrang | Tagesart | Beleg |
| --- | --- | --- |
| 1 | Abwesend · `absent` | eigene Liste, anfangs leer |
| 2 | Krank · `sick` | Vorgabe `*Krank*` |
| 3 | Urlaub · `vacation` | Vorgabe `*Urlaub*` |
| 4 | Feiertag · `holiday` | lokaler Feiertagskalender |
| 5 | Wochenende · `weekend` | Samstag oder Sonntag |
| 6 | Arbeitstag · `workday` | kein vorrangiger Treffer bei vollständiger Grundlage |

`day_context_at` führt heute freie Daten per Mengenüberschreibung zusammen.
Künftig liefert die Funktion je D alle Gründe, den Gewinner, Arbeits-/Freistatus,
Abdeckung und Gültigkeit. Manuelle freie Intervalle bleiben frei, Vorschlag
zur Einordnung unter Urlaub mit getrenntem Grund „Von dir eingetragen“.
Den bisherigen Werktag separat erhalten. Bestehende Projektionen behalten ihre
bisherige Semantik. Kein Kalendereintrag verändert den Anwesenheitsort.

Nur ganztägige MBO-Hauptkalendertermine mit `Start ≤ D < Ende` zählen für
die drei Listen. Normalisierung und Sternvergleich aus 1.2.0 gemeinsam nutzen.
Alle Treffer über Terminreferenz und Musterreferenz erklären, ohne Termintitel.
Feiertage und Wochenende unabhängig ermitteln. Erfolgreich leer zählt, ein Fehler
nur mit noch gültigem passendem vollständigem Altstand. Bei fehlender Abdeckung
oder Ablauf bleibt das Ergebnis offen, wenn ein fehlender Treffer es ändern
kann. Ein bestätigtes Abwesend bleibt Sperre. Eine spätere Lücke entwertet
heute nicht. Dieselbe Auswertung für heute, morgen, Regelprüfung und Plan,
auch am Monatsrand und für alle 31 Tage eines Monats.

**Übernahme.** Alte Einzelwerte und Listen genau einmal anhand der Schemaversion
lesen. Normalisierte Vorgaben nach Urlaub bzw. Krank, übrige eigene Muster
nach Urlaub. Einmaliger, über Neustart nachvollziehbarer Hinweis auf diese
Zuordnung ohne Wartesperre. Leere Listen bleiben leer. Keine neuen Vorgaben
in Bestandslisten mischen. Vollständigen alten Stand für Rückkehr erhalten.
Import, Wiederholung, Duplikate, mehrere Treffer, stündliche Termine,
exklusives Ende, drei Wochen Abwesenheit und den ersten Folgetag testen.

**Regeln.** Sechs einzeln wählbare Tagesarten mit Wochentag und bisherigen
Bedingungen kombinieren. Erste aktive passende Regel in gespeicherter Reihenfolge
gewinnt. Gemeinsame Freiregel gilt weiter für Wochenende, Feiertag, Urlaub
und Krank. Bisherige Filter wie `on_holiday` anhand ihrer bisherigen Wirkung
prüfen und bei fehlender Gleichwertigkeit erhalten. Vorher/nachher je Datum
vergleichen. Abwesend unterbindet jedes automatische Wecken und jeden neuen
automatischen Vor-Schlaf, selbst bei Urlaub, gesetzter Regel oder fehlender
Anwesenheitsmeldung. „Kein Wecken – du bist nicht zu Hause“.

## 4 · Zeitmodell wechseln, Handzeiten erhalten

**Übergang.** Die neun Werte in [der alten Vorlage](../examples/time-templates-v1.json)
sind `early_night`, `late_night`, `early_morning`, `forenoon`, `midday`,
`afternoon`, `late_afternoon`, `evening`, `late_evening`. Auch gleichnamige
Intervalle verschieben sich. Deshalb bleibt jede Altbindung auf ihrer bisherigen
Quelle und Berechnung. Keine Rückübersetzung 12 → 9. Kein automatischer Wechsel
zwischen alter HA-Integration und Prisma. Nur M9.2 hat die neue zentrale Rechnung.

| Verbraucher | Umstieg und Rückkehr |
| --- | --- |
| Klima | Alte Quelle bis Phasenbedingungen und einmaliger Vorwärmimpuls nach Nachtstart geprüft sind |
| Medien und Bestandslicht | Je Regel bzw. Szene alte und neue Zeitfenster vergleichen, getrennt umstellen. Luma liest direkt die neue Version |
| Rollo | Zeitregeln einzeln prüfen. Tageslicht und Sichtschutz an Sonnenstand oder gemessene Helligkeit binden |
| Steckdosen | Aliase und Vollständigkeit des Katalogs vor Umschaltung testen |
| Alter Schlafablauf | Bleibt auf alter Quelle bis zu seiner eigenen Umstellung |
| Prisma-Schlaf und `daily.window` | Neue Vorlagen referenzieren zentrale Grenzen. Alte Kurvenkopien, `work_phase`, `other_phase`, `end_phase` und `late_night` im Entwurf einzeln ausweisen |
| `simulation.state` | Phasenabhängige Bedingungen explizit auf Betriebstag und neue Grenzen beziehen. Dunkelheit separat messen. Kein Ausbau von #282 |

Vor Aktivierung Referenzliste aus Definitionen, Parametern, gespeicherten
Instanzen, Exporten und Projektionen erstellen. Unbekannte externe Nutzer bleiben
auf dem alten Kanal. Vergleich für Winter, Sommer, Übergang und Nacht angeben.
Ohne eindeutige Entsprechung, insbesondere bei `late_night`, Zuordnung im
Editor verlangen. Zusammengehörige Bindungen als eine geprüfte Revision
aktivieren. Zurück durch Reaktivieren der vorherigen Revision samt alter Quelle.
Altfixture `tests/fixtures/day-phase-legacy-2026-2028.csv` weiter prüfen.
Kein automatisches Löschen nach Veröffentlichung.

**Schlaf und Wecken.** [Somnus-Bestand](beta/bereich-4/somnus-1.2.0.md)
fortführen. In `day.py` die Phasenliste und in `Machine.prepare` die
Namensheuristik im neuen Pfad durch datierte Grenzen ersetzen. Schlafnacht
beim Eintritt festhalten. Das Weckdatum D bleibt während des Fensters fest.

1. Datierte Handzeit oder manuelles Auslassen zuerst auflösen. Eine bestätigte
   Handzeit um 03:00 bleibt auch bei Abwesend, Kalenderfehler, Konflikt, fehlendem
   Schlafbeginn und nach Restore exakt erhalten. Keine Untergrenze und kein
   Mindestschlaf. Lücke ablehnen, Doppelstunde erstes Vorkommen. Widerruf
   stellt den aktuellen Plan her.
2. Automatischer Vor-Schlaf ab konfiguriertem Beginn vor D bzw. auf D bis
   **exklusiv Beginn Morgen auf D**. Kein Start bei unbekannter Phase, fehlender
   Freigabe, fehlendem sicherem Zuhause oder Abwesend. Kein Abbruch einer
   laufenden Episode wegen fehlender Phase. Tasten bleiben bedienbar.
3. In `operator.automatic_plan` pro Weckdatum statt einer globalen Uhrzeit
   den Beginn Frühmorgen auf D aus Schritt 2 verwenden. `wake_floor` entfällt
   als Schreibfeld. Altwert im Vergleich ausweisen. Vorschlag für fehlende
   oder veraltete Grenze **06:00 Ortszeit** als bisherige Schutzgrenze nur für
   automatische Zeiten. Grund und wirksame Grenze liefern. Für Daten außerhalb
   der Sun2-Reichweite ausdrücklich vorläufig kennzeichnen und bei Eintreffen
   neu planen. 05:55 bleibt bei bestätigtem früherem Frühmorgen möglich.
4. Freier Tag berücksichtigt Mindestschlaf ab erstem tatsächlichen Schlaf in
   verstrichener UTC-Zeit. Verschobene Ziele mit Ursprungsdatum erhalten.
   Nur zu Hause aus bestätigtem Schlafkontext wecken. Vorhandenes Nachholfenster,
   Verbrauch je Schlafnacht und laufende Fristen bleiben erhalten. Wiederkehr
   von Sun2, Tageswechsel und Restore erzeugen kein zweites Wecken.

Testfälle verbinden fehlenden Kalender mit Handzeit, Abwesend mit Urlaub,
05:55 mit und ohne gültige Grenze, die letzte Sekunde vor Morgen mit dem
exakten Wechsel, Schlaf über Mitternacht und erneute Planung nach Verbrauch.

## 5 · Lichtressourcen, Gruppen und Raumhelligkeit

Maßgeblich sind [Luma §§6.1, 7, 11.3](https://github.com/Levtos/luma/blob/21cb3dce4c5e16865601461eb68ab42951b06eab/docs/design-luma.md)
und [Baufolge §3](https://github.com/Levtos/luma/blob/21cb3dce4c5e16865601461eb68ab42951b06eab/docs/umsetzungsplan-luma.md).
P-A liefert die Fakten für L1, Bewegung und Bedienung folgen für L2, Medien
für L3. Die Abnahme des Kaleido-Eingangs und der Sendewege bleibt separat.

**#277 · K8.** Ein logischer Ressourcenvertrag bündelt Zielreferenz, Ist,
Fähigkeiten und Herkunft. Gemeinsamer Schlüssel aus Ressourcen-ID und
Bindungsrevision. Nur der autorisierte Zielauflöser erhält das physische Ziel.
Im Entwurf Ziel und Beobachtungsquelle gemeinsam validieren. Beim Übernehmen
gesamte Bindung atomar veröffentlichen, alte Beobachtungen und Zuordnungen
entwerten. Bis zum ersten passenden Stand Ist und Herkunft unbekannt.
Verspätete Meldungen der alten Revision verwerfen. Ein Leser sieht in einer
Publikation nie das neue Ziel mit altem Ist. Veraltete Zielrevision bei
Auflösung ablehnen. Wechsel, Abbruch, Rückwechsel und paralleles Lesen testen.

- Ist trägt Beobachtungskennung, Beobachtungszeit, Erreichbarkeit, Feldqualität
  und Gültigkeit. Herkunft über den vorhandenen Herkunftspfad mit `origin`,
  `producer_id` und Kennung **und** Zeit genau der zugeordneten Beobachtung
  verbinden. Neuauswertung und Restore erzeugen keine neue Handänderung.
  Bei fehlender Zuordnung bleibt Herkunft unbekannt. Tests für manuelle
  App-Änderung, bestätigte Automatik, alten manuellen Stand nach Reset und
  neue manuelle Änderung mit gleichem Wert.
- Lichtprofil mit An/Aus, Helligkeit, aktivem Farbmodus, Farbe bzw. Kelvin,
  unterstützten Modi, Kelvin-Grenzen und eigener Überblendfähigkeit.
  Reine Schalter bleiben verwertbar. Nicht anwendbar, teilweise unterstützt,
  unbekannt und unerreichbar unterscheiden. Bei fehlendem Ist keine
  Handlungsgrundlage, bei unklarer Herkunft bleibt die Lampe in Luma geschützt.
- Der Nachtrag zu Umbra in #277 nutzt denselben Vertrag mit Rollo-Profil für
  Position (0 % zu, 100 % offen), Ruhe/Fahrt, Richtung und Bereitschaft
  samt Zeit und Qualität. Kein eigener Sendeweg und keine Rolloentscheidung.

**#276.** Gruppe mit stabiler ID, Anzeigename und eindeutigen logischen
Lampenreferenzen. Leere, doppelte, fehlende oder typfremde Mitglieder beim
Speichern ablehnen. Gruppen dürfen sich überschneiden. Pro konsistenter
Publikation An-, Aus-, unbekannte und erreichbare Mitglieder zählen. Alle
bzw. keine nur bei vollständigem Beleg, teilweise bei mindestens einem
belegten An und Aus, sonst unbekannt. Erreichbarkeit separat vollständig,
teilweise oder keine mit ausgewiesenen Unbekannten. Ausfall mindert Qualität
und nennt betroffenes Mitglied. Consumer-API, Umbenennung ohne Referenzbruch,
Ausfall und Wiederkehr prüfen.

**#275.** Je Messquelle eigene Schwellen, Glättung und Einmessdaten.
Luma misst ein, Benni übernimmt den geprüften Datensatz in der Verwaltung.
Je Quelle und Lampe bzw. Gruppe die gemessenen Lux-Beiträge nach Helligkeit
hinterlegen. Zwischen belegten Stützstellen linear interpolieren, außerhalb
keine erfundene Extrapolation. Nur passende Gruppenmessung für denselben
Leuchtzustand verwenden. Jede leuchtende Lampe genau einmal abdecken.
Unvollständige oder mehrdeutige Abdeckung, unbekanntes Ist und fehlende
Einmessung als Qualitätsgrund ausgeben und nächste geeignete Quelle prüfen.

| Raum | Berechnung und Übergang |
| --- | --- |
| Wohnbereich | Wandtablet → Wohnzimmer → außen. Innen `max(0, Messwert − Lampenbeitrag)`. Unter 40 lx sofort dunkel, über 90 lx fünf Minuten lückenlos hell. Dazwischen bisherigen belegten Zustand halten |
| Außenrückfall | Ohne Lampenabzug. Winter 250/400, Frühling und Herbst 350/500, Sommer 400/550 lx. Rückfall und Grund ausweisen |
| Flur | Eigener Lux-Wert und eigene Dunkelheitsvorlage, unter 100 lx dunkel. Unabhängig vom Wohnbereich und Außenwert |
| Bad | Immer dunkel als ausdrückliche Raumregel |

Alle fachlichen Schwellen und Zeiten editierbar. Helligkeitsfrist bei
Unterbrechung, Quellenwechsel oder unbelegter Neustartlücke neu beginnen.
Ohne belegten Anfang im Zwischenbereich oder ohne nutzbare Quelle unbekannt.
Rollostand nur als Erklärung. Die 15 Minuten Mindestbrenndauer gehören Luma.
Tests mit konstantem Tageslicht und zugeschalteten Lampen, überlappenden Gruppen,
fehlender Kalibrierung, 4:59/5:00, Rückfall, Rückkehr und Totalausfall.

## 6 · Ereignisse und Anwesenheit

**#278.** Flurbewegung als aktuelles Ja/Nein mit Zeit und zusätzlich jede
bestätigte steigende und fallende Flanke vor einer Zusammenfassung von
Zuständen erfassen. Eigener begrenzter Strom nach `Runtime.read_buttons`,
ohne das Format `button.events.v1` zu ändern. Je Ereignis logische Quelle,
Kennung, Epoche, Sequenz, Beobachtungszeit, Flanke und Gültigkeitsende.
Ohne Cursor nur aktuellen Kopf liefern. Sonst lückenlos aufsteigend in
Seiten bis 64, Cursor hinter letztem gelieferten Ereignis. Abgelaufenes
Ereignis, Lücke oder Epochenwechsel ergibt `resync_required`. Neu am Kopf
mit aktuellem Zustand beginnen. Keine alten Flanken nachspielen. Duplikate
über Kennung ausschließen. Bei Überlast Lücke melden, HA nicht blockieren.

| Beleg in zeitlicher Folge | Ergebnis |
| --- | --- |
| Bewegung innen → Etagentür geöffnet | Kandidat, angelehnt genügt nie |
| Danach geschlossen | Auf nachgewiesene Bewegungsfreiheit am Flursensor warten. Frühester Beginn der zwei Minuten ist das Schließen |
| Bewegung nach Öffnung, erneutes Öffnen oder neuere Ankunft | Laufenden Weggang verwerfen. Ein neuer Versuch braucht eine belegte Folge |
| Zwei Minuten durchgängig keine Bewegung bei geschlossener Tür | „Wohnung verlassen“ mit Eintrittszeit, Beobachtungsbezug und Ordnung veröffentlichen |
| Neuere bestätigte Ankunft oder Bewegung nach erneuter Türöffnung | Rückkehr mit eigenem Beleg veröffentlichen, vorherigen Weggang aufheben |

Beobachtungszeit und bei Gleichstand nachweisbare Quellfolge vergleichen.
Verspätete ältere Ankunft gewinnt nie. Bei unklarer Reihenfolge, Datenlücke
oder Neustart ohne Kontinuitätsbeleg keinen Weggang erfinden. Bestätigten
Weggang bis zur neueren Rückkehr erhalten, auch bei unbekanntem Ort.
Frist, Zustand und verarbeitete Position konsistent sichern. `presence.arrival`
und Ort bleiben eigenständig. „Wohnung verlassen“ ist kein Beleg für
„wirklich weg“. Nachleuchten und Ausnahmerücksetzung gehören zu Luma.
Replay mit zwei schnellen Flanken, Duplikat, Überlauf, offener Tür,
Rückkehr bei 119 Sekunden, Ablauf bei 120 Sekunden, alter Ankunft und
Neustart vor bzw. nach Bestätigung.

**#283.** Homeoffice aus Signal, bestätigtem Zuhause und Werktag bilden.
Bei fehlender entscheidender Aussage unbekannt. Arbeitslicht ist ein
einziger persistenter Modus. Ein neuer Druck der zustandslosen HA-Taste
schaltet um, Raumtaster „an“ lang aus #281 setzt aktiv. Raumtaster „aus“
ändert den Modus nicht. Beenden durch erneuten Knopfdruck, Schlafbeginn,
Wechsel zu den Eltern oder wirklich weg. Kein Zeitlimit. Bestätigtes Ende
gewinnt bei gleichzeitigem Start. Letzte verarbeitete Kennung und Modus
gemeinsam sichern. Alter Helferstand beim Verbindungsaufbau löst nichts aus.
Alle Enden, mehrfaches langes Drücken, drei Stunden ohne Ende, schneller
Weggang allein und Neustart prüfen. Keine Schreibaktion aus Luma.

## 7 · Eine führende Medienquelle

**#285.** [Die zweite Vorlage](../examples/interface-templates-b22.json)
liest TV-Power, aktives TV-Gerät und HomePods-Wiedergabe. Bei TV an enthält
die Abbildung nur `ps5`, `appletv` und `other`. Weder PC noch Nintendo
sind eigene Ergebnisse. `device.appletv_active` ist kein direkter Eingang.
Die ältere [Auswahltabelle](beta/bereich-5/A1.md) und importierte Typversionen
getrennt prüfen. Vor Korrektur mit anonymisierten Zustandsfolgen TV-Power,
Quellenname, Katalogtreffer, normalisierten Geräteschlüssel, Gültigkeit,
aktive Bindung und resultierenden Zweig verfolgen. Fehlende Zuordnung,
abweichende Schreibweise, unbrauchbares Signal und fehlende Neuberechnung
einzeln reproduzieren. Fehler am ersten belegten Bruch beheben und dieselbe
Regression gegen Bestandsimport und frische Vorlage prüfen.

**Vorgeschlagene Auswahl für die neue Version.** Belegtes aktives Bildgerät
vor reiner Tonausgabe. Apple TV bei bestätigter Wiedergabe oder Pause am TV
bleibt führend, auch mit HomePods-Ton und unklarem separatem Aktivsignal.
Bei fehlender Quellenzuordnung nur eindeutige frische Wiedergabeevidenz
am aktiven TV verwenden. Bestätigte andere Bildquelle nicht überschreiben.
PS5, Nintendo, Apple TV, TV selbst und PC getrennt ausweisen. Ohne aktiven
TV eigenständige PC-Wiedergabe und reine HomePods-Musik berücksichtigen.
Bei konkurrierenden eigenständigen Quellen ohne belegte Führung Konflikt
ausweisen. Unbekannte entscheidende Eingänge bleiben unbekannt. Nur bei
belegter Inaktivität aller relevanten Quellen `none`. Kein Ausweichen auf
eine nachrangige Quelle bei unklarer Führung. Luma trifft keine zweite Wahl.

**#279.** Vorhandene Gerätezustände auf `playing`, `paused`, `idle`
(gestoppt) und `off` prüfen. Ein fehlendes Spielsignal belegt keine Pause.
Pro Quelle und für die gewählte Quelle aus derselben Publikation Zustand,
Qualität, Sitzungskennung und opaken quellenspezifischen Titelschlüssel
liefern. Zusätzlich „führende Quelle pausiert“ als eigene Ableitung.
Bei fehlender Führung keine bestätigte Pause, bei unklarer Führung unbekannt.
Die fünf Sekunden Pause-Licht liegen bei Luma.

Sitzung bei neuer Wiedergabe nach Ende wechseln. Pause und Fortsetzen sowie
Restore mit bestätigter Kontinuität behalten die Kennung. Titelwechsel
unabhängig erkennen. Persistente zufällige Referenzen aus dem lokalen Katalog
für alle Quellarten, keine Rohtexte im Schlüssel. Menü je Quelle als stabiler
eigener Eintrag bei bestätigtem Menü wie `ps5_menu`. Bei fehlender Evidenz
keinen Titel oder Menüstatus erfinden. Testmatrix je Gerät mit Pause,
Fortsetzen, Stopp, Aus, fehlender Unterstützung, Quellenwechsel, zwei Titeln
derselben Klasse, Menü und Wiederanlauf. Apple TV mit HomePods und reine
HomePods-Musik getrennt testen. Ein Abend mit durchgehend korrekter Zuordnung
bleibt nach Auslieferung als Live-Nachweis für #285 offen.

## Bedienung, Betrieb und Übergabe

- In `frontend/src/features/contracts/ContractParameters.tsx` und bestehenden
  Schema- und Referenzeditoren Formen, Teile, abgeleitete Anteile, Gruppen,
  Mitglieder und Messparameter anbieten. Dezimalkomma zulassen. Bei Null
  „Diese Phase braucht Zeit – gib eine Zahl größer als null ein.“
- `MailboxCalendar.tsx` führt die drei Listen mit Hinzufügen, Ändern,
  Entfernen und Hinweis vor dem Leeren. „Ein Stern steht für beliebigen Text.“
  `WakePlanningDialog.tsx` zeigt Auswahl, wirksame Grenze und Grund aus Prisma.
  „Ich kann den Tag nicht prüfen – sieh dir die Kalenderquelle an.“
  Keine zweite Musterpflege, eigene Seite, neue Shell oder Handyansicht.
  Tastatur, sichtbarer Fokus, Feldfehler, Abbrechen und Konflikt bei veralteter
  Revision im vorhandenen Editor prüfen.
- Lokale Tests auf betroffene Module und Vertragsgrenzen begrenzen.
  Importgrenzen, Format, Typen und Lint mitprüfen. Verbraucher lesen
  konsistente Revisionen mit Qualität und Zeit. Keine neuen zyklischen
  HA-Abfragen. Ausfälle, Lücken und Rückstau sichtbar halten. Messwerte sind
  Ziele. Keine echten Entitätskennungen, Titel, privaten Daten oder Geheimnisse
  in Fixtures, Logs und Berichten.
- Vor der Freigabe den kompletten Pfad von 1.2.0 mit unveränderten Altbindungen,
  bewusster Übernahme und Rückkehr zur vorherigen Konfiguration durchspielen.
  Bei einer erforderlichen Datenmigration Sicherungsbedarf in #266 klären.
  Keine direkten Datenbankeingriffe. Für #290 und #285 Ursache, roten und
  grünen Nachweis sowie getrennte Live-Prüfung dokumentieren.
- Jetzt endet der Auftragsschritt mit dem Design-PR und Bericht in #266.
  Nach Claudes Review und Bennis Go dort folgt der Bau. Vor dem gemeinsamen
  Release 1.3.0 vollständige Pflichtprüfungen, deutscher Changelog, Claudes
  Build-Review und Bennis Abnahme. Live bestätigt Benni gesondert.
