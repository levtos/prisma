# ADR 0009 — Vorabversionen und vollständige Tag-Prüfung

Datum: 17.10.2026. **Benni beschließt:** neuer Mimir-Slug, Start `1.0.0a8`;
niemals `.postN` oder `.devN` an Vor-Releases. Claude-Review freigegeben;
Benni entscheidet: Monotonie gilt je Supervisor-Slug-Linie.
Bezug: [Matrix §7](../audits/akte-gap-2026-10.md),
[#23](https://github.com/Levtos/core_contract_app/issues/23),
[#24](https://github.com/Levtos/core_contract_app/issues/24).

## Modell und Datenformat

Korrekturen erhöhen die Vorabnummer (`a8` → `a9`, `b1` → `b2`), danach `rcN`,
Final und reguläre Patch-Versionen. App, Python-Projekt, Frontend und Bridge
tragen die gleiche Release-Version. API-/Bridge-/Konfigurationsprotokolle
bleiben getrennt. Mimir ist mit neuem Slug eine Neuinstallation; Terra hat
keinen Supervisor-Updatepfad auf `1.0.0a8`.

`dev/verify_postrelease.py` wird in A2 zu einer **Vor-Tag-Prüfung** erweitert:
AwesomeVersion bleibt exakt gepinnt (Basis `25.8.0`), vollständige Tags aus
GitHub/origin lesen, flache/fehlende Historie erkennen, Kandidat validieren,
Metadatenkonsistenz und verbotenes Suffix prüfen, gegen **alle** bisherigen
Versionstags vergleichen. Unlesbare Versionstags oder fehlende Vergleichsdaten
dürfen nicht still übersprungen werden. Nichtversions-Tags werden mit Grund
ausgewiesen. Exit-Code und maschinenlesbarer Bericht sind Release-Voraussetzung.

Berichtsskizze: `{candidate, awesomeversion, tag_snapshot, comparisons:
[{tag, version, newer, slug_lineage, classification}], errors, passed}`.
`slug_lineage` wird maschinell aus dem Feld `slug` der App-`config.yaml` **des
jeweiligen Tags** gelesen, niemals handgepflegt oder aus dem Vergleich abgeleitet.
Fehlende/mehrdeutige Slug-Metadaten blockieren die Prüfung.

## Entscheidung zur Supervisor-Slug-Linie (Benni, A1-Review)

Matrix und vorhandenes Prüfskript dokumentieren bei AwesomeVersion 25.8.0:
`1.0.0a8 > 1.0.0a7.post1` ist **false**. Ein neuer Supervisor-Slug beseitigt den
Updatekonflikt, verändert aber diesen Vergleich nicht. Die GitHub-Umbenennung
behält die historischen Terra-Tags.

Alle Tags werden verglichen und protokolliert. Innerhalb derselben aus dem
Tag-Inhalt gelesenen Supervisor-Slug-Linie muss die neue Version gegen **alle**
Tags neuer sein. Andere Slugs werden als **„andere App“** ausgewiesen und
blockieren nicht, auch wenn AwesomeVersion den Vergleich als false bewertet.
Damit kann die erste Mimir-Version `1.0.0a8` den Terra-Tag korrekt als andere
App behandeln. Ein irrtümlich gleich zugeordneter Slug muss weiterhin blockieren.
Die globale Matrix-Regel ist in diesem Punkt durch Bennis Entscheidung ersetzt;
historische Tags, Bibliothek und Versionsnummern bleiben unverändert.

## Beispiele, Tests und betroffene Stellen

Geplant: `a8 > a7`, zweistellige Vorabnummern, `b2 > b1`, `rc1 > bN`, Final,
alle Tags statt nur letztem Tag, historischer `.post1`-Konflikt als Regression,
verbotene neue `.post/.dev`-Vorabversionen, ungültige/fehlende Tags,
Versionsinkonsistenz, unveränderter Pin, keine Tag-Erzeugung bei rotem Gate.
Eine genehmigte Linienregel benötigt separate Tests für richtige/falsche
Zuordnung und kann den Konflikt nicht über einen ungeprüften Schalter umgehen.

Betroffen: Matrix §7, `dev/verify_postrelease.py`, CI/Tag-/Image-Workflow,
Release-Anleitung und [ADR 0008](0008-mimir-naming-installation.md).
Keine Skript-/Tag-/Release-Änderung in A1.

## Ergänzung: normale CI und Release-Pfad (Benni, 20.10.2026)

Normale `pull_request`-/`push`-CI prüft mit `--mode ci`, dass die Version nicht
kleiner als ein vorhandener Tag derselben Supervisor-Slug-Linie ist. Gleichstand
ist erlaubt; dadurch brauchen Dokumentations- und Fix-PRs keine neue Version.
Es gibt keine Pfad-Ausnahmen. Alle Tags, Slug-Metadaten, Versionskonsistenz,
Suffixregeln und der AwesomeVersion-Pin werden weiterhin geprüft.

Im Release-Pfad bleibt die bisherige strenge Regel bestehen: neuer als **alle**
Tags derselben Linie. Der Veröffentlichungsworkflow prüft `--mode release` im
Guard vor den Image-Builds und der Veröffentlichung. Lokal vor dem Taggen gilt
weiter `uv run python dev/verify_postrelease.py`; ohne Schalter ist der Modus
immer `release`. Der Bericht nennt den verwendeten Modus. Gleichstand besteht
nur die normale CI, ein Rückschritt besteht keinen Modus, eine höhere Version
besteht beide. Diese Ergänzung ersetzt keine früheren Entscheidungen.

## Ergänzung: unveränderter Traber bei App-Fixes (Benni, 22.10.2026)

Für [Wuschel 1.0.0b2, Issue #33](https://github.com/Levtos/prisma/issues/33)
bleibt Traber bei `1.0.0b1`, weil ausschließlich der App-Client repariert wird.
Dies präzisiert die frühere pauschale Versionsgleichheit: App, Python-Paket und
Frontend bleiben gleich versioniert. Eine abweichende, ältere Traber-Version
ist nur zulässig, wenn sein vollständiger getrackter Verzeichnisinhalt gegenüber
seinem vorhandenen Versionstag unverändert ist; fehlender Tag oder Codeänderung
blockieren das Gate. Alle übrigen CI-/Release-Prüfungen bleiben unverändert.

## Eigenständige Traber-Releases ab der Auslagerung

Seit der [Auslagerung nach rc1](../prisma-rc1-design.md#nach-rc1) versionieren
Prisma und Traber ihre Releases unabhängig. Für den Prisma-Versionsgate zählen
App, Python-Projekt und Frontend. Die Kompatibilität mit Traber prüft die
[repoübergreifende CI](../ha-interface.md#gemeinsame-tests-mit-traber).
