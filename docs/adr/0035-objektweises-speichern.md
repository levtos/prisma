# ADR 0035 – Objektweises Speichern statt Gesamtstand-Entwurf

- Status: **Entschieden** – Benni im Chat am 29.11.2026.
- Auftrag: [Wuschel #208](https://github.com/Levtos/prisma/issues/208).
- Ersetzt für Verträge, Quellen, Verknüpfungen, Abhängigkeiten, Kataloge, Klassen
  und Katalogeinträge: [Platform Alpha 1 §10.3](../platform-alpha1/build-specification.md)
  (Draft → Validierung → Aktivierung → Rollback), [ADR 0029](0029-draft-lifecycle-continuation.md)
  und §9/§22 des Core-Contracts-Lastenhefts (`Levtos/core-contracts`,
  `docs/lastenheft-registry-exchange-layer-v1.md`). Für Vorlagen gelten sie weiter.
- Grundregel aus [#189](https://github.com/Levtos/prisma/issues/189): Arbeit
  proportional zur Änderung, nicht zum Bestand.

## Ausgangslage (Stand b37, `a012846`)

Alle Postgres-Tabellen speichern `(key, payload jsonb)`. Die gesamte Konfiguration
(Verträge, Quellen, Verknüpfungen, Abhängigkeiten, Kataloge, Klassen, Vorlagen,
Einstellungen) ist **ein** Dokument je Revision (`registry_revision`). Jede Änderung
an einem einzelnen Objekt erzeugt einen Entwurf, eine Gesamtprüfung, einen
Gesamtvergleich und eine neue Gesamtrevision. Der aktuelle Stand jedes Katalogs
ist **ein** Dokument (`catalog_head`, HomePods 3,86 MB). Laufzeitdaten
(Vertragswerte, Beobachtungen, Sichtungen, `node_state`, `editorial_current`)
sind bereits zeilenweise.

Folgen live: Klassen-Umzug prüfen 28 s, Ablegen 20 s und dreimal Konflikt, weil
Vergleiche flüchtigen Laufzeitzustand (Latches, `node_state`, Sichtungen) einschließen.

## Entscheidung

1. **Eine Zeile je Objekt.** Verträge, Quellen, Verknüpfungen, Abhängigkeiten,
   Kataloge, Klassen, Katalogeinträge, Sensorarten, Aktualitätsvorlagen und
   Einstellungen werden je Objekt gespeichert und je Objekt gelesen.
2. **Speichern ist sofort und endgültig.** Kein Autosave: Bearbeiten → Vorschau →
   Speichern. Gespeichert wird nur das geänderte Objekt (bzw. die von einer
   Mehrfachänderung betroffenen Objekte in **einer** Transaktion). Kein Entwurf,
   kein Übernehmen.
3. **Vorschau vor dem Speichern.** Sie zeigt betroffene Verträge, Kataloge,
   Quellen, Anzahl der Einträge und Prüfbefunde. Sie berechnet nur das geänderte
   Objekt und seine Verbindungen.
4. **Nebenläufigkeit je Zeile.** Jede Zeile trägt eine Versionsnummer. Speichern
   gelingt nur auf der geöffneten Version. Keine Sperre, kein Timeout. Vom System
   gepflegte Werte (Wiedergaben, zuletzt gesehen, Zähler) liegen getrennt von den
   Benutzerfeldern und stören eine Bearbeitung nie.
5. **Änderungsprotokoll statt Wiederherstellen.** Jede Speicherung schreibt in
   derselben Transaktion eine unveränderliche Protokollzeile (Objekt, Zeit,
   Akteur, alter und neuer Wert). Aufbewahrung einstellbar, Vorschlag 30 Tage.
   Es gibt keinen Wiederherstellen-Knopf und keinen Gesamt-Rollback.
6. **Vorlagen bleiben versioniert mit Entwurf.** Ein Vertrag verweist auf
   Vorlage und Version; ein Rückweg auf eine ältere Vorlagenversion bleibt möglich.
7. **Vergleiche enthalten nur Vorbedingungen**, nie flüchtigen Laufzeitzustand.
8. **Import/Export** bleiben als Mehrfachänderung in einer Transaktion mit Vorschau.

**Präzisierung zu 7 für [M8](../review-269-268/m8.md).** Bei einer Vorlagenaktivierung
ist die bestätigte Liste konkreter Zustandsfolgen einschließlich einer leeren Liste
eine Vorbedingung bis zum Commit. Die Identität der betroffenen Speicherplätze zählt.
Ihre laufenden Werte bleiben ebenso wie Sichtungszähler außerhalb des Vergleichs.
Objekt- und Mehrfachspeichern bleiben unverändert.

## Folgen

- Ein globaler Konfigurationsstand-Zähler bleibt (Beobachtungen, Pläne, HA-Abo
  beziehen sich darauf) und steigt je Speicherung; volle Gesamtdokumente je
  Revision entfallen.
- Prüfungen werden inkrementell: lokale Regeln am Objekt, globale Regeln
  (Zyklen, Single-Producer, Eindeutigkeit, Grenzen) über gepflegte Indizes.
- Einmalige Migration der Bestandsdaten mit Gleichwertigkeitsnachweis; die alten
  Dokumente bleiben unverändert erhalten.
