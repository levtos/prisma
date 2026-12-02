# Prisma in 1.0.0rc1

Design zur Freigabe in [#181](https://github.com/Levtos/wuschel/issues/181).
Benni hat die Design-Phase am 2. Dezember 2026 freigegeben. Die Baupakete beginnen
nach Claude-Review, Bennis anschließendem Go, dem Merge von b40
([#208](https://github.com/Levtos/wuschel/issues/208)) und unter Beachtung der
Reihenfolge nach [#180](https://github.com/Levtos/wuschel/issues/180). Das
Design beschreibt den vorgeschlagenen Stand für den ersten Release-Kandidaten.
Benni nimmt ihn in HA ab, bevor die HA-Schnittstelle v1 mit 1.0.0 eingefroren wird.

## Namensgeschichte

Mimir war der Name in der Alpha-Phase, Wuschel ist der Name aller Betas und
Prisma ist der Name für Live. Der erste Release-Kandidat trägt bereits Prisma,
damit Benni die Umbenennung vor dem Live-Schalter prüfen kann. Die historischen
Beta-Einträge in beiden CHANGELOG-Dateien behalten ihre ursprüngliche Fassung.
Die beiden neuen Einträge für `1.0.0rc1` erklären den neuen Namen, den
Traber-Wechsel und die Aktion für bestehende HA-Referenzen.

## Inventar

Basis ist [`main` bei `c3d59206`](https://github.com/Levtos/wuschel/tree/c3d59206ee5f88cfe20cfdf7422caa5ffdee7ed8).
Die Zählung erfasst jede Übereinstimmung von `wuschel` ohne Beachtung der
Großschreibung in versionierten Texten (1.800) und separat in versionierten
Dateipfaden (16). Mehrere Treffer auf derselben Zeile zählen einzeln. Generierte
Build-Ausgaben, Binärinhalte, Tags und Installationsdaten liegen außerhalb der
Zählung. Die Zuordnung ist eine Arbeitsaufnahme nach Fundkontext. Die
Ausnahmeliste für CI wird später je Literal und Fundstelle geprüft. Nach dem
b40-Merge ist die Zählung auf dem Bau-Stand zu wiederholen, einschließlich neuer,
verschobener und gelöschter Texte. Auch wenn ein Bereich null Treffer hat, bleiben
seine technischen Schnittstellen Teil des Übernahmetests.

| Bereich | Umbenennen | Bewusst behalten | Alias / Übergang | Beispiel und Behandlung |
|---|---:|---:|---:|---|
| App-Konfiguration | 16 | 4 | 0 | `wuschel/config.yaml`, `repository.yaml`, `wuschel/translations/de.yaml`. Anzeigename und Beschreibung werden Prisma. Slug, Image und zunächst der Store-Link behalten die technische Identität. |
| Python-Paket und Module | 38 | 14 | 1 | `pyproject.toml`, `src/core_contracts/operations.py`, `src/core_contracts/portable.py`. Sichtbare Hilfen und Meldungen ändern. Distribution/CLI, Imports, Exportformate, HTTP-Header und interne Prozessnamen bleiben. Die Projektionsvorschau übernimmt die tatsächliche oder geplante Registry-ID aus Traber. |
| Frontend und i18n | 132 | 39 | 1 | `frontend/index.html`, `frontend/src/i18n/de.json`, `frontend/src/features/catalog/CatalogPage.tsx`. Texte, Titel und neue Download-Dateinamen werden Prisma. Storage-Schlüssel, Paketkennung, technische Asset-Schlüssel, Header und protokollierte Client-ID bleiben. Die Anzeige des HA-Präfixes folgt dem gemeldeten Migrationsstand. |
| Traber / HACS | 7 | 5 | 1 | `custom_components/traber/sensor.py`, `services.yaml`, `manifest.json`, `hacs.json`. Service-Texte werden Prisma. Alte Entity-ID-Vorgaben gehören zum Übergang. Domain, Name Traber und Service-Namen bleiben. Zwei im Basisstand enthaltene GitHub-Links wechseln bei der Auslagerung zu Traber. `hacs.json` hat im Basisstand null Treffer. |
| MQTT-Themen | 0 | 2 | 0 | `dev/b10_import_review.py`, `dev/workbench_alpha10.py`. Die zwei namenshaltigen Themen liegen in synthetischen Testhilfen. Der MQTT-Adapter abonniert konfigurierte Themen. Gespeicherte Quellen und Themen bleiben erhalten. |
| PostgreSQL und Client-Kennungen | 0 | 7 | 0 | `wuschel/config.yaml`, `src/core_contracts/setup.py`, `work_worker.py`. Datenbank- und Rollen-Defaults, tatsächliche Verbindungsparameter einschließlich TLS und technische `application_name`-Werte bleiben. |
| Umgebungsvariablen | 0 | 29 | 0 | `frontend/src/e2e.test.tsx`, `docs/ha-interface.md`. Bestehende `WUSCHEL_*`-Schalter, etwa für E2E und Vertragsaufzeichnung, bleiben als Werkzeug-Schnittstelle. |
| Dateipfade und Host-Erkennung | 0 | 33 | 0 | `wuschel/rootfs/entrypoint.sh`, `frontend/public/herde/`, `src/core_contracts/app.py`. App-Ordner, interne Asset-Dateinamen, Pfade im Container und Ingress-Host-Erkennung bleiben. |
| Doku und Releasehistorie | 111 | 634 | 7 | `README.md`, `docs/naming.md`, `docs/ha-interface.md`, beide CHANGELOG-Dateien. Laufende Anleitungen und neue Betreffzeilen verwenden Prisma. Historische ADRs, Alpha-/Beta-Belege, technische Namen und Links behalten ihren Kontext. Die Schnittstellenspezifikation erhält Prisma-Beispiele und den Übergangshinweis. |
| CI und Werkzeuge | 2 | 40 | 0 | `.github/workflows/ci.yml`, `dev/release_ci.py`, `dev/workbench_demo.py`. Demo-Anzeige ändern. App-Staging und Paket-/Image-Pfade bleiben. GitHub-Repository-Prüfungen werden vor einem GitHub-Rename auf die aktuelle Repository-Identität umgestellt. |
| Tests und Fixtures | 7 | 51 | 635 | `tests/test_bridge_kernel.py`, `tests/fixtures/ha_interface/connected.json`. Neue Oberflächenerwartungen verwenden Prisma. Registry-Übergang und stabile Formate haben getrennte Erwartungen. Die alten Sensor-IDs bleiben als Eingabe für den Migrationsnachweis. |
| **Summe** | **313** | **858** | **645** | **1.816** Treffer. |

Die Basisklassifikation folgt dem heutigen Verwendungszweck. Die GitHub-Links
und Repository-Prüfungen, die der Auslagerung oder dem GitHub-Rename folgen,
werden im Bau auch als Übergang erfasst. Kommentare und historische Belege
werden im Zuge der betroffenen Fundstellen geprüft. Frühere Exportdateien
bleiben lesbar. Ein neuer exportierter Producer-Anzeigename darf sich ändern,
während Formatkennung und Prüfregeln gleich bleiben.

## App-Identität und GitHub-Name

| Entscheidungsvorschlag | Beleg und Auswirkung |
|---|---|
| App-Slug `wuschel`, App-Verzeichnis und GHCR-Image beibehalten. Im Store und in der App steht Prisma. | Supervisor identifiziert die App über `<repository>_<slug>`. App-Systemdaten, Benutzeroptionen und App-Datenpfad sind an diesen Schlüssel gebunden. Die App verwendet denselben Datenbestand und die bestehende Konfiguration. [HA-App-Modell](https://contributors.home-assistant.io/apps/how-apps-work/) · [Supervisor-App-Code](https://github.com/home-assistant/supervisor/blob/d5fee82677cd4fd4cbe4e2a4ec7631d4d656d20f/supervisor/apps/app.py) |
| Bestehende Ingress-Identität behalten. Linktext ändern. | Der Supervisor ordnet Ingress der App über deren vollständigen Slug zu. Das Panel wird unter diesem Schlüssel registriert. Benachrichtigungslinks in `src/core_contracts/notifications.py` und die Host-Erkennung in `src/core_contracts/app.py` verwenden dieselbe Identität. Das bekannte Panel/Lesezeichen, inklusive bestehender relativer Links, bleibt nutzbar. Neue Ingress-Sitzungen funktionieren wie bisher. [Supervisor-Ingress](https://github.com/home-assistant/supervisor/blob/d5fee82677cd4fd4cbe4e2a4ec7631d4d656d20f/supervisor/ingress.py) |
| Das GitHub-Repository kann nach bestandener Probe in `Levtos/prisma` umbenannt werden. Im Supervisor bleibt die ursprünglich eingetragene URL vorerst bytegleich erhalten. | Supervisor speichert die eingetragene URL, baut daraus beim Start den Store und verwendet die kleingeschriebene URL für die ersten acht SHA-1-Hexstellen. `repository.yaml:url` ist ein Metadatenlink, während `source` die Store-Quelle ist. Eine neu eingetragene Prisma-URL erzeugt einen anderen App-Schlüssel. GitHub leitet alte Web- und Git-Aufrufe auf das umbenannte Repo weiter. Die Weiterleitung schreibt die im Supervisor gespeicherte URL nicht um. [GitHub Rename](https://docs.github.com/en/repositories/creating-and-managing-repositories/renaming-a-repository) · [Store-Manager](https://github.com/home-assistant/supervisor/blob/d5fee82677cd4fd4cbe4e2a4ec7631d4d656d20f/supervisor/store/__init__.py) · [Repository-Quelle](https://github.com/home-assistant/supervisor/blob/d5fee82677cd4fd4cbe4e2a4ec7631d4d656d20f/supervisor/store/repository.py) · [Hash](https://github.com/home-assistant/supervisor/blob/d5fee82677cd4fd4cbe4e2a4ec7631d4d656d20f/supervisor/store/utils.py) · [Git-Remote](https://github.com/home-assistant/supervisor/blob/d5fee82677cd4fd4cbe4e2a4ec7631d4d656d20f/supervisor/store/git.py) |
| Die internen Namen bleiben erhalten. | `core_contracts`, `core_contracts_client`, Distribution/CLI `wuschel`, App-Optionsschema, PostgreSQL-Rolle und Datenbank, MQTT-Konfiguration, persistente Pfade und Formatkennungen haben bestehende Konsumenten. `wuschel_<installation_id>_signal` und `_configuration` sind Benachrichtigungskennungen, damit auch bestehende Meldungen über denselben Schlüssel aktualisiert oder geschlossen werden. Sie sind keine Registry-Entitäten. [Heutige Namenskonvention](naming.md) · [HA-Vertrag](ha-interface.md) · [Betrieb](operations.md) |

### Ablauf für Benni beim GitHub-Rename

1. Nach den Bau- und Release-Freigaben zuerst App-Update und HACS-Wechsel nach
   den folgenden Abschnitten abschließen. Für die spätere GitHub-Umbenennung
   vorab mit einem Test-Repo in einem isolierten Supervisor den Übergang
   proben. Eine bereits installierte Dummy-App mit Optionen, einem Marker in
   `/data` und Ingress über die alte Store-Quelle aktualisieren, nachdem das
   Test-Repo bei GitHub umbenannt wurde. Nach Supervisor-Neustart auch einen
   frischen Fetch bzw. Clone aus der unveränderten alten Quelle verifizieren.
   Für die echte App sind zum Start Stand, App-Schlüssel und Erfolg der
   PostgreSQL-Verbindung ausreichend. Werte aus App-Optionen bleiben privat.
2. Der Bau bereitet CI und Store-Promotion auf den neuen GitHub-Namen vor.
   `dev/release_ci.py`, `dev/promote_store.py` und
   `dev/image_package.py` prüfen heute teilweise den alten Namen. Prüfe
   GitHub-Läufe anhand der stabilen Repo-ID und der aktuellen
   Repo-Metadaten. GHCR-Paketpfad und App-Staging behalten ihre eigenen Namen.
   Vorher Actions-Aufrufe, Berechtigungen für dieselben GHCR-Pakete und Pull
   des bestehenden Images prüfen. GitHub leitet `uses: owner/repo@ref`
   für eine dort veröffentlichte Action nicht um. Den alten Namen bei
   GitHub dauerhaft freihalten, da Wiederverwendung die Weiterleitung beendet.
3. Benni benennt das bestehende Repository in GitHub Settings in
   `Levtos/prisma` um. Im HA-App-Store lässt er den vorhandenen Eintrag
   unangetastet und aktualisiert den Store. Neue und bestehende Installationen
   verwenden für dieselbe App-Identität weiterhin die dokumentierte alte
   Store-URL. Lokale Entwickler-Remotes und GitHub-Weblinks dürfen auf den
   neuen Namen wechseln. Im Supervisor findet weder ein zweiter
   Store-Eintrag noch eine Deinstallation oder manuelle Datenkopie statt.
4. Vor Store-Promotion den Fetch über die alte Quelle, gleichbleibenden
   vollständigen App-Slug und den Ingress-Link verifizieren. Update und
   Neustart derselben Installation prüfen. Akzeptanz sind bestehende
   Optionen, dieselbe Installations-ID, vorhandene App-Daten, funktionierender
   Ingress und erfolgreiche Lese-/Schreibprobe über die bestehende
   PostgreSQL-Verbindung mit synthetischen Prüfdaten.
5. Scheitern Redirect, Store-Refresh oder Paketabruf, keine neue Store-URL
   registrieren und das Angebot nicht weiter promoten. Benni kann den
   GitHub-Namen zurückstellen, solange der alte Name frei ist. App und
   Daten bleiben dabei an der vorhandenen Installation. Der Wechsel der
   **eingetragenen** Store-URL bleibt vertagt, bis ein unterstützter
   Identitätsumzug mit Restore- und Ingress-Test nachgewiesen ist. Eine
   normale App-Sicherung ist kein Nachweis für einen neuen Slug und sichert
   keine externe PostgreSQL-Datenbank. Falls Redirect und Rückweg vor rc1
   nicht belastbar nachgewiesen sind, bleibt auch der GitHub-Name vorerst alt.

### Traber als eigenes HACS-Repository

Empfehlung ist `Levtos/traber` für rc1. Eigenständige Updates und
HACS-Installationen bekommen einen klaren Ort. Ein neuer GitHub-Name der App
trifft dann die Traber-Bezugsquelle nicht. Der Verbleib im App-Repo hätte
einfachere atomare Änderungen und keinen einmaligen HACS-Wechsel, koppelt aber
zwei Release-Zyklen. Die Auslagerung braucht deshalb einen getesteten
Kompatibilitätsbereich und eindeutige Verantwortung für die Veröffentlichung.

HACS verwaltet ein benutzerdefiniertes Repository mit GitHub-ID und
`full_name` und hat eine eigene Tabelle bekannter Umbenennungen. Ein
Repo-Rename kann Git-Aufrufe umleiten, die Weiterleitung garantiert aber
keinen korrekten HACS-Download oder automatisches Umtragen eines
benutzerdefinierten Repos. Ein neues Repo hat eine eigene GitHub-ID. HACS
kann den alten Eintrag beim Entladen der Downloadquelle mitsamt installiertem
Code-Verzeichnis entfernen. Deshalb folgt die Neuinstallation der Entfernung
der alten HACS-Downloadquelle **vor einem HA-Neustart**.
[HACS-Registry](https://github.com/hacs/integration/blob/79c9f2a436a03dc38e5ed91defa1b8421bacd396/custom_components/hacs/base.py) ·
[HACS-Download und Uninstall](https://github.com/hacs/integration/blob/79c9f2a436a03dc38e5ed91defa1b8421bacd396/custom_components/hacs/repositories/base.py) ·
[HACS-Bedienung](https://github.com/hacs/documentation/blob/main/source/docs/use/repositories/dashboard.md)

1. Die Bauphase legt nach Freigabe `Levtos/traber` mit
   `custom_components/traber/`, `hacs.json`, Integrationstests,
   Lizenz/Quellenhinweisen und eigener Release-CI an. Aus dem vollständigen
   Git-Verlauf eine gefilterte Historie dieses Pfads und belegter älterer
   Vorgängerpfade extrahieren. Elternpfade, Autoren und Stichproben mit
   `git log --follow` vor und nach dem Filtern vergleichen. Neuer Commit-Graph
   und Quell-SHA werden im neuen Repo dokumentiert. Alte App-Tags und der
   alte HACS-Release bleiben als Bezug für den Rückweg bestehen. Gefilterte
   Historie vor Veröffentlichung auf private Daten und Geheimnisse prüfen.
2. Ersten stabilen Traber-Tag mit Manifest-Version, HACS-Release und
   Matrixnachweis veröffentlichen. Die App dokumentiert den neuen Bezugsort
   und verweist die HACS-Nutzer auf den Wechsel. Aus App-`main` wird die
   zweite aktive Traber-Veröffentlichung erst mit verfügbarem und geprüftem
   neuem Release entfernt. Ältere Tags bleiben lesbar.
3. Benni hält das bisherige Traber-Release als Rückweg bereit. Er entfernt die
   bisherige **HACS-Downloadquelle** der Kategorie Integration, fügt
   `Levtos/traber` einmal als benutzerdefiniertes Repository hinzu und lädt
   die freigegebene Version. Er prüft vor dem Neustart, dass
   `custom_components/traber/manifest.json` wieder mit passender Version
   vorhanden ist. Scheitert der Download, stellt er zuerst den alten Code aus
   dem bisherigen Release wieder her. Nach erneutem Download des neuen Codes
   darf HACS den alten Download nicht mehr verwalten, damit kein späteres
   Entfernen oder Update den neuen Code überschreibt.
4. Benni startet HA einmal neu. Er lässt die in HA eingerichtete Integration
   Traber bestehen. Domain, Config-Entry-ID, Integrationspfad und `unique_id`
   sind dieselben. HA lädt die aktualisierte Integration mit den vorhandenen
   Registry-Einträgen. Der HACS-Eintrag selbst hat eine neue Repository-ID.

### Kompatibilität zwischen App und Traber

- Heute bietet `traber/negotiate` Transportprotokolle 2 und 1,
  `bridge_version` und Capability-Namen an. Die fachliche
  **HA-Schnittstellenversion 1** aus [`ha-interface.md`](ha-interface.md)
  ist eine getrennte Kennung. Der Build ergänzt eine explizite Schnittstellen-
  und Migrationscapability auf dem bereits bestehenden Admin-Kanal.
  Neue Felder oder ein neuer Aufruf werden erst nach beworbener Unterstützung
  gesendet. Eine alte App und alter Traber verwenden die bisherige Aushandlung.
- Die Schnittstellenprüfung vergleicht unterstützte Hauptversionen und die
  für Projektion, v1-Attribute, Dienstaufrufe und Migration je benötigten
  Fähigkeiten. `bridge_version` liefert Diagnose und hilft beim Abgleich mit
  der Freigabematrix. Eine Versionsnummer allein reicht nicht zur Freigabe.
  Beta-Peers ohne explizite Schnittstellenversion verwenden nur den getesteten
  Beta-Kompatibilitätsmodus anhand des vorhandenen Handshakes. Bei
  inkompatibler Hauptversion oder fehlendem Pflichtmerkmal wird der betroffene
  Kanal mit eindeutiger lokaler Diagnose gesperrt. Es werden keine neuen
  Daten oder Aktionen über den inkompatiblen Kanal weitergereicht. Die
  vertragliche `stale`-/`unavailable`-Semantik gilt weiter, die App bleibt
  bedienbar, und die Registry bleibt bis zur korrigierten Paarung erhalten.
- Traber-CI prüft HACS/Manifest, HA-Setup und Registry mit synthetischen
  Eingaben. App-CI behält die Ende-zu-Ende-Prüfung mit dem echten HA-Kern,
  synthetischer App-Projektion und einem auf Commit bzw. Release fixierten
  Traber-Stand. In der Release-Matrix stehen letzte unterstützte Beta
  plus Traber neu, rc1 plus Traber Beta, das freigegebene rc1-Paar und
  inkompatible Peers. Der Beta-Übergang gehört in diese Matrix. Bei Änderungen
  an der Schnittstelle verlinken sich die beiden PRs mit gemeinsamer
  Kompatibilitätsmatrix und unveränderlichen Commit-SHAs. Traber bietet neue
  Fähigkeiten zuerst optional an, die App nutzt sie nach Aushandlung.
  Ab 1.0.0 erlaubt v1 nur additive kompatible Änderungen. Ein Bruch braucht
  einen freigegebenen neuen Hauptvertrag und einen Übergangsplan.

## HA-Registry und Referenzen

Heute registriert Traber eine Sensorplattform. `ContractSensor` schlägt
`sensor.wuschel_<slug>` vor und verwendet
`<installation_id>:<contract_id>` als `unique_id`. Eine eigene
Geräteregistrierung ist im Basisstand nicht implementiert.
HA findet die Registry-Zeile über Entitätsdomain, Integrationsplattform
und `unique_id`. Die Registry-Migration bleibt bei der vorhandenen Zeile.
[Traber-Sensor im Basisstand](https://github.com/Levtos/wuschel/blob/c3d59206ee5f88cfe20cfdf7422caa5ffdee7ed8/custom_components/traber/sensor.py#L56-L65) ·
[HA-Identität](https://contributors.home-assistant.io/core/entities/registry/) ·
[Registry-API](https://github.com/home-assistant/core/blob/2026.10.0/homeassistant/helpers/entity_registry.py)

1. **Vorschau.** Traber liest alle Registry-Zeilen des bestehenden
   Config-Entries, auch deaktivierte, ausgeblendete, momentan nicht
   veröffentlichte und individuell umbenannte Einträge. Er prüft
   Integrationsplattform und die Zuordnung zur Installation über die
   `unique_id`. Der Plan umfasst alle Domains. Für bekannte Standard-IDs
   wird nur der Objektpräfix gewechselt und der vorhandene Suffix erhalten,
   beispielsweise `sensor.wuschel_beispiel_2 → sensor.prisma_beispiel_2`.
   Für eine individuelle ID ohne den alten Präfix bietet Traber eine
   zu bestätigende `prisma_*`-ID an. Bereits passende IDs sind erledigt.
   Fremde, nicht zuordenbare oder kollidierende Ziele werden lokal als
   Konflikt ausgewiesen. Der Lauf wartet auf eine eindeutige Zuordnung.
   Das gilt auch bei gleich normalisierten Vertragsnamen sowie bei Kollisionen
   mit in HA geladenen Entitäten ohne Registry-Eintrag. Der Plan unterscheidet
   deaktivierte Verträge von unerklärten Registry-Zeilen. Letztere werden
   vor Aktivierung geklärt; keine automatische Löschung.
2. **Geräte.** Die Vorschau liest zugehörige Device-Registry-Zeilen, auch
   solche ohne aktive Traber-Entitäten. Für ausschließlich Traber-eigene
   Geräte mit altem Produktnamen wird der vorgesehene Anzeigename Prisma.
   Der sichtbare Benutzername wird bei Bedarf in der Vorschau zur Bestätigung
   angezeigt. Die interne Geräte-ID, `identifiers`, `connections`,
   Config-Entry-Zuordnung und Bereiche bleiben erhalten. Gemeinsam
   genutzte oder fremde Geräte werden gemeldet und nur nach geklärter
   Zuständigkeit geändert. Ein separates „Gerät unter neuer ID“ ist
   für den Umzug nicht erforderlich.
3. **Aktivierung.** Benni bestätigt in HA die lokale Vorschau für das
   verifizierte rc1-Paar. Ein pro Config-Entry persistierter, versionierter
   Migrationsstand und Alt-Neu-Plan (HA Store) wird vor der ersten Änderung
   geschrieben. Traber serialisiert Aktivierung, Projektion und Anlage
   neuer Entitäten während der Umschaltung. Er prüft alte und neue IDs
   unmittelbar vor der Anwendung. Die öffentliche Registry-API
   `async_update_entity(old_id, new_entity_id=...)` setzt die jeweilige
   `entity_id` am bestehenden Datensatz. `unique_id`, Registry-ID,
   Gerätereferenz, Nutzerattribute und Aktivierungsstatus bleiben erhalten.
   Neue Sensoren schlagen nach der Aktivierung Prisma-IDs vor. App-Ansichten
   wie die Katalog-Projektionsvorschau verwenden die von Traber aufgelöste
   Zuordnung, einschließlich benannter Abweichungen. Die App erzeugt keine
   parallelen Ersatzsensoren.
4. **Abbruch und Wiederanlauf.** Ein Wiederanlauf liest die Registry zu jeder
   geplanten `unique_id`. Bei bereits passender Ziel-ID fährt er mit dem
   nächsten Schritt fort. Ein Zielkonflikt oder eine unerwartet geänderte
   Zuordnung hält den Rest an. Der Plan bleibt sichtbar und nach
   Konfliktbehebung fortsetzbar. Erfolg wird erst nach Vollständigkeitsprüfung
   geschrieben. Neue Projektionen können bis zum Wiederanlauf gepuffert oder
   nach bestehender Traber-Semantik neu angefordert werden. Ein separater
   dauerhafter Präfix-Alias in HA würde doppelte Entitäten schaffen. Das
   Alt-Neu-Verzeichnis und der Beta-Übergangsmodus decken den Übergang ab.
5. **Verlauf.** Recorder verarbeitet das Registry-Update mit alter und
   neuer Entity-ID und migriert Zustandsmetadaten sowie, soweit anwendbar,
   die Metadaten der Statistik. Traber benutzt den normalen Registry-Pfad
   bei laufendem Recorder. Ist die Ziel-ID bereits historisch belegt, kann
   die Recorder-Migration kollidieren, auch wenn die Registry frei ist.
   Prüfe vorab öffentlich abfragbare Verlaufs-/Statistikdaten, soweit
   verfügbar, und prüfe Recorder nach dem Wechsel. Bei Konflikten bleibt
   die alte Historie erhalten und der Befund wird lokal angezeigt.
   Ein Stopp zwischen Registry-Ereignis und Recorder-Verarbeitung ist
   gesondert zu prüfen. Das Design verspricht keine Zusammenführung
   kollidierender Historien und sieht keine direkten SQL-Eingriffe vor.
   [Recorder 2026.10.0](https://github.com/home-assistant/core/blob/2026.10.0/homeassistant/components/recorder/entity_registry.py) ·
   [HA-Ereignis](https://www.home-assistant.io/docs/configuration/events/#entity_registry_updated)

### Reihenfolge und Verhalten bei Abweichung

| Installation | Verhalten |
|---|---|
| **Empfohlen:** App per bisheriger Store-Quelle auf rc1 aktualisieren → Traber aus dem neuen HACS-Repo aktualisieren → HA neu starten → Vorschau prüfen und aktivieren | Mit dem alten Traber hält rc1 die bestehende Beta-Projektion aufrecht. Sobald beide Seiten die nötigen Fähigkeiten und dieselbe Installations-ID bestätigen, ist die lokale Vorschau aktivierbar. Benni prüft sie vor dem Umschalten. |
| Traber zuerst, Beta-App läuft weiter | Traber lädt den bestehenden Config-Entry, bietet seine neue Capability an und arbeitet bis zur kompatiblen App und Bestätigung im Beta-Modus. Kein Registry-Umbau. Der nächste erfolgreiche Handshake schaltet die Vorschau frei. |
| Kein gemeinsamer Vertrag oder Timeout vor Aktivierung | Registry bleibt im letzten Stand. Diagnose nennt fehlende Fähigkeit oder inkompatiblen Peer. Nach passendem Update verbindet sich der Kanal erneut. HA-Consumer erkennen die bestehende Ausfallsemantik. |
| App-Rollback nach Aktivierung | Die Registry bleibt auf Prisma. Der neue Traber erkennt die gespeicherte Phase, hält sie auch mit einer kompatiblen Beta-App und verwendet Prisma für weitere anlegbare Sensoren. Ein Rollback auf alten Traber ist vor Aktivierung möglich. Danach zuerst den begleiteten, vorab getesteten Rückweg mit dem lokalen Plan prüfen, insbesondere Registry, Referenzen, Verlauf und Neuaufnahmen. Der alte Traber kann durch die alte ID-Vorgabe sonst Namen erneut vermischen. |

### Lokale Liste für Benni

Traber stellt für HA-Administratoren vor der Bestätigung und nach dem Lauf
eine lokale Vorschau bzw. einen Bericht im HA-Kontext bereit. Die Vorschau
enthält Alt-ID, Ziel-ID, Aktion und Konflikt. Sie ist als lokale Datei
herunterladbar. Sie enthält nur die für den Umstieg erforderlichen IDs und
Fundstellen, keine App-Optionen, Zustandswerte, Medien oder Verbindungsdaten.
Es gibt keinen Upload, keinen Eintrag in GitHub und keine private Fixture.

Ein lokal gestarteter Prüflauf filtert die eigene HA-Konfiguration gegen die
Alt-Neu-Liste. Er liest Dashboard-Konfigurationen über die authentifizierte
Lovelace-Schnittstelle und die von Benni erreichbaren YAML-Konfigurationen
einschließlich Includes. Er sucht in Automation, Skripten, Szenen, Gruppen,
Blueprint-Eingaben, Recorder-Filtern und Templates sowie in erreichbaren
Engine-Konfigurationen. Für jeden Treffer zeigt er Objekt, Konfigurationspfad
bzw. Datei und Zeile sowie Ersatz-ID. Der Lauf ist lesend. Bei direkt
referenzierten Geräten bleibt die Geräte-ID erhalten. Dynamisch gebildete
IDs, externe Repos, unlesbare oder nicht vom Prüflauf erreichbare Quellen
werden als manuell zu prüfende Bereiche ausgewiesen. Der Bericht
unterscheidet sichere Treffer und mögliche Template-Treffer.

Benni überprüft und korrigiert die betroffenen Referenzen in einer
Wartungsphase, beginnend mit Automationen und Engines, die Aktionen auslösen.
Vor Aktivierung hält er die betroffenen Aktionen während der Umschaltung an.
Danach lädt er geänderte Konfigurationen neu, prüft Bericht und
Automations-Traces erneut und gibt die Aktionen wieder frei.
[Lovelace-Konfigurations-API](https://github.com/home-assistant/core/blob/2026.10.0/homeassistant/components/lovelace/websocket.py) ·
[HA-Automationsdiagnose](https://www.home-assistant.io/docs/automation/troubleshooting/)

## CI-Regel für sichtbare Texte

Ein verpflichtender Job prüft ohne Beachtung der Großschreibung jedes
`wuschel` in sichtbaren Produkttexten. Die Eingaben sind Frontend-i18n in
allen Sprachen einschließlich neuer Dateien, HTML-Titel und sichtbare
Komponenten-Strings, generierte Labels (auch ARIA), Service-Beschreibungen,
Traber-Übersetzungen, App- und Store-Metadaten, App-Optionstexte, sichtbare
Backend-Fehler, Benachrichtigungen, Export-Dateinamen sowie aktuelle
Nutzerdokumentation. Die Prüfung deckt übersetzte bzw. gerenderte Werte und
hart codierte Texte ab. Eine DOM-Stichprobe für Startseite, Ersteinrichtung,
Status, HA-Anbindung und Exporte fängt aus mehreren Fragmenten
zusammengesetzte Namen ab. Von Nutzern bereitgestellte Bezeichnungen werden
mit synthetischen Eingaben vom Prüfbereich unterschieden.

| Erlaubte Fundstelle | Begrenzung |
|---|---|
| `CHANGELOG.md` und `wuschel/CHANGELOG.md` | Historische Abschnitte vor rc1 inklusive Beta-Überschriften. Neue Abschnitte prüfen. |
| Design, Namensgeschichte, Übergangshinweise und historische Nachweise | Exakt je Abschnitt bzw. historischer Fundstelle. Neue aktive Produkttexte bleiben im Prüfbereich. |
| Technische Identitäten | Exakte Pfade bzw. strukturierte Felder plus Literal, etwa Store-URL, `slug`, GHCR-Image, CLI-/Paketnamen, Formatkennungen, technische IDs und Header. Namen im umgebenden Freitext werden weiter geprüft. |
| Registry-Migration und HACS-Umzug | Eng begrenzt auf alte IDs in Migrationshinweisen, lokalen Berichten und synthetischen Legacy-Fixtures sowie den alten HACS-Quelllink in der Anleitung. |

Die Ausnahmeliste enthält je Eintrag Pfad, Feld/Abschnitt, exaktes Literal
und Grund. Übrige Funde melden Pfad und Feld bzw. Zeile und brechen CI ab.
Veraltete oder zu breite Ausnahmen werden mit Fixtures geprüft. Ein
Negativtest führt je einen Rückfall in einem UI-String, in einer Übersetzung,
in einem sichtbaren Backend-Text und als zweites Wort neben einer erlaubten
technischen Identität ein. Auf App- und Traber-Seite prüft die jeweilige CI ihre
eigenen Texte. Der rc1-Matrixlauf prüft das Paar.

## Test- und Bauplan

| Prüfung | Abnahme |
|---|---|
| Registry-Test im echten HA-Kern | Bestehende aktive, deaktivierte, nicht geladene und individuell benannte Einträge migrieren. Nachweis gleicher Registry-ID, `unique_id`, Config-Entry-ID, Gerätebindungen und Benutzerattribute. Fremde IDs bleiben erhalten. Kollision, Meldung, Konfliktbehebung, Wiederanlauf nach Teilfortschritt und zweiter Lauf erzeugen keine Dubletten oder Umbenennungsschleifen. Der Soll-Ist-Abgleich enthält auch ältere Einträge, die in der Startprojektion fehlen. |
| Recorder | Vorher synthetische Zustände/Statistik erzeugen und nachher über dieselbe HA-Instanz unter der neuen ID abrufen. Recorder-Neustart, belegtes Ziel und Abbruch um das Registry-Event prüfen. Ausfall und nicht migrierbare Historie lokal nachvollziehen. |
| Update-Reihenfolge und HA-Vertrag | App zuerst, Traber zuerst, HA-Neustart vor HACS-Download im isolierten Test, inkompatibler Peer, Abbruch, App-Rollback und Neuinstallation abdecken. Die erwarteten HA-Ausgaben aus `test_frozen_ha_interface_v1` belegen Prisma-IDs bei sonst gleichem Vertrag. Alte Fixtures dienen als Migrationseingabe. Neuaufzeichnung erfolgt bewusst über den bestehenden Aufzeichnungsmechanismus. |
| Neustart ohne Neueinrichtung | Isolierter App-/Supervisor-/HA-Neustart mit vorhandener Installation und PostgreSQL 14+ mit synthetischem Bestand. Gleiche App- und Installations-ID, persistente Optionen und Dateien, Ingress und Benachrichtigungslinks, PostgreSQL lesen/schreiben und MQTT-Abonnements. Für HACS Wechsel der Quelle und gleicher HA-Config-Entry nach Restart. Für GitHub-Rename die alte Store-Quelle einschließlich frischem Git-Abruf prüfen. |
| Lokaler Bericht und Textprüfung | Synthetische Storage- und YAML-Dashboards, Automationen und Templates erkennen. Dynamische Referenzen als Prüfpunkte ausweisen. Keine Konfigurationsmutation oder Datenübertragung. Positiv-/Negativfälle für CI-Ausnahmen nachweisen. |

Die Basis für den lokalen HA-Kernel-Test ist die zum Bauzeitpunkt in
`.github/workflows/ci.yml` festgeschriebene Umgebung. Im Design-Stand
sind das Python 3.14.5, Home Assistant 2026.10.0, asyncpg 0.32.0,
pydantic 2.12.5, pytest 9.0.2 und pytest-asyncio 1.3.0. Vor einem
Traber-Push gelten die Repository-Regeln für diesen Test. Vor Release läuft
die vollständige CI. Benni prüft das angebotene Paar und seinen Übergang in HA,
bevor er Live freigibt.

| Paket für rc1 | Umfang ca. | Ergebnis und Nachweis |
|---|---:|---|
| 1. Bestand nach b40 und sichtbare Namen | 2 Arbeitstage | Inventar aktualisieren, App/Store, Frontend, Backend, Traber-Texte und Doku nachziehen, Changelog vorbereiten. Sichtprüfung auf Basis des aktuellen b40-Standes. |
| 2. Traber-Registry, Verlauf und lokaler Bericht | 4–5 Arbeitstage | Registry-Plan, Konfliktbehandlung, Aktivierung und Weiterlauf, lokale Verbraucherliste, echte HA-Migrations- und Recorder-Tests. |
| 3. Schnittstellenprüfung und Paar-Matrix | 2–3 Arbeitstage | Negotiation, Diagnose bei Versionskonflikten, Beta-Pfade, HA-Snapshots und Integrationsmatrix. Abnahme an gepinnten Quellständen aus beiden Repos. |
| 4. Traber-Auslagerung und Release | 2–3 Arbeitstage | Gefilterte und geprüfte Historie, eigene CI und HACS-Release, App-CI an gepinnter Traber-Version und durchgespielter HACS-Wechsel. HACS bleibt als Releasekanal eigenständig. |
| 5. Textprüfung, RC-Freigabe und Repo-Rename | 2–3 Arbeitstage | CI-Prüfung und Ausnahmen, beide CHANGELOG-Einträge, vollständige CI, Neustartprobe und GitHub-Redirect-Probe. Veröffentlichung und Installation folgen Claude-Review und Bennis Go. Benni führt den GitHub-Rename nach der Probe aus. |

## Offene Entscheidungen für Benni

1. **GitHub-Rename und Store-Quelle.** Empfehlung: `Levtos/prisma` nach
   bestandener Redirect-/Store-/GHCR-Probe umbenennen. Die bisherige Store-URL,
   App-Slug und Ingress-Identität bleiben bestehen. Bei erfolgloser Probe
   den GitHub-Rename vertagen.
2. **Traber-Verteilung.** Empfehlung: `Levtos/traber` mit eigener stabiler
   HACS-Version und gefilterter Git-Historie für rc1 freigeben. Benni wechselt
   die HACS-Quelle einmal; HA behält seinen Traber-Config-Entry.
3. **Individuelle Entitäts- und Gerätenamen.** Empfehlung: Für alle betroffenen
   Entity-IDs eindeutige Prisma-Ziele vorschlagen und individuelle IDs bzw.
   sichtbare Nutzer-Gerätenamen in der Vorschau ausdrücklich bestätigen.
   Gemeinsam genutzte Geräte und mehrdeutige Zuordnungen einzeln entscheiden.
4. **Umschaltzeitpunkt und Referenzen.** Empfehlung: Nach App- und
   Traber-Update die Referenzliste lokal erzeugen und vor Aktivierung
   prüfen. Schreibende Automationen danach anhand ihrer Traces freigeben.
   Ungeklärte Registry-/Recorder-Konflikte vor dem Live-Schalter beheben.
