# HTTP/WS API, protocol 1

Alpha-4-Erweiterung (Implementierung, noch keine Releasefreigabe):
[Manual-first Workbench API](alpha4/workbench-api.md) und
[ADR 0003](adr/0003-declarative-platform.md). Die bisherigen Protokoll-1-Routen
bleiben erhalten; deklarative Definitionen, Verwaltung und Diagnose sind additiv.

Phase-1A-Ergänzung: Das Envelope-Feld `fields` enthält mehrere unabhängig validierte
Felder. `contract_health` aggregiert nur Pflichtfelder, `available` nur die deklarierten
Projektionsfelder. `/types` beschreibt bei neuen Typversionen optionale `commands`
(JSON-Schema je Command) und `refresh_inputs`; v1-Typen bleiben kompatibel.
Command-Argumente werden strikt validiert: Fehler → `rejected/invalid_value`, falsche
erwartete Registry-Revision → `rejected/active_revision_conflict`. Wiederholungen gleicher
ID/gleichen Originalinhalts liefern unverändert die persistierte Antwort.
Diagnostics ergänzen `bridge_version`, `bridge_subscriptions`, `ingest_overflow_count`
und `refresh_overflow_count` (Zähler seit Prozessstart).
Readiness benötigt einen initialen Bridge-Snapshot ausschließlich für tatsächlich
benötigte HA-Quellen. Siehe [ADR 0002](adr/0002-phase1a-producer-and-ownership.md).

## Ingress-only setup (before installation identity)

`/api/v1/setup/status` and `/api/v1/setup/bridge` are read-only Ingress routes.
`POST /api/v1/setup/reachability`, `/provision`, `/import`, `/connect` require
JSON plus `X-Setup-CSRF` from status; cross-site requests are rejected. These
routes do not exist on the consumer listener, even with an admin bearer token.
Ordinary API/WS stays unavailable until initialization; UI and health remain
accessible within their original trust boundaries. Responses use static errors,
never credential/exception reflection. No setup endpoint activates a Registry,
installs files in HA, creates a HA helper or restarts HA/App.
See [First Run](first-run.md) for payload confirmations, persistence and gates.

`POST /api/v1/setup/bridge_configure` uses the fixed `core_contracts_bridge`
HA config flow after explicit confirmation; existing entries remain untouched.
It shares the same Ingress/JSON/CSRF boundary and grants no file-install/restart access.

`POST /api/v1/setup/finish` requires `{"confirm":true}`, initialized database and
an active protocol-1 Bridge. It persists only onboarding completion, independently
of Registry/Snapshot readiness, under the same Ingress/JSON/CSRF boundary.

