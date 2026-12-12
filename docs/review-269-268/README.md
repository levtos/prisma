# Gemeinsame Prisma-Version · Review und Release-Vorbereitung

Kandidat 1.1.0 · [Freigegebenes Design 22de501](https://github.com/levtos/prisma/pull/270#issuecomment-7654851747). Die Go-Kommentare in #269 und #268 gelten für die Umsetzung. Abschlussreview und Freigabe zur Veröffentlichung stehen aus.

| Paket | Gegenstand für Claude | Stand |
|---|---|---|
| 1 · [#269](https://github.com/Levtos/prisma/issues/269) | [M8 und Kaleido-Vertrag](m8.md) · vollständige Ziele, Schreibgrenze, UUID und Beleg | 3d5e6b9. Kaleido bleibt gesperrt |
| 2 · [#268](https://github.com/Levtos/prisma/issues/268) | [Netflix](netflix.md) · Auswahl vor Lookup, vorläufige Evidenz und Aufnahme ohne Zählung | 4f3f13c · v2 mit optionaler Quelle |
| 3 · [#106](https://github.com/Levtos/prisma/issues/106) | [Draft #267](https://github.com/Levtos/prisma/pull/267) · Rechte, Lastschutz, Projektion im Leseprozess | 2994742 mit Nachweisen in 0df7b66. Reale Abnahme offen |

Die vollständigen Commit- und Tree-IDs sowie die CI-Läufe stehen beim [gemeinsamen Integrations-PR](https://github.com/levtos/prisma/pulls?q=is%3Apr+head%3Acodex%2Fprisma-integration-269-268). Maßgeblich ist sein letzter geprüfter Stand.

## Ein gemeinsamer Ablauf

1. Claude prüft beide Designs in diesem PR mit getrenntem Ergebnis je Issue. Benni dokumentiert das Go je Issue als Kommentar mit „Go“. Das bestehende MCP-Review bleibt beim Implementierungsstand. Keine zusätzliche Designrunde für MCP.
2. Nach Freigabe M8 zuerst, dann Netflix in getrennten Änderungen. Den geprüften Stand von #267 unverändert als Grundlage der gemeinsamen Integration übernehmen. Abweichungen und Reviewkorrekturen denselben Paketen zuordnen. Kein Zwischenrelease.
3. Lokal nur die betroffenen Fälle der beiden Prüfpläne und geänderte Schnittstellen prüfen. M8 mit Authoring, Aktivierungsdialog, Linux-Auftrag und PostgreSQL, Netflix mit Titelparser, Hierarchie, Playback und Vorlagen-Roundtrip. Paketgrenzen, Format, Lint und Typen passend zum Diff prüfen. Synthetische Daten und isolierte Umgebung verwenden.
4. Gemeinsame Gegenprobe mit einem Netflix-Katalogeintrag zwischen Vorschau und Commit. Bestehende Revisionsregeln gelten weiter. Bei gleichen Vorbedingungen entscheidet die konkrete Folgenliste. MCP darf weder eine Aktivierung auslösen noch private Titel oder Schlüssel offenlegen. Betrieb bei ausgeschaltetem Listener prüfen.
5. Version und deutschen CHANGELOG im selben Release-Diff vorbereiten. Finale Commit- und Tree-ID, enthaltene Paketstände, Korrekturen und Lauf-Links hier festhalten. Vollständige Pflicht-CI am endgültigen gemeinsamen Stand auswerten, einschließlich Linux, PostgreSQL und Browser. Ausgelassene Pflichtjobs nachholen. Bei reinen Infrastrukturfehlern nur fehlgeschlagene Jobs wiederholen.
6. Gemeinsames Claude-Abschlussreview am integrierten Stand und erforderliches Go je Issue. Keine Übernahme eines früheren CI-Ergebnisses für geänderten Code. Merge, Release und Deployment bleiben bis zur jeweiligen Freigabe aus. Nur Benni entscheidet über Live.

## Vorhandene Nachweise und Grenzen

[Platform](https://github.com/Levtos/prisma/actions/runs/48961369033) und [Firefox](https://github.com/Levtos/prisma/actions/runs/48961368963) gelten für #267 auf [2994742](https://github.com/Levtos/prisma/commit/2994742e44c7badeebb1431a3110f937891d9de3). Zehn erfolgreiche Checks, work-acceptance und area-map nicht ausgewählt. Synthetischer Loopback mit Kaleido #20 dokumentiert Schlüsseltrennung und Verlauf. Der offene Pillow-Befund im separaten Herd-Bildgenerator bleibt außerhalb dieses Umfangs. Keine MCP-Schreibwerkzeuge. Kein Live-Nachweis.

## Entwurf für den gemeinsamen Änderungsverlauf

- Prisma prüft beim Anwenden, ob die bestätigten Folgen einer Vorlage noch stimmen. Bei Änderungen musst du die neue Vorschau bestätigen.
- Du kannst Netflix-Titel über den Title Resolver im Apple-TV-Katalog pflegen. Prisma zählt dafür keine Wiedergaben.
- Über einen optionalen, standardmäßig ausgeschalteten MCP-Zugang kannst du im Heimnetz Zustände und Verlauf lesen.
