# Betrieb: Wuschel

Stand b26, vorbereitet in [#135](https://github.com/Levtos/prisma/issues/135).
Die Änderungen liegen auf dem Sammelzweig `b26`; Veröffentlichung und Installation
folgen nach Claudes Nachprüfung und Bennis Go im Issue. Ein grüner Testlauf ist
keine Live-Abnahme. Der letzte belegte Live-Stand ist b25, siehe
[Masterplan #115](https://github.com/Levtos/prisma/issues/115).

Wuschel verwendet den Slug `wuschel`. Jede Installation braucht eine eigene
logische PostgreSQL-DB, eigene DB-Rolle und eigene Tokens. Keine Verbindung zur
Legacy-DB herstellen. Alle Beispiele bleiben synthetisch. Die folgenden Schritte
sind eine Betriebsvorlage; ältere Alpha-Abnahmen belegen keinen aktuellen Live-Stand.

Der geplante Verarbeiter-Pool, die Auftragswarteschlange und der Lastschutz für
[#180](https://github.com/Levtos/prisma/issues/180) stehen im
[A1-Betriebsentwurf](operations/wahrheit-hat-vorfahrt-a1.md).

## Betriebseinstellungen und Systemzustand ab b26

**Einstellungen → Betrieb** verwaltet 55 Betriebswerte, getrennt von
Konfigurationsentwürfen, Datenbank und Import/Export. `operations.json` im
Datenverzeichnis wird atomar gespeichert. Änderungen gelten erst nach dem
Prozessneustart; die Seite unterscheidet gespeicherten und wirksamen Wert.
Fehlende oder ungültige Dateien verwenden vollständig die Standardwerte und
melden den Grund, ohne Dateiinhalte auszugeben. Grenzen, Einheiten, Standards
und Verwaltungsrouten stehen in [Betrieb und Systemzustand](operations/b26-betrieb.md)
und [Selbstschutz](operations/b26-selbstschutz.md).

**Diagnose → Systemzustand** zeigt alle fünf Sekunden Warteschlangen samt
Überläufen, Ereignisschleifen-Verzögerung, Speicherzeiten, Startphasen,
Verbindungen, Bereitschaft und Lastzustand. Ein fehlender Messwert heißt
„Noch nicht gemessen“; ein nach Abfragefehler weiter angezeigter Stand ist veraltet.
Die Diagnose bleibt ohne Datenbankabfrage lesbar. Sie enthält keine Zugangsdaten
oder App-Optionen.

Der Lastschutz kennt `normal`, `angespannt` und `geschützt`. Er berücksichtigt
Ereignisschleife, Eingangstiefe, Überläufe und p95 der Ereignis-/Zeitpunkt-Commits.
Commit-Proben verfallen nach `load_commit_window_s` (Standard 60 s, 10–600 s),
auch ohne neue Commits. Unter fünf Proben ist der Wert nicht gemessen;
Verwaltungs-Commits zählen nicht. Die Anzeige nennt die Probenzahl.
Aufstieg und Erholung verwenden getrennte Haltezeiten (Standard 5 s und 30 s).

Bei `geschützt` werden schwere Verwaltungsvorgänge mit HTTP 503 und
`load_protected` abgewiesen; die Oberfläche erklärt den nächsten Schritt.
Die HA-Projektion läuft höchstens alle 10 s (Standard). Verarbeitung,
Speicherung und fachliche Fristen laufen weiter. **Projektion pausieren** hält
nur die HA-Ausgabe einschließlich ihrer Lebenszeichen an. Fortsetzen sendet den
neuesten Stand; nach einem Prozessneustart ist die Pause aufgehoben.
Nach 120 s ohne Projektionspaket zeigt Orbis bei offener Verbindung `unknown`
mit `stale`, keinen frischen Ersatzwert. Wiederholmeldungen nennen nach drei
Fehlschlägen (Standard) den betroffenen Dienst und verschwinden nach Erholung.
Einzelheiten und Schleifeninventar: [Selbstschutz](operations/b26-selbstschutz.md),
[Korrekturen aus der Abschlussprüfung](operations/b26-korrekturen.md).

## Schnittstelle für Engines

[HA-Schnittstellenversion 1](ha-interface.md) legt Entitätskennungen, Hauptwert,
Felder, Qualität und Ausfallverhalten fest. b26 bereitet die Festschreibung mit
1.0.0 vor; bis Version 2 sind nur Ergänzungen erlaubt. Der Vergleichstest im
echten HA-Kern schützt den Vertrag. Eine absichtliche Neuaufzeichnung braucht
die dort beschriebene Freigabe und volle CI. App-, Bridge-, Schnittstellen- und
Schema-Version sind getrennte Nummern; b26 ändert keine fachliche Ausfallregel.

## Vorbereitung und Installation

Für neue Installationen gilt der [First-Run-Wizard](first-run.md): App mit
Standardoptionen starten und Ingress öffnen. DB-Provisionierung, privater Import,
Identitätsprüfung und Migration werden geführt; Supervisor-DB-Optionen müssen
nicht manuell bearbeitet werden. Bestehende Alpha-Konfigurationen bleiben gültig.
Der noch manuelle HACS-Bridge-Schritt ist dort als Release-Blocker dokumentiert.
Die folgende Liste beschreibt den bisherigen Alpha-Optionspfad und ist keine
Aufforderung, die bestehenden produktiven Optionen zu ändern.

1. **PostgreSQL 14 oder neuer** bereitstellen: Der Writer setzt
   `idle_session_timeout`, das ab PostgreSQL 14 verfügbar ist. Eine leere eigene
   Datenbank und Rolle mit DDL-/DML-Rechten auf deren Schema/Tabellen anlegen
   (Migrationen benötigen auch CREATE/ALTER und Index-Erstellung). Die Rolle
   muss die unten genannten Session-Settings beim Verbindungsaufbau setzen dürfen.
   Zugangsdaten außerhalb des Repository verwahren.
2. Orbis aus [Levtos/traber](https://github.com/Levtos/traber) über HACS
   installieren und einmal in HA hinzufügen. Bei einem Wechsel den alten
   Traber-Eintrag deaktivieren und für den Rückweg behalten. Folge der
   [Anleitung](https://github.com/Levtos/traber#readme). Orbis stellt die
   freigegebenen Sensoren, Funktionsknöpfe und zwei Dienste bereit.
3. Für b26 wird ausschließlich amd64 angeboten. Das in `wuschel/config.yaml`
   referenzierte GHCR-Image muss öffentlich verfügbar sein.
   Den aktuellen [Veröffentlichungs- und anonymen Pull-Nachweis](publishing.md)
   prüfen; eine grüne Build-CI allein genügt nicht. Für einen separaten lokalen
   Supervisor-Build `uv run python dev/stage_app.py <neues-ziel>` ausführen.
   Das erzeugte lokale App-Repository enthält den vollständigen Build-Kontext;
   beim Staging wird die Referenz auf ein vorgebautes Image entfernt.
4. DB-Optionen, TLS/CA unter `/ssl`, Anzeigename und MQTT-Modus konfigurieren.
   `SUPERVISOR_TOKEN` kommt ausschließlich aus der App-Umgebung.
   Externes MQTT unterstützt `mqtt_tls` und `mqtt_ca`; bei aktivem TLS werden
   Zertifikatskette und Hostname geprüft. Leere Credentials bedeuten anonyme
   Anmeldung. Supervisor-Credentials verbleiben ebenfalls ausschließlich serverseitig.
5. App starten. Root bereitet nur `/data` vor; Python läuft als UID/GID 10001.
   Liveness kann grün sein, während Readiness auf Registry/Snapshot wartet.
6. Ingress öffnen, `example-registry.json` als Draft importieren, Bindings auf
   eigene synthetische Testquellen ändern, validieren und ausdrücklich aktivieren.
   Die Fixtures sind keine produktiven Fach-Contracts.

Die Erstinstallationsvorlage ersetzt keinen Release-Auftrag. Für b26 gelten
die Review-, Go-, Release- und Live-Gates aus #135.

## Startdauer und Katalogpflege

`/health/ready` liefert unter `startup` die Phasen des letzten Startversuchs
in gerundeten Millisekunden. `startup_attempts` zählt die Versuche seit
Prozessbeginn, auch bei Fehlern beim Datenbankaufbau. Der Fehlergrund bleibt
in `setup.error`. Ein neuer Versuch ersetzt die bisherigen Phasen.
`startup_timing` protokolliert weiterhin die ungerundeten Messwerte.
`restore_migration` bleibt die Gesamtdauer; `restore_clone`,
`restore_catalog_baseline`, `restore_authoring` und `restore_contexts` zeigen
die einzelnen Anteile. Diese Teilwerte nicht noch einmal zur Gesamtdauer addieren.

Für #135 den ersten Live-Start von b26 mit allen `startup_timing`-Teilwerten
belegen und `restore_migration` mit dem Ziel aus #130 vergleichen. Etwa zehn
Minuten danach Warteschlangen, Schleifenverzögerung, Commit-Median/p95 samt
Probenzahl und Lastzustand aus Systemzustand sowie HTTP-Status von
`/health/ready` dokumentieren. Fehlende Proben bleiben „Noch nicht gemessen“.
Keine App-Optionen oder Geheimnisse für diesen Nachweis lesen. #109 darf erst
mit dem Live-Nachweis eines Starts unter 30 s geschlossen werden.

Die Katalogpflege hat für Vorschau, Schreiben und Auflisten das Laufzeitziel
500 ms mit dem synthetischen Bestand aus `tests/test_b22_p2.py` (Speicher und
PostgreSQL). Alle Messwerte bleiben als `record_property` erhalten. Erst über
2.500 ms schlägt die Stabilitätsprüfung fehl; das Laufzeitziel allein sperrt
keinen Merge.

## Identität und Tokens

`/data/installation.json` und `cc_meta.installation_id` müssen übereinstimmen.
Beide leer erzeugt UUIDv4. Lokale ID bei leerer DB erfordert ausdrücklich
`initialize_empty_database: true`. Fehlende lokale ID bei bestehender DB
erfordert `adopt_installation_id` exakt passend. Unterschiedliche IDs werden
immer abgewiesen. Nach erfolgreicher Initialisierung die einmaligen Optionen
wieder deaktivieren/leeren.

`/data/secrets/consumer_token`, `admin_token` und ab 2.0 `target_read_token`
besitzen mindestens 256 Bit Zufallsentropie und Modus 0600. `target_read_token`
erlaubt nur die [Zielabfrage](api.md#zielabfrage-für-lampen-und-rollos). Consumer benutzen Port 8787 intern und Bearer-
Authentifizierung. Keine Port-Freigabe nach außen einrichten. Ingress nutzt
Port 8099 und prüft die Peer-Adresse, nicht vom Browser gesetzte Header.
Tokens lassen sich in der Admin-UI rotieren; neue Werte erscheinen einmal im
Antwortfeld, nie im Browser-Speicher. Clients anschließend aktualisieren.
Rotation und Registry-Rollback verlangen eine Bestätigung. Auf dem Bearer-Listener
zählt der vorgeschaltete Limiter `auth:{ip}` **alle nicht-Health-Anfragen** vor der
Tokenprüfung: 120 pro Minute je IP, gemeinsam über Consumer- und Admin-Rolle,
einschließlich fehlgeschlagener Authentifizierung. Zusätzlich gilt für
authentifizierte Aufrufe ein Budget von 120 pro Minute je IP und Rolle.
Ein Rollen- oder Tokenwechsel umgeht das gemeinsame IP-Budget nicht. Beispiel:
100 Consumer-Aufrufe lassen derselben IP noch 20 Admin-Aufrufe im Zeitfenster.
Health-Abfragen sind ausgenommen; WS-Deltas zählen nicht als HTTP-Aufrufe,
der WS-Verbindungsaufbau zählt jedoch. Ingress verwendet seine Peer-Prüfung
und das Budget je IP/Admin-Rolle, keinen Bearer-Auth-Limiter.

## Fehler und Wiederanlauf

`/health/live` prüft Event-Loop-Heartbeat und Processor-Task; nur diese Route
steuert Watchdog/HEALTHCHECK. `/health/ready` meldet DB-/Registry-/Snapshot-Gates.
Späterer HA-Verlust erscheint als Connectivity-Komponente. Evidence behält ihre
normale Aktualitätsregel: zustandsbehaftete Werte ohne Ablauf bleiben gültig,
TTL/Heartbeat laufen regulär ab. Sicherheitsrelevante Öffnungen und Heizfreigaben
brauchen deshalb Heartbeat oder Liveness, siehe [ADR 0005](adr/0005-ha-outage-connectivity.md).
Ein DB- oder
Lock-Verlust friert die Fortschreibung ein; keine Publication oder Command-Acks.
Der letzte sichtbare Envelope bleibt unverändert, `publication_confirmed=false`.
Ingest hält pro Binding nur die letzte Observation. Recovery prüft Identität und
Lock neu, startet eine neue Epoche und protokolliert den Gap. Consumer resynchronisieren.
Readiness verlangt nach DB-Recovery einen neuen HA-Snapshot. Neue Connection-Gaps
werden nur beim Zustandswechsel geschrieben. Sie unterbrechen zeitliche
Kontinuitätsannahmen, entwerten HA-Messwerte aber nicht pauschal.
Ein verlorenes Zwischenereignis darf keinen alten stable_for-
Anker erhalten; Grace wird aus alter Evidence nicht neu gestartet.

Verbindungsfehler verwenden begrenzten Backoff: Datenbank/Start und
MQTT standardmäßig bis 30 s, HA und HA-Projektion bis 5 s. Die Obergrenzen sind
Betriebseinstellungen; Einzelheiten stehen im Schleifeninventar. Der Client
ergänzt Jitter und resynchronisiert nach Transport-/Framefehlern. HTTP-/WS-401/403
sind terminale Auth-Fehler; Credentials müssen korrigiert werden.

Die dedizierte PostgreSQL-Writer-Verbindung konfiguriert Keepalive 15 s / 5 s / 3 Versuche,
`tcp_user_timeout=30000`, `idle_session_timeout=600000` und
`idle_in_transaction_session_timeout=15000` (Millisekunden). Die dedizierte Rolle
muss `tcp_keepalives_idle`, `tcp_keepalives_interval`, `tcp_keepalives_count`,
`tcp_user_timeout`, `idle_session_timeout`, `idle_in_transaction_session_timeout`
und `application_name` als Session-Settings setzen dürfen. Diese Einstellungen
benötigen bei Standard-PostgreSQL keine Superuser-Rolle; bei verwalteten Diensten
muss deren Zulässigkeit für die App-Rolle geprüft werden. Version <14 oder
abgewiesene Settings verhindern den Connect und lassen den Start im DB-Retry.
Der reguläre 0,5-s-Probe hält den Writer unter dem 600-s-Idle-Limit aktiv;
Änderungen am Probe-Takt müssen dieses Verhältnis erhalten.
Siehe PostgreSQL 14:
[Session-Timeouts](https://www.postgresql.org/docs/14/runtime-config-client.html#GUC-IDLE-SESSION-TIMEOUT)
und [TCP-Settings](https://www.postgresql.org/docs/14/runtime-config-connection.html#GUC-TCP-KEEPALIVES-IDLE).
Connect/Command sind auf 10 s begrenzt.
Ein Lock-Konflikt wird mit der Backend-PID diagnostiziert, niemals zwangsweise
entsperrt. Netzwerkpartitionen können bis zur serverseitigen Erkennung eine
Wiederverbindung verzögern. Reale Firewall-/WAN-Bedingungen separat nachweisen.

Die Runtime hält nur aktuellen Zustand und ausstehende Changesets. Identische
Idle-Ticks erzeugen keine Historie. `test.temporal/age` publiziert ein bei Änderung
seiner Evidence abgetastetes Alter; bei unveränderter Evidence bleibt dieser Wert
auch bei fremden Timer-Auswertungen gleich. Ein laufendes Anzeigealter lässt sich
aus `measured_at` berechnen. Freshness-Ablauf, Grace-Ende und das Rücksetzen einer
aktiven Edge bleiben echte, einmalig publizierte Zustandswechsel.
Neue Heartbeat-Reports sind neue Evidence und erzeugen weiterhin Publications.
Audit-Zeilen echter Änderungen bleiben in
PostgreSQL; Retention/Partitionierung ist gemäß Spezifikation §29 vertagt und
DB-Speicher muss beobachtet werden. Die alte API-Historie bleibt auf 100 Einträge
begrenzt; Alpha 4 ergänzt UTC-sortierte Cursor-Seiten mit maximal 200 Einträgen.
Das begrenzt weder die dauerhafte Historie noch den SQL-Suchaufwand. Der
[Alpha-4-Messnachweis und Folgeauftrag F1](alpha4/opus-review-corrections.md)
beschreibt Speicherwachstum, Zugriffspläne und das offene Produktionsgrößen-Gate.
SQL-Writes pro geänderter Zeile bleiben seriell; hohe WAN-Latenz
kann den Durchsatz begrenzen.

HA-Gerätezeit ist nur über ausdrücklich konfiguriertes `adapter.ha_time_attribute`
aktiv. Ein zufälliges Attribut `device_timestamp` wird nicht implizit interpretiert.
Fehlerhafte konfigurierte Zeitstempel liefern `invalid_value` der betroffenen
Observation. HA-State-last_changed belegt nicht die Kontinuität eines Attributs.

Migrationen sind nummeriert und mit SHA-256 geschützt. Veränderte Checksummen
oder eine neuere unbekannte DB-Version blockieren den Start. Kein automatischer
Contract-/Registry-Semantik-Upgrade. App-Updates aktivieren keine Revision.

## Konsistentes Backup und Restore

Für einen Software-Downgrade gilt zusätzlich das
[Alpha-4-/Alpha-3-Runbook](alpha4/downgrade.md). Nach gespeicherten
Alpha-4-Erweiterungen genügt ein Registry-Rollback nicht: Er benötigt ein
nachweislich kompatibles Paar aus `/data` und PostgreSQL-Backup.

Ein Supervisor-Backup enthält `/data`, aber **nicht** die externe PostgreSQL-DB.

1. App kontrolliert stoppen, damit kein Writer weiterläuft. Letzte Publication-
   Sequenz und App-/Schema-Version notieren; `last_shutdown.json` enthält die Sequenz.
2. PostgreSQL mit `pg_dump --format=custom --file=<backup>` sichern. Credentials
   über geschützte PG-Service-/Passwortdatei bereitstellen, nie im Kommando/Log.
3. `/data`, Secrets, App-Version, DB-Schema-/Installations-ID und Dump gemeinsam
   gesichert ablegen. Wiederherstellung in separater Test-DB regelmäßig prüfen.
4. Restore: App stoppen; Dump in eine leere, eigene DB mit `pg_restore --exit-on-error`
   einspielen; passendes `/data` und App-Version wiederherstellen; ID prüfen.
5. App starten: neue Epoche, Gap, aktuelle Evidence. Keine Command-Wiederholung,
   keine Grace-Verlängerung, kein impliziter Kontinuitätsnachweis. Einen Warnhinweis
   `database_older_than_last_shutdown` ausdrücklich untersuchen.

Bei gleicher Installation-ID und neuerem Shutdown-Marker hebt die Runtime den
Sequenz-Floor an und schreibt einen Gap, bevor sie weiter publiziert. Während
eines laufenden Prozesses bleibt zusätzlich dessen zuletzt bekannte Sequenz
maßgeblich. Ein fremder Marker wird nicht als Sequenznachweis übernommen. Wenn
sowohl DB als auch `/data` älter sind, kann der Prozess extern bereits beobachtete,
nirgendwo mehr gespeicherte Sequenzen nicht rekonstruieren.

SIGTERM sendet `going_away`, schließt offene WebSockets und beendet Queue/DB
innerhalb eines gemeinsamen 25-s-Budgets. `last_shutdown.json` wird nach dem
Queue-Drain geschrieben. Der echte Supervisor-Signal-/Watchdog-Nachweis bleibt
separat offen; isolierte Docker-Tests sind kein Installationsnachweis.

Ein Supervisor-Restore überschreibt die DB niemals. Ein Rollback der Registry
ist eine neue Revision. Datenbank-Rollback und Registry-Rollback sind getrennt.

## Versionswechsel auf 2.0 und Rückweg zu 1.3.0

2.0 ergänzt die Datenbank um eigene Tabellen und eine Zeitspalte im Verlauf (Schritte 13 bis 19). 1.3.0 kennt
das nicht und verweigert deshalb den Start auf dieser Datenbank mit
`newer_database_schema`, ohne etwas zu ändern. Der Rückweg führt über die
Sicherung von **vor** dem Upgrade. Lösche keine Migrationseinträge von Hand.

**Vor dem Upgrade**

1. App stoppen.
2. Datenbank sichern: `pg_dump --format=custom --file=vor-2.0.dump <datenbank>`.
3. In Home Assistant eine Sicherung der App anlegen (enthält `/data` und die
   Version 1.3.0).
4. 2.0 installieren. Die Datenbank wird beim ersten Start übernommen.

**Zurück zu 1.3.0**

1. App stoppen.
2. Die 2.0-Datenbank behalten und nur umbenennen:
   `ALTER DATABASE <datenbank> RENAME TO <datenbank>_20;`
3. Eine leere Datenbank mit dem alten Namen und demselben Eigentümer anlegen:
   `CREATE DATABASE <datenbank> OWNER <rolle>;`
4. Sicherung einspielen:
   `pg_restore --exit-on-error --dbname=<datenbank> vor-2.0.dump`
5. In Home Assistant die App-Sicherung von vor dem Upgrade wiederherstellen.
6. App starten und `/health/ready` prüfen. Werte sind unbekannt, bis die Quellen
   neu melden. Rohwerte und die Geräte-Auskunft aus 2.0 gibt es in 1.3.0 nicht.

Alles seit dem Upgrade, also Verlauf, neue Verträge, Baupläne und Werkzeuge,
steht nur in der umbenannten 2.0-Datenbank. Sie bleibt erhalten, bis du sie
selbst löschst. `tests/test_rollback_postgres.py` prüft diesen Weg mit
erfundenen Daten gegen den echten Stand `v1.3.0`.

**Von 2.0.0b2 zurück zu 2.0.0b1:** 2.0.0b2 ergänzt Schritt 19. 2.0.0b1 startet darauf nicht mehr. Der Weg ist derselbe:
Sicherung von vor dem Update einspielen, danach die App-Sicherung mit 2.0.0b1 wiederherstellen.

Den früheren App-Schalter für den Rückweg zu b37 gibt es in 2.0 nicht mehr. Wer
zu b37 muss, geht zuerst auf 1.3.0 zurück; dort ist er noch vorhanden. Die
Kopien `cc_pre_b38_*` bleiben beim Upgrade unberührt.

## Verlauf nach dem Upgrade

Beim ersten Start bekommen die Verlaufstabellen nur eine leere Zeitspalte. Neue
Zeilen tragen ihre Zeit sofort. Die alten Zeilen ergänzt Prisma danach in
Blöcken von 2 MiB (`history_upgrade.py`), gibt den Platz der ersetzten Zeilen
zwischendurch frei und baut die Indizes, ohne Schreiber anzuhalten. Unter Last
pausiert der Lauf. Ein Neustart setzt ihn fort. Bis eine Tabelle fertig ist,
liest der Verlauf wie zuvor, nur langsamer. Im Protokoll stehen
`history_time_started` und `history_time_completed` je Tabelle. Halte für diese
Zeit etwa ein Zehntel der Verlaufsgröße als freien Platz bereit.

Bestätigt eine Antwort nur die vorige, also gleicher Wert, Status, gleiche
Qualität und Gründe, dann steht in `contract_confirmation` nur der Unterschied
zur letzten vollen Zeile. Beim Lesen entsteht daraus wieder genau die
veröffentlichte Antwort. Lösche deshalb nie von Hand Zeilen aus
`contract_state_history`: Bestätigungen brauchen ihre volle Zeile. Die Datenbank
lehnt das Löschen einer noch gebrauchten Zeile ab (`history_row_still_confirmed`).

## Fassungen von Quellen und Definitionen

Seit b38 liegt jede Quelle und jede Definition in einer eigenen Zeile. Frühere
Fassungen standen nur in den alten Gesamtdokumenten (`registry_revision`). Für die
Frage „Wie sah diese Quelle früher aus?“ las Prisma deshalb alle Gesamtdokumente.

2.0 sammelt jede Fassung einmal in `cc_object_version`. Neue Fassungen schreibt ein
Trigger beim Speichern dazu. Kleine Bestände (bis 4 MB) sind schon beim Start fertig,
größere liest Prisma danach im Hintergrund, ein Dokument nach dem anderen. Bis dahin
antwortet Prisma wie bisher aus den Gesamtdokumenten. Die alten Dokumente bleiben
unverändert liegen.

Dadurch merkt sich Prisma auch den Typ einer Quelle, die du gelöscht hast. Legst du
sie unter derselben Kennung neu an, muss der Typ passen. Vorher galt das nur für
Quellen aus der Zeit vor b38.

## Speicherplatz und Aufräumen

Unter **Einstellungen → Fehlersuche → Speicherplatz** siehst du die Größe der
Datenbank und jeder Tabelle. Beim Update löscht und kürzt Prisma nichts. Jeder
der drei Schritte startet nur mit deinem Klick, nach einer Vorschau und mit einer
frischen Sicherung der Datenbank.

1. **Alte Sicherungskopien** (`cc_pre_b38_*`): Prisma vergleicht jede Zeile des
   kopierten Verlaufs mit dem heutigen Bestand. Fehlt eine Zeile, bleiben alle Kopien.
   Beginne hiermit, weil dadurch sofort Platz für Schritt 2 frei wird.
2. **Doppelte Zeilen**: Zeilen, die nur die Antwort davor wiederholen, fallen weg.
   Immer bleiben: jeder Wechsel, die erste Zeile je Lauf der App, die letzten 7 Tage,
   die aktuelle Antwort, die letzte Bestätigung je Vertrag und alles, was eine
   Bestätigung oder eine Wiederholung braucht. Messwerte bleiben unberührt.
3. **Verlauf nach 365 Tagen kürzen**: siehe unten.

PostgreSQL gibt den Platz gelöschter Zeilen nicht zurück. Darum kopiert Prisma in
Schritt 2 die bleibenden Zeilen in kleinen Blöcken in eine neue Tabelle und tauscht
sie am Ende kurz ein. Neue Antworten landen währenddessen in beiden Tabellen. So
lange liegen beide auf der Platte: Prüfe vorher, ob der Platz aus der Vorschau
frei ist. Prisma kann den freien Platz des Datenbankservers nicht selbst sehen und
fragt dich deshalb. Reicht er nicht, bricht Prisma ab, und der Verlauf ist unverändert.

Du kannst jederzeit abbrechen. Auch nach einem Neustart mitten im Lauf ist nichts
verloren; Prisma entfernt die halbe Kopie und wartet auf deinen nächsten Klick.

Willst du die Baupläne noch mit deinen gespeicherten Fällen vergleichen, dann tue das
**vor** Schritt 2. Danach findet der Vergleich weniger ältere Fälle.

### Tageswerte

Ist das Kürzen eingeschaltet, bleiben die letzten 365 Tage vollständig. Für jeden
älteren Tag speichert Prisma je Feld dauerhaft:

- Zahlen: Durchschnitt nach Dauer, kleinster und größter Wert mit Uhrzeit, Lücken.
- Zustände und Texte: jeden Wechsel mit Uhrzeit.

Zeiten ohne gültigen Wert zählen nicht zum Durchschnitt. Ein Tag ist der Kalendertag
am Standort, bei der Zeitumstellung also 23 oder 25 Stunden lang. Monate und Jahre
rechnet Prisma aus den Tagen. Tageswert und Löschen der Zeilen geschehen je Tag in
einer Transaktion. Begründungen und Nachweise dieser Tage sind danach weg. Beim
Vertrag stehen die Werte unter **Verlauf → Werte vor dem ...**.

Tageswerte liegen in `contract_history_day` mit dem Tag im Schlüssel. Eine spätere
Aufteilung nach Zeit, etwa mit TimescaleDB, bleibt damit möglich.

### Vorschlag für die übrigen Tabellen

Unter **Einstellungen → Aufbewahrung → Weitere Daten** legst du je Tabelle eine Frist
fest. Ohne deine Wahl bleibt alles; Prisma löscht hier nichts von selbst. Vor einer
kürzeren Frist zählt Prisma, was wegfällt, und fragt nach einer frischen Sicherung.

| Tabelle | Vorschlag |
|---|---|
| `publication` | 365 Tage. Älteres braucht nur, wer einen alten Stand wörtlich nachlesen will. Der letzte Eintrag je Lauf bleibt immer. |
| `command_log` | 365 Tage. |
| `deadline` | 90 Tage. Fristen, auf die ein Ablauf noch wartet, bleiben immer. |
| `diagnostic_event` | 90 Tage. |
| `sm_transition`, `sm_episode` | Dauerhaft. Wenige Zeilen, und sie erklären Schlaf und Abläufe. |
| `history_gap` | Dauerhaft. Sonst sähe eine Lücke wie ein Wert aus. |

## Messläufe und Störfälle

Diese Läufe gehören nicht zur normalen PR-CI. Sie brauchen
`TEST_DATABASE_DSN` auf eine eigene `*_test`-Datenbank, legen je Lauf eine
Wegwerf-Datenbank an und löschen sie wieder. Fortschritt steht auf der
Fehlerausgabe. Strg+C oder `--minutes` bricht ab; der Bericht wird trotzdem
geschrieben (Standard `dist/load-<art>.json`).

```powershell
uv run python -m tests.load scale --sizes small,medium,large --changes 100
uv run python -m tests.load faults --sizes small
uv run python -m tests.load year --days 366
uv run python -m tests.load history --rows 3000000
```

`scale` vergleicht drei Haushaltsgrößen und zählt gelesene und geschriebene
Zeilen, Zustandskopien und Schreiberzeit je lokaler Änderung. `faults` fährt
Neustart, Schwall, langsame Datenbank, Verbindungsverlust, volle Platte,
abgelaufene Freigabe und ein hängendes Werkzeug, jeweils mit und ohne
gleichzeitige Probe. `year` läuft ein Kalenderjahr mit Schaltjahr, Neustarts,
Standzeiten, Funkstille, Datenbankausfällen und Aufbewahrung durch.
`history` stellt einen großen Verlauf um und räumt ihn danach auf, während ein
Schreiber weiterarbeitet. Er misst Seiten und Größe vorher und nachher. Falsche,
veraltete oder verlorene Werte brechen den Lauf ab; verfehlte Zeiten stehen nur
im Bericht. Auf GitHub startet der Workflow „Load probes“ dieselben Läufe von
Hand. Die letzten Werte stehen in
[messwerte-2.0-paket-9.md](messwerte-2.0-paket-9.md).

## Tagesberichte für Dauerlast und Beobachtung

`dev/daily_report.py` liest die laufende App nur lesend (GET) und schreibt je
UTC-Tag eine Datei mit Zahlen und allgemeinen Codes: Bereitschaft, Verbindungen,
Neustarts, neue Revisionen, Datenlücken, Datenbankgröße, Warteschlangen,
Verspätungen, Wiederholungen und Fehler getrennt nach Werkzeug, Eingang, HA und
Prisma. Namen, Werte, Kennungen und Schlüssel stehen nicht darin. Er braucht den
Verwalterschlüssel aus einer geschützten Datei; lege ihn nie in die Befehlszeile.

```powershell
uv run python dev/daily_report.py --url http://<host>:<port> --token-file <datei> --out <ordner>
```

Läuft er nicht dauerhaft, rufe ihn regelmäßig mit `--once` auf. `--probe <vertrag>`
kennzeichnet eine absichtliche Fehlerprobe: Bleibt ihr Fehler im eigenen Vertrag,
zählt er als Erfolg. Ein Tag ist `broken`, wenn Prisma selbst oder ein Werkzeug
unerwartet fehlschlägt, die Datenbank ausfällt oder die App wiederholt nicht
antwortet. Fehlende Eingänge und HA-Ausfälle sind kein Prisma-Fehler.
`clean_days_before` zählt die ungestörten Tage derselben Version davor. Damit
lassen sich die sieben Tage Dauerlast und die sechs Monate Beobachtung belegen;
beides startet erst mit deiner Freigabe.

## Entwicklung

`uv sync --frozen`; `uv run pytest`; `uv run ruff check .`;
`uv run mypy --strict src client/core_contracts_client`.
Frontend: `npm ci`, `npm run check`, `npm test`, `npm run build` in `frontend/`.
Kein Preview-Server ist erforderlich. PostgreSQL-Tests verwenden ausschließlich
`TEST_DATABASE_DSN` zu einer dedizierten `*_test`-DB; sie erzeugen isolierte temporäre
DBs. Ohne DSN werden sie mit `skipped: environment` ausgewiesen.
`TEST_MQTT_DOCKER=1` aktiviert den isolierten Mosquitto-Test. Der HA-Kernel-Test
läuft im separaten CI-Environment mit gepinnter Home-Assistant-Version.
`uv run python dev/resource_probe.py` reproduziert die isolierte Idle-Messung.
Dev-Compose benötigt eine nicht eingecheckte Datei `dev/secrets/postgres_password`.

## Historischer Alpha-10-Ablauf: alte Apps und Bifröst nach Abnahme

Dieser Abschnitt beschreibt den damaligen Umstieg. Er ist kein b26-Auftrag
zur erneuten Installation von Alpha 10 oder zur Entfernung anderer Komponenten.

Erst nach Abnahme und Bennis gesondertem Go; Benni entfernt die alten Komponenten
selbst. Vorher HA-Sicherung und externen DB-Rückweg prüfen. Legacy
benni_core_contracts 0.2.4 bleibt unberührt.

1. Bifröst-Eintrag unter Einstellungen → Geräte & Dienste entfernen.
2. HACS: Das bisherige Paket folgt dem umbenannten Repo levtos/mimir
   (HACS-ID 1409323489) und ist als Commit f039081 installiert, nicht als Release.
   Altes Paket entfernen; keine zweite Repositoryidentität erfinden.
3. Damalige Bezugsquelle `Levtos/prisma` auswählen, "Beta-Versionen anzeigen" einschalten und
   Traber gezielt als Release v1.0.0a10 laden. Nicht nur den neuesten Commit wählen.
   HACS-Name Traber; Dateipfad custom_components/traber.
4. Falls übrig: Benni entfernt genau custom_components/bifrost. Keine Änderung
   an .storage oder anderen Integrationen. Konfigurationsprüfung und geplanter
   HA-Neustart erst im autorisierten Teil B.
5. Mimir 1.0.0a9 zeigt danach „HA-Anbindung getrennt“. Das ist erwartet:
   Die App bleibt installiert und unverändert, ihr Transport wurde entfernt.
6. Alte mimir_<alte UUID>_signal/configuration-Hinweise nur falls vorhanden
   einzeln entfernen. Stand 20.10.2026, Benni/Claude: keine vorhanden.
   Kein dismiss_all, keine Wildcards oder fremden UUIDs.
7. Terra und Mimir erst nach ausdrücklicher Abnahme von Benni deinstallieren;
   Sicherungen behalten. Keine automatische Deinstallation/DB-Löschung.
   Alte DB mimir bis Beta-Abnahme behalten, Löschen nur mit gesondertem Go
   gemäß [Runbook](operations/wuschel-new-database.md).

### Verbindungsdaten und MQTT-Abnahme in Teil B

Benni überträgt Datenbank-Host und öffentlichen CA-Pfad selbst von Mimir;
Codex liest keine App-Optionen. TLS bleibt verify-full.
MQTT: Benni wählt external und trägt die im privaten Betriebsblatt festgelegten
Brokerdaten samt Benutzer/Passwort selbst ein. Testnachricht über HA-Aktion
mqtt.publish auf wuschel/test/abnahme; kein mosquitto_pub mit Passwort in der Shell.
Nachweis: Verbindungen meldet verbunden und die synthetische Testquelle liefert
den veröffentlichten Wert. Kein Teil-B-Schritt wird in A2 ausgeführt.
