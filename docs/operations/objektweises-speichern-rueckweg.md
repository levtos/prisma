# Von Wuschel b38 auf b37 zurückgehen

Beim ersten Start mit vorhandenem b37-Datenstand legt Wuschel vor der
Zeilenmigration Kopien seiner Tabellen in derselben PostgreSQL-Datenbank
an. Die Tabellen haben das Präfix `cc_pre_b38_`. Dazu gehören Wahrheiten,
Konfiguration, Kataloge, Aufträge und die Versionsliste des Datenbankschemas.
Im Startlog erscheinen die kopierten Tabellen und die Anzahl der überprüften
Objekte. Für Kopien und Archiv muss genügend Platz in der Datenbank sein.

> **Wichtig: Alles, was du unter b38 änderst, geht beim Rückweg verloren.**
> Der Rückweg stellt die Sicherung `cc_pre_b38_*` vom Zeitpunkt vor b38
> wieder her. Unter b38 angelegte oder geänderte Verträge, Quellen,
> Katalogeinträge, Klassen, neue Klassenwerte und Klassenzuordnungen
> übernimmt b37 nicht. Sie bleiben nur im Archiv `b38_archive:<ID>:`
> erhalten. b37 arbeitet wieder mit den Wertelisten, die seine Vorlagen vor
> b38 eingebettet hatten.

## Rückweg über die Supervisor-App

1. Wuschel b38 kontrolliert stoppen. In den App-Einstellungen
   „Datenbankstand für b37 wiederherstellen“ (`rollback_to_b37`) einschalten
   und Wuschel erneut starten.
2. Im App-Protokoll auf `b37_restored archive=<ID>` warten. Im JSON-Format
   stehen Ereignis und Archivnummer in getrennten Feldern. Wuschel benutzt
   die eingerichtete Datenbankverbindung, prüft die Installationskennung und
   hält nach der Wiederherstellung an. Solange die Option eingeschaltet ist,
   endet auch ein erneuter Start nach der Bestätigung desselben Archivs.
3. Wuschel **1.0.0b37** installieren und starten. Prüfe die Vertragswerte.
   Der aktive Datenstand entspricht dem Sicherungszeitpunkt vor b38.
4. Schalte `rollback_to_b37` nach dem erfolgreichen Rückweg wieder aus,
   bevor du b38 erneut installierst. Mit eingeschalteter Option beendet sich
   b38 beim Start erneut mit der bisherigen Archivnummer.

Der Rückweg archiviert den späteren b38-Stand und die b37-Sicherung
in derselben Datenbank unter `b38_archive:<ID>:` in `cc_meta`. Die
Tabellenstruktur entspricht anschließend wieder b37.

## Alternativer Befehl aus dem Quellstand

1. Wuschel kontrolliert stoppen. Der Rückweg übernimmt die Schreibersperre
   und meldet `b38_restore_writer_running`, solange ein Schreiber läuft.
2. Im ausgecheckten b38-Quellstand eine Shell mit `PGHOST`, `PGPORT`,
   `PGDATABASE`, `PGUSER` und den üblichen TLS-Einstellungen für dieselbe
   Wuschel-Datenbank öffnen. Zugangsdaten über `PGPASSFILE` aus einer
   geschützten Datei beziehen. Den Datenbankbenutzer verwenden, dem die
   Wuschel-Tabellen gehören.
3. Den Wiederherstellungsbefehl ausführen.

   ```sh
   uv run --frozen python -m core_contracts.b38_backup --confirm
   ```

4. Der Befehl meldet bei Erfolg `b37_restored archive=<ID>`. Danach die App
   **1.0.0b37** installieren und starten und die Vertragswerte prüfen.

## Zusätzlicher externer Dump

Zusätzlich kannst du bei gestoppter App einen externen Dump erzeugen und
getrennt von der Datenbank aufbewahren. Verwende einen geschützten
PostgreSQL-Service-Eintrag, der auf die Wuschel-Datenbank zeigt.

```sh
pg_dump --dbname=service=wuschel --format=custom --file=wuschel-pre-b38.dump
```

Siehe auch den [allgemeinen Backup- und Restore-Ablauf](../operations.md#konsistentes-backup-und-restore).
