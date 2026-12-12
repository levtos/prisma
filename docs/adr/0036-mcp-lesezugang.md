# ADR 0036 – Separater MCP-Lesezugang im Heimnetz

**Entwurf zum Zwischenstand vom 12. Dezember 2026** · [Prisma #106](https://github.com/Levtos/prisma/issues/106) · [Kaleido #13](https://github.com/Levtos/kaleido/issues/13)

Benni hat für die gemeinsame Diagnose einen eigenen, standardmäßig deaktivierten Zugang je App mit getrennten Leseschlüsseln bestätigt. Prisma bleibt unabhängig von Kaleido bedienbar. Keine öffentliche Freigabe, Schreibwerkzeuge, Änderung von Entwürfen oder Ausgabe von App-Optionen.

## Stand des Diagnosezugangs

Der separate [Streamable-HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)-Listener startet ausschließlich mit `mcp_enabled: true`. Standardmäßig bleiben die Option aus und der Supervisor-Port `8797/tcp` ohne Hostzuordnung. Der Pfad ist `/mcp`. Der reguläre REST- und der Ingress-Server bekommen keine MCP-Routen. Für einen belegten Port oder ungültigen Schlüssel gibt es eine feste Logmeldung. Die anderen Dienste bleiben verfügbar.

Die Rolle `mcp_read` wird erst nach erfolgreichem Start angeboten. Erstausgabe und Rotation erfolgen explizit in der Prisma-Verwaltung unter Zugangsschlüssel. Ein erneuerter Schlüssel entwertet den bisherigen. Consumer- und Administrationsschlüssel gelten am MCP-Zugang nicht. Die MCP-Rolle hat keine REST-Rechte. Kaleido hat einen eigenen Schlüssel und Port 8098.

### Betrieb nach separater Freigabe

Den Port nur in einem vertrauenswürdigen privaten Netz freigeben. Direkte Verbindungen sprechen HTTP. Bei Netzgrenzen ist ein geeigneter geschützter Transport erforderlich. Keine Portweiterleitung ins Internet. Netzfilter müssen auch vor vorgeschalteten Proxys oder NAT greifen, da der Dienst nur den direkten Verbindungspartner sieht. Keine Geheimnisse in URLs, Ausgaben, Protokollen oder Arbeitsaufträgen.

Der Client sendet POST mit Bearer-Authentifizierung und akzeptiert JSON sowie Event-Stream. Die Antworten sind zustandsloses JSON. Anfragen mit Browser-Origin, URL-Parametern oder doppelter Anmeldung werden abgewiesen. Das Limit beträgt 8 KiB Eingabe, zwei gleichzeitige Anfragen und 120 Anfragen pro Minute und Quelladresse. Das Ereignis `mcp_access` erfasst im normalen INFO-Log nur Operation und HTTP-Status. Bei strengeren Logstufen sind diese INFO-Ereignisse ausgeblendet. Der HTTP-Status allein belegt keinen fachlichen Erfolg einer JSON-RPC-Anfrage.

### Werkzeuge

| Name | Umfang |
| --- | --- |
| `zustand` | Bereitschaft, Publikationsbestätigung, Sequenz, Registry-Revision, Start und Persistenz |
| `vertraege` | Seite mit logischen IDs und Qualitätsangaben, maximal 25 je Aufruf |
| `vertrag` | Vertrags-ID `id`, optional `field`, bis zu 32 Felder, Zeiten und Status, numerische und boolesche Werte |
| `herkunft` | Nur explizit ausgewiesene Herkunftskategorien des aktuellen Vertrags. Eine leere Antwort ist kein Beweis manueller Bedienung |
| `regel_erklaerung` | Veröffentlichte Qualitätsgründe und Anzahl der Belege, keine internen Rohbelege |
| `luecken` | Zeiten und bekannte Kategorien der im aktuellen Laufzeitstand geladenen Lücken |

Bei fehlender Publikationsbestätigung oder fehlender Betriebsbereitschaft bleiben Vertragsabfragen gesperrt. Freitext, Titel, Verbindungsdaten, private Schlüssel und Installations-IDs werden nicht als Felddaten ausgegeben. Logische Vertrags- und Feldnamen sowie Messwerte können private Informationen enthalten. Deshalb ist auch dieser Lesezugang nur für vertrauenswürdige Clients vorgesehen. Die Daten stammen aus dem aktuellen Zustand. Die Diagnose berechnet keine zweite Wahrheit.

### Nachweise und Grenzen

- [Schlüsseltrennung](../../tests/test_mcp_read.py) und [Transport, Feldprojektion und Fehlerfälle](../../tests/test_mcp_listener.py) verwenden nur synthetische Daten.
- Am 12.12.2026 waren Prisma und [Kaleido #20](https://github.com/Levtos/kaleido/pull/20) gleichzeitig an zwei zufälligen Loopback-Ports für den offiziellen Python-Client 1.30.0 erreichbar. Initialisierung mit Protokoll 2025-11-25, Werkzeugliste (6 und 11), `zustand` und HTTP 401 bei vertauschten Schlüsseln geprüft. Prisma verwendete einen Speicherersatz, Kaleido eine synthetische Laufzeit. Das ist keine Abnahme im Heimnetz.
- Offen bleiben ein historischer Verlauf über den bestehenden Leseprozess nach [ADR 0034](0034-wahrheit-hat-vorfahrt.md), zeitbezogene Herkunft, vertiefte Quellen- und Katalogdiagnose, das gemeinsame Nachvollziehen einer echten Entscheidung und die Abnahme auf dem HA-Host. Keine neue direkte DB-Abfrage auf der zentralen Ereignisschleife ergänzen. Keine administrativen MCP-Werkzeuge.
