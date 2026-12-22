# Prisma

Follow the binding [working rules for agents](https://github.com/Levtos/control/blob/main/docs/workflow/working-rules.md),
the [Codex bootstrap](https://github.com/Levtos/control/blob/main/docs/workflow/codex-bootstrap.md)
and ADR 0002. The assignment is the GitHub Issue named by Benni; it states size and scope.

At the beginning of each new agent session, load the current canonical working
rules and the active Issue contract. For resumed work, verify and use the last
checkpoint instead of rereading entire historical threads. Apply the central
context, focused-test, CI-waiting and scope rules; this file adds only Prisma-
specific safeguards. If the central rules cannot be accessed, do not assume an
outdated cached copy is current; report the limitation before implementing.

Repository-specific:

- CI retries restart only failed jobs (`gh run rerun <id> --failed`); locally rerun
  only affected tests. Full release checks and release batching follow the canonical working rules.
- Project baseline: `docs/uebergabe.md` (roles, vocabulary, Beta plan, security rules §10).
- b26 operations: `docs/operations.md` links the settings, system-state and
  self-protection contracts; keep process settings separate from configuration
  drafts. Missing measurements remain unknown. HA interface version 1 and its
  compatibility/recording rules are in `docs/ha-interface.md`.
- Backend, code and identifiers in English; user interface in German (Du-Form, vocabulary §3).
- Never commit real media titles, private data, MQTT addresses of the live system, or secrets.
- Never call tools that return the Wuschel app options (they contain secrets).
- The legacy integration `benni_core_contracts` is not touched.

## Wo liegt was

- `src/core_contracts/`: Backend; Paketgrenzen in `docs/architecture/b25/grenzen.md`.
- Kern: Modell/Qualität/Zeit/Resolver; `rules/` enthält das Konfigurationsformat.
- `runtime`, `producer`, `manual_entry`, `observation_block`, `retention_ops`: Zentrale und Vorgänge.
- `persistence`, `history`, `retention`: gemeinsamer Zustand und Speicherung.
- `management`, `authoring`, `portable`, `validation`: Verwaltung und Konfiguration.
- `api`, `security`, `adapters/`: HTTP, Zugriffsprüfung, HA/MQTT-Anbindung.
- `extensions/catalog/`: Katalogpflege und Wiedergabe.
- `extensions/tc_migration/`: Titelübernahme; darf `catalog` nutzen.
- `extensions/wake/`, `extensions/openings/`: Weckplanung und Öffnungen.
- `slots.py`: Steckplätze; `wiring.py` meldet die Kartuschen ausdrücklich an.
- Steckplätze: Vorgänge/Haken, RULES, PARAMETER_MODELS, SOURCE_PROFILES, ROUTES,
  PORTABLE, VALIDATION, AUTHORING; Kern importiert keine Kartusche.
- `src/prisma_worker/`: isolierter Python-Ausführer, austauschbar und ohne Wissen über
  Prisma; Anschluss nur über `adapters/python_worker.py`. Aufbau, Schutzstufen und
  Bibliotheken in `docs/architecture/python-worker.md`.
- `rules/toolbox.py`, `library/`, `blueprint_changes.py`, `tool_runs.py`: Werkzeuge und
  Baupläne; Aufbau in `docs/architecture/tools-v1.md`.
- `client/`: Clientvertrag. Die HA-Integration liegt in [Levtos/traber](https://github.com/Levtos/traber).
- `frontend/`: deutsche Oberfläche; `wuschel/`: HA-App-Verpackung.
- `tests/areas.json`: Testzuordnung; `dev/area_map.py`: manuelle CI-Neumessung.
- Lokal: `uv run python dev/area_tests.py --changed origin/b26` für b26-Arbeit;
  sonst den passenden Basiszweig ausdrücklich angeben (Werkzeugstandard `origin/b25`).
- Testzuordnung nur über den manuellen CI-Job `area_map` neu messen; Artefakt
  `test-areas` samt Quellrevision prüfen. Die Messung ersetzt keine volle Release-CI.
- `ALL` bedeutet Kernänderung: betroffene Modultests wählen; volle Suite nur in CI.

## Grenzen

Die Paketzuordnung und geprüften Ausnahmen stehen in
`docs/architecture/b25/grenzen.md`: Ein Paket darf nur weiter unten stehende
Pakete importieren. Kein Kernpaket importiert eine Kartusche; nur `app` und
`tooling` dürfen das. Kartuschen dürfen `kernel`, `store`, `rules` und
`management` importieren, nicht `lane`, `adapters` oder `api`. Kartuschen kennen
einander nicht; nur `tc_migration` darf `catalog` benutzen. Die Ausnahmeliste
darf nur kürzer werden. Prüfen mit `uv run lint-imports`.
