# HA-Schnittstelle für Engines

**Schnittstellenversion 1, eingefroren mit Prisma 1.0.0.** Die Prisma-Entitäts-IDs gelten ab 1.0.0rc1.

Bis zu einer Schnittstellenversion 2 sind nur Ergänzungen erlaubt: neue Attribute
und neue Verträge. Bestehende Entitäts-IDs, `unique_id`, Zustandsabbildungen und
Attributnamen bleiben nach der Umstellung erhalten. Umbenennen und Entfernen
brauchen eine Entscheidung von Benni und eine Übergangszeit.

Engines lesen öffentliche Prisma-Verträge über Orbis (bisher Traber). Quellen, Verknüpfungen
und deren Rohentitäten sind keine Engine-Schnittstelle. Die Entitäts-ID und
`unique_id` bleiben bei Verbindungswechsel, Neuladen und HA-Neustart stabil.

Mit 1.0.0rc1 migriert Traber eigene Registry-Einträge von
`*.wuschel_<suffix>` zu `*.prisma_<suffix>`, sobald sich beide aktualisierten
Seiten auf die Fähigkeit `prisma_entity_ids` verständigt haben. Die
`unique_id` bleibt `<installation_id>:<contract_id>`. Ein belegtes Ziel
lässt den bestehenden Eintrag stehen und erzeugt einen HA-Reparaturhinweis.
Bis beide Komponenten aktualisiert sind, läuft der bisherige
Projektionsweg weiter. Prüfe nach der Umstellung betroffene Dashboards,
Automationen und Templates auf alte Entitäts-IDs. [Design #181](prisma-rc1-design.md)

Der Sensorzustand ist die Kernaussage des Vertrags. `primary_field` benennt
das ausgewählte Feld; `fields` enthält weiterhin sämtliche Felder mit ihrem
unveränderten Rohwert sowie `status`, `quality`, `since_at` und `unit`.
Zusätzlich enthält `raw_value` den Rohwert des Primärfelds.

| Feldstatus | HA-Zustand |
| --- | --- |
| `valid`, `held` | Skalarwert; Boolean immer `on`/`off` |
| `not_applicable` | Fester Zustand `not_applicable` |
| `unknown`, `unresolved` | `unknown` |
| Transport unterbrochen, letzte Projektion vorhanden, unter 120 s | Letzter Zustand; Attribut `status=stale`, `quality=degraded` |
| Transportunterbrechung ab 120 s oder Vertrag nicht mehr publiziert | `unavailable` |
| Verbindung offen, aber seit mindestens 120 s kein Projektionspaket | `unknown`; Hauptwert und Felder mit `status=stale`, `quality=degraded` |

`stale` ist eine Transportdiagnose, kein neuer fachlicher Beleg. Engines müssen
die Qualitätsattribute berücksichtigen und dürfen daraus keine frische Wahrheit
ableiten. Ein explizites fachliches `unknown` wird sofort sichtbar. Eine echte
Nichtanwendbarkeit bleibt von fehlendem Wissen unterscheidbar. Bei
`not_applicable` entfällt die numerische HA-Einheit, damit HA den festen
Textzustand akzeptiert; die Einheit im Feld bleibt erhalten.

Zahlen werden im Rohwert nicht gerundet. Orbis liefert HA eine
`suggested_display_precision`: Temperatur 1, Prozent/Lux/Pa/Grad/Sekunden/Minuten
0, W/Wh/Stunden/m/s/km/h/mm/hPa/dB 1, kW/km 2, kWh 3 Nachkommastellen.
HA kann eine vom Nutzer gewählte Anzeigegenauigkeit darüberlegen.

## Benannte Medienklassen nach dem Umzug (b31)

Die Angaben gelten, sobald der Umzug der Katalogklassen übernommen wurde.
Orbis schlägt für die folgenden Verträge Entitäts-IDs vor. Bestehende,
in Home Assistant individuell vergebene Entitäts-IDs können abweichen.
Die `unique_id` lautet jeweils `<installation_id>:<contract_id>`.

| Vertrag | Vorgeschlagene HA-Entitäts-ID | Primärfeld | Felder nach dem Umzug |
| --- | --- | --- | --- |
| `media.homepods.track_class` | `sensor.prisma_media_homepods_track_class` | `value` | `value` |
| `media.homepods.track_adjustment` | `sensor.prisma_media_homepods_track_adjustment` | `volume_offset` | `volume_offset`, `damped` |
| `media.ps5.title_class` | `sensor.prisma_media_ps5_title_class` | `value` | `value`, `sound_mode`, `light_look`, `volume_offset` |
| `media.pc.title_class` | `sensor.prisma_media_pc_title_class` | `value` | `value`, `sound_mode`, `light_look`, `volume_offset` |
| `media.appletv.app_class` | `sensor.prisma_media_appletv_app_class` | `value` | `value`, `content`, `volume_offset` |
| `media.appletv.title_class` | `sensor.prisma_media_appletv_title_class` | `value` | `value`, `content`, `volume_offset` |
| `media.stash.class` | `sensor.prisma_media_stash_class` | `value` | `value`, `content`, `volume_offset` |

TV-Gerät und TV-Aktivität behalten ihre bisherigen Feldnamen und Codes.
`volume_offset` wird in ganzen Punkten geliefert. Ein Punkt entspricht
0,01 HA-Lautstärke. Für HomePods gilt im bisherigen `value` die Reihenfolge
`mute` bei Dämpfen, `boost` bei positivem Wert, `quieter` bei negativem
Wert und sonst `normal`. Bei Stash erhält ein aktiver privater Slot
Vorrang. Bei mehreren gleichrangigen Slots entscheidet die Slot-Reihenfolge.

Der Apple-TV-Titelvertrag liefert die bereits berechnete Summe aus App- und
Titelkorrektur (−60 bis +60 Punkte). Bei belegter Nichtanwendbarkeit des
Titels gilt die App-Korrektur. Sind App- und Titelkorrektur beide nachweislich
nicht anwendbar, gilt das auch für die Summe. Bei unbekanntem Titel bleibt die Summe
unbekannt. Die Engine verwendet die veröffentlichte Summe direkt.

## Was eine Engine bei welchem Zustand tun muss

Prisma liefert die Wahrheit. Die Engine entscheidet, was sie damit tut, und
begründet ihre Entscheidung sichtbar mit Vertrags-ID, Wert und Zustand. Sie
berechnet die Wahrheit nicht erneut und liest keine Rohentitäten als Ersatz.

| Zustand / Attribut | Bedeutung | Pflicht der Engine |
| --- | --- | --- |
| `unavailable` | Der Vertrag ist nicht verfügbar, etwa nach Ablauf der 120-s-Frist bei Verbindungsverlust. Es gibt keine frische Wahrheit. | Wähle Deinen sicheren Zustand. Verwende den letzten Wert nicht als frische Freigabe. |
| `unknown` (auch bei Feldstatus `unresolved`) | Die Aussage ist unbekannt oder nicht aufgelöst. Ein Auswertungsfehler liefert ebenfalls `unknown`, nie den letzten Wert als Ersatz. | Wähle Deinen sicheren Zustand. Ersetze fehlendes Wissen nicht durch eine eigene Berechnung. |
| `stale` | Nur eine alte Projektion ist vorhanden. Der letzte Zustand kann während der Karenz noch sichtbar sein; bei offenem Socket ohne neue Pakete wird er nach 120 s `unknown`. | Berücksichtige `status` und `quality` und wähle Deinen sicheren Zustand. Leite daraus keine frische Wahrheit ab. |
| `held` | Der Wert wird innerhalb seiner Gnadenfrist gehalten. Er ist kein frisch bestätigter Wert. | Entscheide nach der Sicherheitsregel Deiner Engine, ob Du ihn nutzen darfst; sonst wähle Deinen sicheren Zustand. ADR 0028 erlaubt ihn im Öffnungsbeispiel für Blinzel, für Kuschels Heizfreigabe nicht. |
| `not_applicable` | Die Aussage ist ausdrücklich nicht anwendbar. Das ist von fehlendem Wissen zu unterscheiden. | Behandle sie als nicht anwendbar und wähle den dafür sicheren Zustand Deiner Engine. Deute sie nicht als gültigen Messwert oder Freigabe. |

Quelle für Zuständigkeit, Begründung und die Auswahl bei `held`:
[ADR 0028](adr/0028-grenze-wuschel-engines.md).
Quelle für Ausfall und sicheren Zustand:
[Prüfbericht, Abschnitt 6.4](audits/architekturpruefung-2026-11-11.md#64-was-passiert-bei-ausfall).
Die Tabelle legt keine neuen fachlichen Aktionen oder Schwellen für Engines fest.

## Vergleichstest der Schnittstellenversion 1

`tests/test_bridge_kernel.py::test_frozen_ha_interface_v1` führt synthetische
Verträge durch Prismas echte Projektion und Traber bis in den echten HA-Kern.
Der CI-Job `ha-bridge` vergleicht die sichtbare Ausgabe mit kanonischem JSON in
`tests/fixtures/ha_interface/`: Entitäts-ID, `unique_id`, HA-Zustand, sämtliche
HA-Attribute und Verfügbarkeit, zusätzlich die vorgeschlagene Anzeigegenauigkeit.
HA-interne Zeitstempel und Kontexte gehören nicht zur Vertragsausgabe.

Abgedeckt sind Skalar und Mehrfeld mit Primärfeld, gültig (`valid`, fachlich
„ok“), `unknown`, `unresolved`, `held`, `not_applicable`, beide Qualitätsstufen,
Wahrheitswerte (an/aus), Zahl, Text, Zeitpunkt und Auswahlwert. Dazu kommen die
dokumentierten Primärfeldregeln und Einheiten. `stale` entsteht durch den
Transport: verbunden, getrennt seit 119 s bzw. 121 s, sowie offener Socket ohne
Paket seit 120 s. Die genaue Trennungsgrenze bei 120 s und die Erholung mit
identischem Paket werden ebenfalls geprüft.

Ein normaler Testlauf schreibt keine Aufzeichnungen, auch nicht bei fehlender
Datei. Nur `WUSCHEL_INTERFACE_RECORD=1` erlaubt die bewusste Neuaufzeichnung mit
dem Python und den Paketversionen aus dem Job `ha-bridge`, zum Beispiel:

```bash
WUSCHEL_INTERFACE_RECORD=1 .ha-venv/bin/python -m pytest tests/test_bridge_kernel.py -k frozen_ha_interface_v1 -q
```

Jede Änderung der Aufzeichnungen wird nach der Kompatibilitätsregel oben
geprüft und löst immer die volle CI aus.

## Primärfelder der Mehrfeldvorlagen

Die Auswahl hängt nicht von der Reihenfolge der Schlüssel in JSON ab. Die
vorhandenen eingebauten und mitgelieferten Mehrfeldvorlagen sind geprüft:

| Vorlage | Primärfeld | Bedeutung |
| --- | --- | --- |
| `media.playback_facts` | `playing` | Wiedergabe läuft |
| `media.privacy_facts` | `active` | Privatsituation aktiv |
| `media.quiet_facts` (v1/v2) | `entry_door_open` | Türfakt; `track_muted` bleibt ein eigener Fakt in `fields` |
| `climate.thermostat` | `temperature` | Temperatur; Ventilstellung als Nebenfeld |
| `opening_zone.facts` | `unclear` | Bestehende explizite Bereitschaftsprojektion der Zone |
| `wake.plan_view` | `status` | Planstatus |
| `device.console_state`, `device.pc_power`, `media.activity_flow`, `media.device_power_facts`, `media.device_state`, `media.stash_slot`, `sleep.flow`, `sleep.state_view` | `value` | Bereits definierter Hauptzustand |

Weitere Vorlagen verwenden `value`, sonst ihre explizite `available_projection`,
sonst das erste skalare Schemafeld. Für neue Mehrfeldvorlagen muss der gewählte
Hauptzustand vor einer Engine-Anbindung ausdrücklich geprüft werden.

## Wiederanlauf

Jede neue Bridge-Verbindung sendet sofort eine vollständige Projektion. Zusätzlich
wird sie spätestens alle 5 s vollständig erneuert. Ein Bestätigungs-Timeout
wiederholt nur die Projektion mit begrenztem Backoff. Ein voller Eingabepuffer
koalesziert je Verknüpfung und trennt die Bridge nicht. Ein echter
Verbindungsverlust verbindet mit exponentiellem Backoff und Jitter neu; im
Normalfall nach Reload/HA-Neustart stehen die Entitäten innerhalb von 10 s
wieder bereit. Live-Abnahme dieses Verhaltens bleibt Bennis Gate.

Orbis vergleicht die geprüften Vertragszeilen einschließlich aller Nebenfelder
mit dem vorherigen Stand. Nur geänderte, neue oder entfallene Verträge lösen
Zustandsschreibungen ihrer Sensoren aus. Verbindungsaufbau und -trennung,
Karenzablauf sowie Wechsel der Installations- oder Epochenkennung aktualisieren
alle Sensoren. Vollständige Projektion, Protokoll und Entitätskennungen bleiben
unverändert; neue Verträge werden weiterhin automatisch angelegt.

## Wechsel zu Orbis und Knöpfe

Entscheidung aus [Levtos/traber#5](https://github.com/Levtos/traber/issues/5).
Die fachliche HA-Schnittstelle bleibt bei Version 1. Das Transportprotokoll
handelt die Fähigkeiten mit Version 2 aus. Gemäß [Kaleido #52](https://github.com/levtos/kaleido/issues/52)
bleibt die App-Option **Verbindung zu Home Assistant** (`ha_connection`) normalerweise leer.
Prisma findet über den HA-Dienstkatalog Anbieter von `register_context` und prüft
`<domain>/info`. Es übergibt die Installationskennung erst bei der Aushandlung mit
genau einem passenden Anbieter. Bei mehreren legst du die Domain selbst fest.
Eine ausdrückliche Auswahl wird direkt geprüft und nie durch einen anderen Anbieter ersetzt.
Fehlt `negotiate` bei gültigem Protokoll 1, bleibt der bisherige Leseweg erhalten.
Metadaten, Abos, Projektion, Dienstaufrufe und Antworten bleiben bei der gewählten
Domain. Ein nicht bestätigter Befehl wird nicht wiederholt.
Der Systemzustand enthält `bridge_domain` und `bridge_version` zusätzlich zum
bisherigen Feld `traber_version`.

Nach dem Befehlsabo mit `command_ingress_v1` und ausgehandeltem
`command_buttons_v1` enthält `<domain>/project_contracts` zusätzlich die Liste
`buttons`. Die Auswahl der Sensoren ändert sich dadurch nicht. Der aktive
Vertrag vom Typ `sleep.flow` liefert die Quellen aus `wake_settings.button_sources`.
Jeder Eintrag enthält `key` (Quelle und Funktion), `name`, `available`,
`contract_id` (Kennung des aktiven Vertrags), `command` (`button_gesture`)
und `arguments` mit `source`, `button` und `gesture`.

| Funktion | Schlüssel hinter der Quelle | button | gesture |
| --- | --- | --- | --- |
| Licht an | `light_on` | `on_key` | `short` |
| Licht aus | `light_off` | `off_key` | `short` |
| Arbeitslicht | `work_light` | `on_key` | `long` |

Prisma meldet nur Kombinationen als verfügbar, die es an der Quelle annimmt.
Ohne eindeutigen aktiven Vertrag mit diesem Befehl ist die Liste leer.
Eine ältere Gegenstelle erhält das bisherige Format. Die HA-Knöpfe senden
je Druck genau einen neuen Auftrag über `orbis.send_command`. Die
Tasterfolge einschließlich der Weckausnahme bleibt unverändert. Welche
physische Taste einen Knopf drückt, steht allein im Switch Manager.

Für Umstieg und Rückweg gilt die [Anleitung von Orbis](https://github.com/Levtos/traber#readme).
Die Einrichtung in Prisma lässt vorhandene Einträge beider Namen bestehen.

## Schaltungen anmelden

Ergänzung zu Schnittstellenversion 1 ab b32. Die
[Zuordnungsregeln und Prüffälle](beta/schaltungen-anmelden-a1.md) beschreiben
den Herkunftsnachweis im Detail.

`orbis.register_context` (bisher `traber.register_context`) meldet die Herkunft einer ausgeführten HA-Aktion an.
Die Engine, in deren Auftrag geschaltet wurde, ist der Erzeuger. Ein gemeinsamer
Ausführer verwendet bei getrennten Aktionen die jeweils beauftragende Engine.
Die Anmeldung läuft über die bestehende HA-Verbindung zur Prisma-App
derselben HA-Installation. Für den Aufruf gelten HA-Adminrechte.

| Eingabe | Bedeutung |
| --- | --- |
| `context_id` | Originale HA-Kontext-ID der ausgeführten Aktion. Nicht leer, höchstens 128 Zeichen. |
| `producer_id` | Kennung einer in Prisma übernommenen Steuerung. Es gilt die Kennung aus der Erzeugerpflege. |
| `lifetime_s` | Optional. Ganze Sekunden von 1 bis 600, Standard 600. |

Bei `status: accepted` liefert Prisma `expires_at` als ISO-8601-Zeitpunkt in
UTC. Die Quittung bestätigt die Anmeldung. Der Zustand des Geräts folgt aus
der tatsächlichen Beobachtung. Eine Wiederholung in derselben Epoche für
denselben Erzeuger innerhalb der Gültigkeit behält die ursprüngliche Frist.

| Antwort | Bedeutung |
| --- | --- |
| `rejected` · `producer_not_allowed` | Der Erzeuger ist unbekannt oder seine Rolle gestattet diese Anmeldung nicht. |
| `rejected` · `context_conflict`, `context_epoch_conflict`, `context_expired` | Abweichender Erzeuger für dieselbe Kontext-ID, veraltete HA-Epoche oder bekannte abgelaufene Anmeldung. |
| `rejected` · `disconnected`, `unsupported_protocol`, `busy`, `storage_unavailable` | Die Anmeldung konnte über die aktuelle Verbindung nicht verarbeitet oder gesichert werden. |
| `unknown_result` · `timeout`, `disconnected` | Die Quittung fehlt wegen Fristablauf oder Verbindungsabbruch nach Weiterleitung. Der Ausgang der Anmeldung ist unbekannt. |

Bei ungültigen Eingabefeldern oder fehlender Berechtigung gilt HA-Validierung.
Aus einer Ablehnung oder einer unklaren Antwort ergibt sich keine Anweisung,
eine Aktion erneut auszuführen. Nach HA-Neustart gilt die neue Epoche.

Beispiel für eine synthetische Engine mit eigenem Ausführer über die
HA-WebSocket-API. Der Ausführer führt zuerst den normalen HA-Aufruf aus.

```json
{"id":41,"type":"call_service","domain":"switch","service":"turn_on",
 "target":{"entity_id":"switch.example"}}
```

Nach Erfolg übernimmt er `result.context.id` genau dieses Aufrufs in eine
zweite Anfrage. Für die Rückmeldung des Anmeldedienstes fordert er die
HA-Antwortdaten an. [HA-WebSocket-API](https://contributors.home-assistant.io/core/internals/websocket-api/#call-an-action)

```json
{"id":42,"type":"call_service","domain":"orbis","service":"register_context",
 "return_response":true,
 "service_data":{"context_id":"01KFX00ABCDEF1234567890GHJ",
                 "producer_id":"example.engine","lifetime_s":60}}
```

Die Anmeldequittung steht bei erfolgreichem HA-Aufruf in `result.response`,
zum Beispiel `{"status":"accepted","expires_at":"2026-11-27T10:01:00Z"}`.
`result.context.id` dieser zweiten Anfrage gehört zum Anmeldedienst selbst.

Ein freigegebener Vertrag aus der Vorlage **Manuell geändert** liefert:

| Feld | Aussage |
| --- | --- |
| `value` | Ja (`on`), wenn nach der Zuordnungsfrist kein Automatikbeleg vorliegt. Nein (`off`) bei belegter Automatik. Während der Frist und bei unbelegtem Wechsel gilt `unknown`. |
| `changed_at` | Belegter HA-Zeitpunkt des Quellwechsels. Eine später zugeordnete Anmeldung ändert den Zeitpunkt nicht. |
| `origin` | `engine` für eine belegte Steuerung, `ha_automation` für einen belegten HA-Lauf, `ha_user` für einen direkten HA-Kontext mit Konto, sonst `unattributed`. |
| `producer_id` | Kennung der Steuerung bei `engine`, soweit belegt. |
| `automation_id` | Kennung der Automation oder des Skripts bei `ha_automation`, soweit belegt. |

Die Zuordnungsfrist beträgt standardmäßig fünf Sekunden ab Empfang der
Beobachtung. Sie lässt sich am Vertrag auf 1–60 Sekunden einstellen. Eine
gültige Anmeldung nach Ablauf kann den Wert von Ja auf Nein korrigieren.
Die Engine entscheidet, wie sie auf eine solche Korrektur reagiert.

`unattributed` umfasst Wandschalter, Fernbedienungen, Siri/HomeKit und
Integrationen, die ihre Schaltungen nicht anmelden. Die originale HA-`user_id`
bleibt im geschützten Prisma-Beleg. Der HA-Kontext enthält keine Angabe zum
bedienenden Gerät.

## Gemeinsame Tests mit Orbis und Traber

Der Integrationscode und die HA-Kerneltests liegen in [Levtos/traber](https://github.com/Levtos/traber).
Die Prisma-CI testet die App mit dem in `.github/workflows/ci.yml` gepinnten
Traber-Tag. Die gemischten Projektionstests lesen den Integrationscode aus
`.traber`. Für den HA-Kerneljob kopiert die CI die Komponente, die Kerneltests
und ihre Fixtures aus demselben Checkout in die Testumgebung. Die Orbis-CI
testet ihren aktuellen Stand mit einer fest gepinnten Prisma-Revision.

Für lokale Projektionstests den in der CI eingetragenen Tag als `.traber` im
Prisma-Arbeitsverzeichnis auschecken. Für den HA-Kernel zusätzlich die Schritte
im CI-Job `ha-bridge` ausführen.

Bei einer kompatiblen Schnittstellenänderung zuerst die empfangende Seite so
erweitern, dass beide Stände zusammenarbeiten. Beide PRs verlinken, beide
Update-Reihenfolgen mit den Vertrags- und Aushandlungstests abdecken und nach
Merge bzw. Release die Gegenseite auf die neue Prisma-Revision oder den neuen
Traber-Tag pinnen. Eine inkompatible Änderung braucht eine neue
Schnittstellenversion und eine eigene Entscheidung.
