# Spielwiese: fünf Beispiele nur mit Dateien

Alles in diesem Ordner läuft auf einem fertigen Prisma. Es braucht keine neue
Version, keinen Neubau und keinen Neustart. Orte, Namen und Geräte sind erfunden.

So benutzt du eine Datei: **Werkzeuge → Datei wählen**, die Prüfung ansehen, bei
einem Bauplan die Quellen wählen und **Aktivieren** drücken. Nimm die Dateien in der
Reihenfolge der Tabelle, denn spätere benutzen die früheren.

| Ordner | Was entsteht | Dateien in dieser Reihenfolge |
| --- | --- | --- |
| `1-sun` | Eigener Sonnenstand und daraus eine Tagesphase | `my_sun.py`, `sun_today.yaml`, `my_parts.py`, `my_day.yaml` |
| `2-button` | Ein Taster schaltet um, auch zweimal derselbe Druck | `bed_light.yaml` |
| `3-calendar` | Eine eigene Kalenderregel | `my_bins.yaml`, `bin_day.yaml` |
| `4-media` | Ein Mediensensor mit Gedächtnis und eine Regel dazu | `playback.yaml`, `now_playing.yaml`, `do_not_disturb.yaml` |
| `5-tools` | Ein Werkzeug aus einem Werkzeug aus einem Werkzeug | `shovel.yaml`, `pickaxe.yaml`, `pocket_knife.yaml`, `open_the_window.yaml` |

**Zurück:** Auf der Seite des Vertrags führt „Rückgängig“ zum Stand davor. Werkzeuge
ohne Vertrag ändern nichts und dürfen liegen bleiben.

**Geprüft:** `dev/playground_smoke.py` spielt alle fünf Beispiele bei jeder Änderung auf
dem fertigen Image durch, jeweils mit Erklärung, Neustart, Ausfall einer Quelle und
Rückweg.

**Was weiter eine neue Version braucht:** neue Verbindungswege, neue Arten von Seiten,
neue Python-Bibliotheken und Korrekturen an der Sicherheit. Das steht auch in der App
unter **Werkzeuge → Was ein Update braucht**.