Consumer: Port 8787, `Authorization: Bearer <consumer_token>`; Admin-Token erlaubt
zusätzlich Administration. Der Schlüssel `target_read` („Geräte-Auskunft“) erlaubt
ausschließlich die [Zielabfrage](#zielabfrage-für-lampen-und-rollos).
Ingress: Port 8099, ausschließlich Supervisor-Peer.
Health-Endpunkte auf 8787 benötigen kein Token. JSON-Zeiten sind RFC3339 UTC.
Der Client installiert sich aus `client/` und importiert keinen Plattformcode.

| Methode | `/api/v1/`-Pfad | Ergebnis |
|---|---|---|
| GET | info, types | Installation/Versionen; registrierte Schemas und Parameter |
| GET | contracts, contracts/{id} | Envelopes; disabled ergibt 409 `contract_disabled` |
| GET | snapshot?contracts=id1,id2 | konsistenter Stand einer Publication |
| GET | diagnostics/problems | Service-Zustand und Feldprobleme |
| POST / GET | commands / commands/{id} | persistiertes Command-Ergebnis |
| GET | diagnostics | Admin: Komponenten, Queues, Epoche, Gaps, `database_bytes` |
| GET | sources, bindings, evidence/{source_id}, history/{contract_id} | Admin-Diagnose |
| GET | history/storage | Admin: Größe je Tabelle und Stand des Aufräumens |
| GET | history/days?contract_id=&since=&until=&by= | Admin: Tageswerte vor den letzten 365 Tagen; `by` = day, month oder year |
| POST | history/care/{duplicates,copies}/{preview,start,stop} | Admin: Vorschau, Start und Abbruch. `start` verlangt `preview_at` und `backup_confirmed`, bei duplicates auch `space_confirmed` |
| POST | history/care/condense/{on,off} | Admin: Kürzen nach 365 Tagen; `on` verlangt `backup_confirmed` |
| GET | registry/active, registry/active/export | Revision bzw. reine Konfiguration |
| GET | registry/revisions, registry/revisions/{n} | unveränderliche Historie |
| GET / POST | registry/drafts | offene Entwurfs-Kopfdaten auflisten (`?lifecycle=completed` für abgeschlossene und fortgeführte) / JSON-Konfiguration als Draft importieren |
| GET / PUT | registry/drafts/{id} | lesen / `{config, draft_version}` mit OCC speichern |
| POST | registry/drafts/{id}/validate | Validierung und Diff zur aktiven Revision |
| POST | registry/drafts/{id}/activate | `{draft_version, expected_active_revision}` |
| POST | registry/rollback | `{revision, expected_active_revision}`; neue Revisionsnummer |
| GET / POST | tokens / tokens/rotate | Rollen / `{role}` → einmaliger neuer Token |

Bereich 5 (#75) ergänzt die administrativen POST-Endpunkte
`title-import/preview` und `title-import/stage`. Die Vorschau erhält `source_text`
(strikter v3-Export als JSON-Text), `expected_active_revision`, `mappings`
(Schlüssel = kanonisches JSON-Paar aus context/source_app; Wert = `exclude`
oder `{catalog_id,definition_version,scope,profile}`), optional `include_hidden`,
`excluded_rows` und `resolutions`. Profile: game, music, private. `excluded_rows`
enthält die einbasierten Zeilennummern bewusst ausgeschlossener Einträge.
Musikschlüssel werden automatisch als Titel-allein-Form und sämtliche
Zweiteilungen an ` - ` erzeugt; eine Handtrennung wird nicht verlangt.
Die Prüfung gibt eine `preview_id` aus, sobald alle Entscheidungen vorliegen.
`title-import/stage` und `portable/stage` speichern den geprüften Entwurf mit
`preview_id` und UUID `request_id`. Für die aktive Konfiguration setzt du
`apply_to_active: true` beim Prüfen und übergibst die `preview_id` als
`title_import.preview_id` oder `portable.preview_id` an `registry/batch/preview`.
Der Klassen-Umzug liefert dieselbe Paket-ID. `registry/batch/save` verwendet
die resultierende Batch-ID und eine UUID `request_id`. Schreibaufrufe
benötigen `X-Authoring-Protocol: 2`. Der Paketplan gilt 15 Minuten und ist
an den Eigentümer, das Ziel und die geprüften Versionsstände gebunden.
Grenzwerte, private Berichte und Wiederholung:
[Bereich 5 A2](beta/bereich-5/A2.md).

Commands: `command_id`, `contract_id`, `command`, `args`, `origin {kind,actor,client_name}`,
`issued_at`, `valid_until` (Pflicht), optional `expected_registry_revision`.
In Alpha 1 fordert nur `request_b` an `test.state_machine` eine Transition an.
Der Guard entscheidet. Ergebnisse: accepted, rejected mit Reason, expired,
not_supported, command_id_conflict. Gleiche ID/Inhalt liefert das gespeicherte
Ergebnis; bei DB-Ausfall kein Ack. Beliebige Wertmutation ist nicht vorgesehen.

Für die Oberfläche liefert `GET /api/v1/registry/contract-identifiers` mit
Admin-Rechten die geänderten Vertragskennungen als Zuordnung von
`contract_id` zur aktuellen Kennung. Fehlt ein Eintrag, gilt die `contract_id`.

## Zielabfrage für Lampen und Rollos

`GET /api/v1/registry/active?resource=<contract_id>&binding_revision=<Revision>`
nennt den Vertragsnamen (`display_name`, bei unbenannten Verträgen leer)
und das physische Ziel eines aktiven `resource.light`- oder
`resource.cover`-Vertrags:

```json
{"resource": "<contract_id>", "display_name": "Leselampe", "binding_revision": "<Revision>", "entity_id": "<HA-Entität>"}
```

- Als `resource` kannst du auch die aktuelle Kennung für Plugins verwenden.
  Die Antwort enthält weiterhin die feste `contract_id` als `resource`.
- Schlüssel: `target_read` („Geräte-Auskunft“) oder `admin`. Der Lese-Schlüssel
  erhält 403. `target_read` erhält für jede andere Anfrage 403, auch für den
  WebSocket. Es gelten die üblichen Anfragegrenzen (429).
- Den Schlüssel erzeugst du unter Einstellungen → Zugänge → Zugangsschlüssel für
  Anbindungen mit „Zugangsschlüssel erneuern“; er wird einmal angezeigt.
- `<Revision>` ist der Wert des Felds `binding_revision` aus der Publikation
  genau dieses Vertrags. Er bleibt gültig, solange sich an diesem Vertrag und
  seiner Verdrahtung nichts ändert, auch wenn andere Einträge gespeichert
  werden. Die aktuelle Konfigurationsrevision wird wie bisher angenommen.
- 409: Die Revision ist veraltet. Publikation neu lesen, dann erneut fragen.
  404: Es gibt keinen aktiven Vertrag dieser Art mit dieser Kennung.
- Antworten mit `Cache-Control: no-store`.

### Rohwerte der Raumhelligkeit

`room.dark` Version 2 veröffentlicht zusätzlich `raw_primary`, `raw_secondary`
und `raw_outdoor`: den gemessenen Wert **vor** dem Abzug des Lampenlichts, mit
`measured_at` und `quality` der Messung. Sie sind auch dann vorhanden, wenn eine
Lampenkurve fehlt. Eine Messquelle, die der Vertrag nicht anbindet, ist
`not_applicable`; eine angebundene ohne verwendbaren Wert ist `unknown`. Die
Rohwerte zählen nicht für `available` und die Gesundheit des Vertrags. Alle
Felder der Version 1 bleiben unverändert.

`activity.work_light` geht bei langem „An“ an, gleich an welcher Tasterquelle aus
`button_sources`. Ausgenommen ist der lange Druck, der als Wecken zählt (`wake_only`).
Version 2 hat zusätzlich die freien Eingänge `left` und `left_at`. Verbinde sie mit `left`
und `changed_at` von `presence.hallway`: Dann endet das Arbeitslicht, sobald die Wohnung
nach dem Einschalten verlassen wurde. Ohne die beiden Eingänge bleibt alles wie in Version 1.

## WebSocket

`GET /api/v1/ws` mit Bearer-Header. Zuerst
`{type:"hello", protocol_version:1, expected_installation_id:"..."}`.
Antwort `welcome` oder `installation_mismatch`. Anschließend
`{type:"subscribe", id:"...", contracts:["fixture.echo"]}`; `contracts:null`
abonniert alle aktiven Instanzen. `snapshot` liefert Epoche, Sequenz und Envelopes.
`delta` enthält `prev_seq`, `publication_seq`, Epoche und den konsistenten neuen
Stand. Gelöschte/deaktivierte Instanzen fehlen im neuen Stand.

Mit `protocol_version:2` im `hello` enthält `delta` nur noch die geänderten Verträge in
`contracts` und die Namen entfallener Verträge in `removed`. Alles andere gilt weiter. Die
Kette aus `prev_seq` und `publication_seq` bleibt lückenlos: Betrifft eine Änderung keinen
abonnierten Vertrag, kommt ein leeres `delta`. Leser mit `protocol_version:1` erhalten
unverändert den vollen Stand. `CoreContractsClient` ab 0.2.0 wählt Protokoll 2, setzt den
vollen Stand selbst zusammen und fällt bei einem älteren Server auf Protokoll 1 zurück.

Lücken, Epochenwechsel und langsame Subscriber ergeben `resync_required`.
Es gibt kein Replay; neu subscriben liefert einen atomaren Snapshot. `service_state`
zeigt Readiness und `publication_confirmed`; alte Quality wird bei DB-Ausfall
nicht umgeschrieben. Ping/Pong und `going_away` sind Transportereignisse.

`CoreContractsClient(base_url, token, expected_installation_id)` wird als async
Context Manager verwendet. Methoden: info, snapshot, contract, subscribe
(Async-Iterator), command. Der Client prüft die Installations-ID, resynchronisiert
automatisch und fragt nach verlorener Command-Antwort die stabile ID ab.
Er verändert weder Status noch Quality.
