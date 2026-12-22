# Erweiterungen v1 · Vertrag und Zielbericht

[Entscheidung 0037](../adr/0037-gespeicherte-erweiterungen.md) · [Design §§3–5](../design-prisma-2.0.md#3-austausch-und-datenhaltung)

## Selbstprüfung

Öffne nach dem Start der Beta unter Einstellungen den Systemzustand. Unter „Schutz für Python“ siehst du die Messung des ersten Abrufs. Nach einem Neustart misst Prisma neu. Du musst weder Dateien hochladen noch Rechte ändern. Übernimm für den Vergleich nur diese sieben Felder aus dem Bericht. Teile keine Protokolle oder Namen.

Der geschützte Verwaltungsabruf `GET /api/v1/system/state` liefert `isolation_probe`. Sitzungen ohne Verwaltungsrecht erhalten keinen Bericht. Der Abruf verändert keine Konfiguration, startet keinen Werkzeugtext und führt keinen Lastversuch durch.

| Feld | Aussage und Grenze |
|---|---|
| kernel, architecture | Numerische Linux-Version und bekannte CPU-Architektur. Kein Hostname |
| apparmor_enforced | Erzwingendes Profil des Prozesses erkannt. Keine Aussage über die einzelnen Regeln |
| cgroup_writable | Schreib- und Suchrecht am sichtbaren eigenen v2-Stamm, ohne Schreibversuch. Belegt keine Delegation |
| landlock_abi | ABI aus einer Versionsabfrage im separaten, zeitbegrenzten Interpreter. 0 bedeutet nicht unterstützt |
| seccomp_mode | Prozessmodus 0 aus, 1 strikt, 2 Filter. Ein bestehender Filter belegt keine eigenen Filterrechte |
| python_enabled | Immer falsch. Die Selbstprüfung gibt nichts frei. Maßgeblich ist `python_worker.level` |

Unbekannte Werte bleiben null. Ein verweigerter Systemaufruf darf die App nicht mitreißen. Daher läuft nur die ABI-Abfrage in einem isoliert gestarteten Standardinterpreter ohne geerbte Umgebung. Keine Namen von Sicherheitsprofilen, privaten Mount-Pfade oder Fehlertexte aus dem Betriebssystem ausgeben.

**Freigabe.** Derselbe Abruf liefert seit Paket 4 `python_worker` mit Stufe, Grund, geprüften Mechanismen und dem Ergebnis jeder Gegenprobe. Nur diese Gegenproben auf dem Ziel entscheiden über die höchste verwendbare Stufe. Fehlende Messung bedeutet keine Freigabe. Aufbau, Stufen und Gründe beschreibt der [Python-Ausführer](python-worker.md). Die Prüfung in CI ersetzt den Blick in den Systemzustand auf deinem HA nicht.

## Austausch und Fehlergrenzen

`interface=1` verwendet vier Byte Länge in Netzwerkreihenfolge und genau ein UTF-8-JSON-Objekt. Vor Speicherzuweisung 2 MiB für den Aufruf und 256 KiB für die Antwort prüfen. Ein Auftrag pro Kind. Bei ungültigem Rahmen, doppelten Schlüsseln, fremden Feldern, nicht endlichen Zahlen, übergroßer Antwort oder falscher Generation keinen Zustand übernehmen. Keine Programmtexte, Pfade oder Systemprotokolle im Fehler. Fehlerdetails bestehen aus Code, JSON Pointer und betroffener Rolle. Die Oberfläche zeigt deutsche Hilfe.

| Grenze | Prüfung | Ergebnis |
|---|---|---|
| Datei → Verwaltung | Schema, Version, Kosten, Rollen | invalid_definition oder unsupported_interface vor Ausführung |
| Eingang → Kern | Beleg, Pflichtwert, Frische | input_unavailable oder input_stale ohne erfundene Werte |
| Kern → Kind | nur gebundene Daten, Kopie des Zustands, feste Prüfuhr | isolation_unavailable bei fehlendem Nachweis |
| Kind → Kern | Ausgabeform, Grenzen, verwendete Rollen, Frist | evaluation_error bei ungültigem Vorschlag, betroffene Ausgabe unbekannt |
| Kern → Schreiber | Version, Reihenfolge, Platzgeneration | überholte Antwort verwerfen, bei geänderter Wirkung activation_effects_conflict |

Die [Referenzdatei](../../tests/fixtures/extensions/day_cycle_24.yaml) bindet die Uhr über `now` je Fall. In der Folge gilt die Reihenfolge der Fallnamen. Die [Aufrufvektoren](../../tests/fixtures/extensions/calls.json) verwenden synthetische Eingänge. Alle Zeitpunkte sind UTC. Für den Vergleich werden leere Zustände explizit übertragen. Ein Werkzeug kann weder Wahrheit noch Frische, Empfänger oder Berechtigungen setzen. Eine Rückmeldung ist nur ein Vorschlag. Das [Schema](extensions-v1.schema.json) beschreibt den Umschlag. Der Kern prüft fachliche Feldtypen und Grenzen gegen das jeweilige Manifest.

Für die erste Messung pro Image und Profil denselben leeren Testbestand mit und ohne Selbstprüfung verwenden. Abrufdauer, maximalen Speicher und Ereignisschleifenverzug protokollieren. Ersten Aufruf und erneuten Abruf trennen. Die Werte sind Vergleichsdaten, keine Freigabeschwellen.
