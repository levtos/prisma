# Netflix im Apple-TV-Titelkatalog

Design zu [#268](https://github.com/Levtos/prisma/issues/268) · Variante A. Maßgeblich sind der bestehende Katalog `media.appletv_titles` und der Vertrag `media.appletv.title_class`. Aus [Title Resolver v0.4.4](https://github.com/Levtos/title_resolver/blob/v0.4.4/docs/prisma-netflix.md) übernehmen wir Qualitätsregeln und Testdaten. Kein weiterer Katalog, Vertragstyp, Netzwerkzugriff oder Import von Verlauf.

## Auswahl vor jeder Katalogwirkung

Die Apple-TV-Vorlage bindet optional den HA-Player `media_player.title_resolver_netflix` und dessen erwartete lokale Apple-TV-Referenz an denselben Gerätebereich. Die Katalogkartusche entscheidet vor der Auswertung schreibender Regeln. Zwei Lookups als Argumente von `first_match` könnten beide schreiben.

| Kontext | Ausschließlich zulässiger Weg |
|---|---|
| Keine Bindung oder andere aktive App | Bestehender nativer Pfad einschließlich Zählung. Späte Netflix-Ereignisse verwerfen |
| Netflix mit Bindung, lokale App oder Referenz unsicher, falsches Gerät, Quelle fehlt | Unbekannt mit Grund, kein Rückfall auf alte native Titel |
| Eindeutiges Ende | Netflix-Kontext verwerfen, Titel nicht anwendbar |
| Neue gültige Beobachtung in derselben Sitzung | Einen ID-Kandidaten aufnehmen und seine effektive Zuordnung auswerten |

Ein zusammengehöriges HA-Ereignis liefert ID, Titel, Qualitäts- und Zeitfelder. Keine Mischung aus zwischengespeicherten Attributen. Lokaler Player, App und laufende Sitzung müssen dazu passen. Bei Wechsel, Stopp, Lücke oder Neustart bisherigen Bezug verwerfen und einen neuen Live-Beleg verlangen. Ältere oder doppelte Belege dürfen die aktuelle Folge nicht ersetzen oder auffrischen.

- Erforderlich sind `provider=netflix`, `reference_app=netflix`, passende Referenz, plausibler lokaler Wiedergabestatus, `playback_state=playing`, `attribution=exclusive_profile_correlation`, `title_identity=observed`, `current_title_quality=partial_evidence`, positive numerische Content-ID, Titel und erfolgreicher Abruf. Zulässige `title_evidence` sind `accepted`, `accepted_on_entry` und `bookmark_progress`.
- `observed_at` muss zur aktuellen Sitzung gehören und noch gültig sein. `last_successful_poll` belegt nur den Transport. Ein älteres `history_date` ist bei Fortsetzung möglich. Fehlende oder widersprüchliche Zeitbasis, Konflikt, stale, unknown, ausstehende Attribution oder Pollfehler verhindern eine neue Zuordnung. Gründe einschließlich `title_reason` erhalten. Restore, Snapshot, `input_restored`, `restored` und `assumed_state` sind nur Ausgangsstände.
- Held, Pause, Werbung, reine Ergänzung und unveränderte Meldung erzeugen weder Beobachtung noch Zeitverlängerung. Eine gehaltene Anzeige bleibt entsprechend markiert. Profilkorrelation bleibt vorläufig, auch bei vollständiger Katalogzuordnung. Kein Gerätebeweis und keine erzwungene Klasse Normal.

## Aufnahme ohne Zähler

[Hierarchie-Lookup](../../src/core_contracts/extensions/catalog/catalog_hierarchy.py) ermittelt bereits Eintrag, Master, Abhängigkeiten und Konfigurationshinweis und ruft anschließend [offer](../../src/core_contracts/extensions/catalog/catalog_playback.py) auf. Der bisherige Abschluss legt den Master mit Zähler null an und erhöht den Kindzähler. Ein bloßes Unterdrücken des Abschlusses würde auch die Aufnahme verlieren.

Daher die gemeinsame Pflege von Kandidat und Master aus der Zählung lösen. Nur der ausgewählte und geprüfte Netflix-Pfad schreibt idempotent die zur Pflege erforderlichen Katalogdaten im bestehenden Speicherweg. Neue Einträge beginnen bei null, bestehende Zähler bleiben gleich. Keine Netflix-Wiedergabe vormerken, fortsetzen oder zeitversetzt abschließen. Tombstones und manuelle Entscheidungen respektieren. Die bestehende Klassenauswertung mit Vererbung, Lautstärke-Korrektur und `catalog_assignment_missing` bleibt nutzbar. Ohne vollständige Zuordnung keine bestätigte Klasse ausgeben.

Film und Folge verwenden `netflix:item:<media_content_id>`, Serienmaster `netflix:series:<netflix_series_id>` im vorhandenen Scope. Ohne Serien-ID bleibt die Folge allein. Eine spätere ID darf keine bestehende Elternwahl oder manuelle Klasse überschreiben. Gleiche ID mit korrigiertem Titel aktualisiert nur Anzeigedaten, gleiche Namen mit verschiedenen IDs bleiben getrennt. Titel, Serientitel, Staffel, Folge und explizite Inhaltsart soweit vorhanden für Fabula und Mira erhalten. Fehlende Episodenfelder lassen die Art offen.

## Prüfplan und Rückweg

Die [sechs Fixtures](https://github.com/Levtos/title_resolver/blob/v0.4.4/docs/prisma-netflix-cases.json) unverändert als Eingabekern übernehmen, synthetische Referenz, Live-Zeiten und Sitzung ergänzen. Für jeden Fall Zählerdifferenz null und keine wartende Wiedergabe prüfen.

| Fall | Erwartung |
|---|---|
| baseline | Kein Kandidat |
| new_episode | Item 81234567 und Master 81234560 in der Pflege sichtbar |
| progress | Dieselben IDs, keine Dublette |
| held | Kein neuer Kandidat, Belegzeit bleibt gleich |
| conflict | Keine neue Klasse trotz sichtbarer ID |
| restored | Kein Kandidat bis zum gültigen Live-Beleg |

Gegenproben mit Film, unbekannter Art, fehlender/später Serien-ID, Vererbung und manueller Ausnahme, Titelkorrektur, Episodenwechsel, Pause, Werbung, Wiederholung, veralteter Zeit, Quellenverlust, fremder Referenz und verspätetem Ereignis nach App-Wechsel. Beim verworfenen Zweig auch Lookup-Spuren, Schreibzugriffe und ausstehende Zählung prüfen. Bei anderer App die bisherige Zählung positiv belegen.

Vorlagenbindung mit und ohne Option exportieren, importieren und vergleichen. Falls das bestehende Schema die Bindung nicht verlustfrei trägt, neue Vorlagenversion parallel anbieten. Nur explizit per Entwurf aktivieren. Rückweg über vorher exportierte Vorlage ohne Bindung, keine automatische Änderung aktiver Konfiguration oder Löschung gepflegter Einträge. Technische Apple-TV-Übergabe und Resolver-Anbindung nachziehen. Reale Abnahme bleibt offen.
