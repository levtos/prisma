# ADR 0036 – Separater MCP-Lesezugang im Heimnetz

**Entwurf zum Zwischenstand vom 12. Dezember 2026** · [Prisma #106](https://github.com/Levtos/prisma/issues/106) · [Kaleido #13](https://github.com/Levtos/kaleido/issues/13)

Benni hat für die gemeinsame Diagnose einen eigenen, standardmäßig deaktivierten Zugang je App mit getrennten Leseschlüsseln bestätigt. Prisma bleibt unabhängig von Kaleido bedienbar. Keine öffentliche Freigabe, Schreibwerkzeuge, Änderung von Entwürfen oder Ausgabe von App-Optionen.

## Umgesetzt im ersten Prüfstand

Die Schlüsselverwaltung unterstützt eine eigene Rolle `mcp_read`. Sie steht in einer getrennten privaten Datei und gehört keiner REST-Rolle an. Die bestehende Verwaltungsansicht kann die Rolle gezielt erneuern, sobald der Server sie meldet. Bei einer Erneuerung gelten die vorhandene Bestätigung, einmalige Anzeige und Auditierung. Das Geheimnis wird nicht im Browser gespeichert.

Aktuell ruft nur der Test `enable_mcp()` auf. Die laufende Anwendung öffnet keinen neuen Port und bietet die Rolle noch nicht an. Es gibt keine Änderung der HA-App-Optionen. Die bestehenden Schlüssel und deren Rechte bleiben unverändert.

## Fortsetzung vor Freigabe

1. Einen separaten [Streamable-HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)-Listener mit `/mcp`, vorgeschlagenem Port 8797 und `mcp_enabled: false` in der Betriebsschicht ergänzen. HA-Portbelegung standardmäßig leer lassen. Der Listener muss bei Startfehlern geschlossen bleiben. Prisma muss ohne ihn weiterlaufen.
2. Ausschließlich das eigene Bearer-Leserecht akzeptieren. Peer und Origin prüfen, Größen und Raten begrenzen, jeden Zugriff ohne Nutzdaten oder Geheimnisse protokollieren. Die Schlüsselrolle erst nach erfolgreicher Einrichtung anbieten. Ohne explizite Ausgabe eines Leseschlüssels bleibt der Zugriff gesperrt.
3. Vertragszustand, Verlauf, Lücken, Herkunft, Gründe, Quellen, Katalog und Betriebsdiagnose über eine begrenzte Positivliste bereitstellen. Keine Rohdaten, Medientitel oder privaten Kennungen. Für historische Daten den schreibgeschützten Arbeitsprozess gemäß [ADR 0034](0034-wahrheit-hat-vorfahrt.md) verwenden. Der Lesezugang erhält keine Adminrolle.
4. Initialisierung, Werkzeugliste, Leseaufrufe, Ablehnungen, Maskierung und Start ohne MCP synthetisch prüfen. Anschließend beide Diagnosezugänge gemeinsam gegen synthetische Daten testen. Architekturreview und reale Abnahme bleiben offen.

Lokale Nachweise zu diesem Teilschritt stehen in [den Backend-Tests](../../tests/test_mcp_read.py) und [den UI-Tests](../../frontend/src/features/admin/admin.test.tsx).
