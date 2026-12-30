# Namen und Zuständigkeiten

| Name | Aufgabe |
|---|---|
| Prisma | Core Contracts, eigenständige App, Slug wuschel |
| Orbis | HA-Integration, Domain `orbis`, bisher `traber`. Die Funktion heißt „HA-Anbindung“. |
| Schnüffel | Anwesenheit, spätere Vorlage |
| Kuschel | Klima, spätere Vorlage |
| Funkel | Licht, spätere Vorlage |
| Blinzel | Rollos, spätere Vorlage |
| Schlummer | Schlaf/Wecken, spätere Vorlage |
| Träller | Medien, spätere Vorlage |
| Pförtchen | Tür, spätere Vorlage |

Die [Herde](https://github.com/Levtos/control/issues/60) legt Figuren, Farben
und Symbole fest. Weitere Module werden hier nicht implementiert.
Images ghcr.io/levtos/{arch}-wuschel. Hauptdistribution und CLI: wuschel.
Python-Import core_contracts und SDK core_contracts_client/CoreContractsClient
bleiben technische Schnittstellen. Orbis spricht `orbis/*` mit Protokoll 2. Prisma versteht auch `traber/*`.
Fachliche IDs, /api/v1 und gespeicherte Dokumente werden nicht umbenannt.

Der Produktname war Mimir in der Alpha-Phase und Wuschel in der Beta-Phase.
Prisma gilt ab 1.0.0rc1. Orbis folgt auf Traber und den früheren Namen Bifröst. Historische
Tags/Belege und installierte alte Apps bleiben unverändert. core_contracts/
bleibt bytegleich als Terra-Store-Eintrag. Keine automatische Übernahme alter
DBs, UUIDs, /data-Ablagen oder HA-Einträge. Siehe
[ADR 0022](adr/0022-wuschel-traber-naming.md) und [Betrieb](operations.md).
Producer liefern Evidence; Policies entscheiden Handlungen; Apply führt sie aus.
