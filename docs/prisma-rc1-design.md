# Prisma in 1.0.0rc1

Ziel von rc1 ist, die HA-Schnittstelle v1 für eine Installation und einen
Nutzer unter dem Namen Prisma einzufrieren. Benni prüft den Release-Kandidaten
vor dem Live-Schalter. Die Bauphase beginnt nach Claude-Review, Bennis Go und
dem Merge von b40 ([#208](https://github.com/Levtos/prisma/issues/208)).
Die Reihenfolge nach [#180](https://github.com/Levtos/prisma/issues/180) gilt
weiterhin. [Auftrag #181](https://github.com/Levtos/prisma/issues/181) ·
[Claude-Review](https://github.com/Levtos/prisma/pull/251#issuecomment-7361763182)

## Namensgeschichte

Mimir war der Name in der Alpha-Phase, Wuschel ist der Name aller Betas und
Prisma ist der Name für Live. Der erste Release-Kandidat trägt bereits Prisma.
Die historischen Beta-Einträge in beiden CHANGELOG-Dateien bleiben unverändert.
Die neuen Einträge für `1.0.0rc1` erklären den neuen Namen, die
Entitätsmigration und welche bestehenden HA-Referenzen nachzuziehen sind.
Sie werden mit der späteren Versionsänderung eingecheckt.

## Inventar

Basis ist [`main` nach b40 bei `4440b16`](https://github.com/Levtos/prisma/tree/4440b16e677e4abc9b160c4637be17ceea91d84b).
Die Zählung erfasst jede Übereinstimmung von `wuschel` ohne Beachtung der
Großschreibung in versionierten Texten (1.822) und separat in versionierten
Dateipfaden (16). Mehrere Treffer auf derselben Zeile zählen einzeln. Generierte
Build-Ausgaben, Binärinhalte, Tags und Installationsdaten liegen außerhalb der
Zählung. Die Zuordnung ist eine Arbeitsaufnahme nach Fundkontext. Die
Ausnahmeliste für CI wird je Pfad und Literal geprüft. Gegenüber dem
Design-Stand kamen 22 Fundstellen im Design und in der Releasehistorie hinzu.
Sie bleiben als historische und technische Belege erhalten.

| Bereich | Umbenennen | Bewusst behalten | Alias / Übergang | Beispiel und Behandlung |
|---|---:|---:|---:|---|
| App-Konfiguration | 16 | 4 | 0 | `wuschel/config.yaml`, `repository.yaml`, `wuschel/translations/de.yaml`. Anzeigename und Beschreibung werden Prisma. Slug, Image und der Store-Link behalten die technische Identität. |
| Python-Paket und Module | 38 | 14 | 1 | `pyproject.toml`, `src/core_contracts/operations.py`, `src/core_contracts/portable.py`. Sichtbare Hilfen und Meldungen ändern. Distribution/CLI, Imports, Exportformate, HTTP-Header und interne Prozessnamen bleiben. Ausgaben mit HA-Entitätsbeispielen folgen dem Prisma-Präfix. |
| Frontend und i18n | 132 | 39 | 1 | `frontend/index.html`, `frontend/src/i18n/de.json`, `frontend/src/features/catalog/CatalogPage.tsx`. Texte, Titel und neue Download-Dateinamen werden Prisma. Storage-Schlüssel, Paketkennung, technische Asset-Schlüssel, Header und protokollierte Client-ID bleiben. Sichtbare Hinweise erklären den Prisma-Präfix. |
| Traber / HACS | 7 | 5 | 1 | `custom_components/traber/sensor.py`, `services.yaml`, `manifest.json`, `hacs.json`. Service-Texte werden Prisma. Alte Entity-ID-Vorgaben gehören zum Übergang. Domain, Name Traber und Service-Namen bleiben. Die bestehenden GitHub-Links bleiben für rc1 bestehen. `hacs.json` hat im Basisstand null Treffer. |
| MQTT-Themen | 0 | 2 | 0 | `dev/b10_import_review.py`, `dev/workbench_alpha10.py`. Die zwei namenshaltigen Themen liegen in synthetischen Testhilfen. Der MQTT-Adapter abonniert konfigurierte Themen. Gespeicherte Quellen und Themen bleiben erhalten. |
| PostgreSQL und Client-Kennungen | 0 | 7 | 0 | `wuschel/config.yaml`, `src/core_contracts/setup.py`, `work_worker.py`. Datenbank- und Rollen-Defaults, tatsächliche Verbindungsparameter einschließlich TLS und technische `application_name`-Werte bleiben. |
| Umgebungsvariablen | 0 | 29 | 0 | `frontend/src/e2e.test.tsx`, `docs/ha-interface.md`. Bestehende `WUSCHEL_*`-Schalter, etwa für E2E und Vertragsaufzeichnung, bleiben als Werkzeug-Schnittstelle. |
| Dateipfade und Host-Erkennung | 0 | 33 | 0 | `wuschel/rootfs/entrypoint.sh`, `frontend/public/herde/`, `src/core_contracts/app.py`. App-Ordner, interne Asset-Dateinamen, Pfade im Container und Ingress-Host-Erkennung bleiben. |
| Doku und Releasehistorie | 111 | 656 | 7 | `README.md`, `docs/naming.md`, `docs/ha-interface.md`, beide CHANGELOG-Dateien. Laufende Anleitungen und neue Betreffzeilen verwenden Prisma. Historische ADRs, Alpha-/Beta-Belege, technische Namen und Links behalten ihren Kontext. Die Schnittstellenspezifikation erhält Prisma-Beispiele und den Übergangshinweis. |
| CI und Werkzeuge | 2 | 40 | 0 | `.github/workflows/ci.yml`, `dev/release_ci.py`, `dev/workbench_demo.py`. Demo-Anzeige ändern. App-Staging und Paket-/Image-Pfade bleiben. Die neue Textprüfung ist statisch. |
| Tests und Fixtures | 7 | 51 | 635 | `tests/test_bridge_kernel.py`, `tests/fixtures/ha_interface/connected.json`. Neue Oberflächenerwartungen verwenden Prisma. Registry-Übergang und stabile Formate haben getrennte Erwartungen. Die alten Sensor-IDs bleiben als Eingabe für den Migrationsnachweis. |
| **Summe** | **313** | **880** | **645** | **1.838** Treffer. |

## Technische Identitäten

| Entscheidung | Beleg und Auswirkung |
|---|---|
| Slug `wuschel`, App-Verzeichnis, GHCR-Image und Store-URL bleiben. In App und Store steht Prisma. | Der Supervisor identifiziert die Installation über `<repository>_<slug>`. App-Datenpfad und Optionen sind an diesen Schlüssel gebunden. Das Update verwendet dieselbe Installation. [HA-App-Modell](https://contributors.home-assistant.io/apps/how-apps-work/) · [Supervisor-App-Code](https://github.com/home-assistant/supervisor/blob/d5fee82677cd4fd4cbe4e2a4ec7631d4d656d20f/supervisor/apps/app.py) |
| Ingress-Identität bleibt. Der Linktext wird Prisma. | Der Supervisor registriert das Ingress-Panel unter dem vollständigen App-Slug. Derselbe Slug hält bestehende Links und die Host-Erkennung in `src/core_contracts/app.py` gültig. [Supervisor-Ingress](https://github.com/home-assistant/supervisor/blob/d5fee82677cd4fd4cbe4e2a4ec7631d4d656d20f/supervisor/ingress.py) |
| Interne Namen bleiben. | `core_contracts`, `core_contracts_client`, Distribution/CLI `wuschel`, App-Optionsschema, PostgreSQL-Rolle und Datenbank, MQTT-Konfiguration, persistente Pfade und Formatkennungen haben bestehende Konsumenten. Die Benachrichtigungskennungen `wuschel_<installation_id>_signal` und `_configuration` halten bestehende Meldungen aktualisierbar. [Namenskonvention](naming.md) · [HA-Vertrag](ha-interface.md) · [Betrieb](operations.md) |

## Automatische Registry-Migration

Beim Setup des bestehenden Traber-Config-Entries läuft die Migration
automatisch, sobald die App im bestehenden Bridge-Handshake die
Prisma-Migrationsfähigkeit meldet. Die App sendet die Meldung erst, wenn
Traber sie über die bestehende Capability-Liste angekündigt hat. Verbindet
sich eine fähige App erst nach dem Setup, startet derselbe Schritt beim ersten
passenden Handshake vor der Anlage der Sensoren aus der rc1-Projektion.

- Traber prüft alle eigenen Registry-Zeilen dieses Config-Entries, auch
  deaktivierte und zurzeit nicht geladene. Für `*.wuschel_<suffix>` ersetzt
  er den Präfix durch `prisma_`. Domain und Suffix bleiben erhalten, etwa
  `sensor.wuschel_beispiel_2 → sensor.prisma_beispiel_2`.
- `entity_registry.async_migrate_entries` bzw.
  `async_update_entity(new_entity_id=...)` ändert die Entity-ID an der
  bestehenden Zeile. Die `unique_id` `<installation_id>:<contract_id>`
  bleibt erhalten. Der Lauf ist idempotent, da bereits umbenannte Einträge
  nicht mehr in das alte Muster fallen. IDs außerhalb des Musters bleiben
  erhalten. Neue Sensoren erhalten nach der Umstellung `prisma_*`.
- Ist eine Ziel-ID belegt, überspringt Traber die Zeile und legt einen
  HA-Reparaturhinweis mit Alt- und Ziel-ID an. Die alte Zeile bleibt mit ihrer
  `unique_id` aktivierbar, ohne einen zweiten Sensor anzulegen. Nach Freigabe
  des Ziels migriert der nächste Setup-Lauf dieselbe Registry-Zeile. Die
  Reparatur ist vor der Live-Freigabe zu erledigen.

[Traber-Sensor im Basisstand](https://github.com/Levtos/prisma/blob/c3d59206ee5f88cfe20cfdf7422caa5ffdee7ed8/custom_components/traber/sensor.py#L56-L65) ·
[HA-Registry-API](https://github.com/home-assistant/core/blob/2026.10.0/homeassistant/helpers/entity_registry.py)

Der Recorder reagiert auf die Änderung der Entity-ID. Ein synthetischer Test
im echten HA-Kern zeichnet einen Zustand unter der alten ID auf, führt die
Umbenennung aus und ruft diesen Verlauf unter der neuen ID ab.
[HA-Recorder](https://github.com/home-assistant/core/blob/2026.10.0/homeassistant/components/recorder/entity_registry.py)

Claude erstellt die Liste der Dashboards, Automationen und Templates mit
`wuschel_`-Referenzen vor und nach der Umstellung live über die HA-Suche.

### Kompatibilität in beiden Update-Reihenfolgen

| Kombination | Erwartung im jeweiligen Test |
|---|---|
| rc1-App mit altem Traber | Verbindung und Projektion laufen wie bisher. Die Registry bleibt unverändert. |
| Neuer Traber mit b40-App | Verbindung und Projektion laufen zunächst unter dem bisherigen Präfix. Die Registry bleibt unverändert, bis die App die Fähigkeit meldet. Der Test aktualisiert anschließend auf rc1 und weist die Umstellung beim ersten passenden Handshake nach. |

### Rollback

Die Registry bleibt auf `prisma_*`, ein alter Traber benennt bestehende
Zeilen nicht zurück und nur neu angelegte Sensoren bekämen den alten Präfix.

## Statische CI-Textprüfung

CI sucht unabhängig von der Großschreibung nach `wuschel` in den
i18n-Dateien, im Titel der `index.html`, in Name und Beschreibung der App,
in den Übersetzungen von App und Traber, in `services.yaml` und in sichtbaren
Backend-Meldungen. Die Ausnahmeliste enthält je Eintrag Pfad, exaktes Literal
und Grund. Sie erfasst nur bewusst behaltene technische Identitäten und
erforderliche historische oder erklärende Nennungen. Die unveränderte
CHANGELOG-Historie bis einschließlich Beta bleibt von der Prüfung neuer
Produkttexte ausgenommen. Ein Rückfall ohne Ausnahme lässt CI mit Pfad und
Fundstelle fehlschlagen.

## Baupakete

Die Schätzungen gelten für die Umsetzung nach Go und b40. Review und Bennis
Live-Abnahme kommen anschließend.

| Paket | Umfang | Abnahme |
|---|---:|---|
| 1. Produktname, Doku und CI | ca. 1 Arbeitstag | Inventar nach b40 abgleichen. App- und Store-Anzeige, Frontend, i18n und sichtbare Backend- und Traber-Texte auf Prisma umstellen. HA-Vertrag und beide CHANGELOG-Einträge aktualisieren. Statische CI-Prüfung mit einem erlaubten und einem abgelehnten Fund nachweisen. |
| 2. Traber-Migration und Bridge-Fähigkeit | ca. 1–1,5 Arbeitstage | Registry-Setup, Reparaturhinweis und beide Update-Reihenfolgen testen. Der Registry-Test deckt stabile `unique_id`, erhaltene Zeilen, belegtes Ziel, Wiederholung und neue Prisma-Sensoren ab. Der einzelne Recorder-Test belegt abrufbaren Verlauf nach der Umbenennung. Der bestehende HA-Vertragstest fixiert Prisma-IDs bei sonst gleichen Zuständen und Attributen. |
| 3. RC und Wiederanlauf | ca. 0,5 Arbeitstag | Volle Release-CI für das Paar. Bei der Abnahme nach Update und Neustart dieselbe App und denselben Traber-Config-Entry sowie funktionierenden Ingress und die bestehende PostgreSQL-Verbindung prüfen. |

## Nach rc1

Benni benennt das GitHub-Repository live in `Levtos/prisma` um. Die
eingetragene Store-URL im Supervisor bleibt unverändert und nutzt die
GitHub-Weiterleitung. Der Supervisor berechnet den App-Präfix aus der
eingetragenen URL. Schlägt der Store-Abruf fehl, läuft die installierte App
weiter und Benni setzt den GitHub-Repository-Namen zurück.
[GitHub-Weiterleitung](https://docs.github.com/en/repositories/creating-and-managing-repositories/renaming-a-repository) ·
[Supervisor-Store](https://github.com/home-assistant/supervisor/blob/d5fee82677cd4fd4cbe4e2a4ec7631d4d656d20f/supervisor/store/__init__.py) ·
[URL-Hash](https://github.com/home-assistant/supervisor/blob/d5fee82677cd4fd4cbe4e2a4ec7631d4d656d20f/supervisor/store/utils.py)

Die Auslagerung nach [Levtos/traber](https://github.com/Levtos/traber) erfolgt
separat. Das dortige README beschreibt den HACS-Wechsel. Entitäten,
HA-Schnittstelle, Traber-Domain, `unique_id` und App-Slug bleiben erhalten.
Die [HA-Schnittstellendokumentation](ha-interface.md#gemeinsame-tests-mit-traber)
beschreibt die Tests in beiden Repositories.
