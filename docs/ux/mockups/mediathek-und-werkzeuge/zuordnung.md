# Zuordnung der mitgelieferten Dateien

Bestand: `57d56c0` (2.0.0b2). 42 Werkzeuge und 16 Baupläne. Jede Datei genau einmal. Ordner sind eine sichtbare Ordnung, keine Paketänderung. Medien ist ein eigener leerer Ordner als möglicher Einstieg für eigene Werkzeuge: Der jetzige Bestand enthält kein eindeutig medienbezogenes Werkzeug.

## Klima

| Datei (relativ zu `src/core_contracts/library/`) | Name in der Oberfläche |
| --- | --- |
| `tools/absolute_humidity.yaml` | Absolute Feuchte · Werkzeug |
| `tools/apparent_temperature.yaml` | Gefühlte Temperatur · Werkzeug |
| `tools/calculation.yaml` | Taupunkt (Näherung) · Werkzeug |
| `tools/device_profile.yaml` | Klimasensor · Werkzeug |
| `tools/dew_point.yaml` | Taupunkt · Werkzeug |
| `tools/dew_point_exact.py` | Taupunkt (Magnus) · Werkzeug |
| `tools/formula.yaml` | Heizbedarf · Werkzeug |
| `tools/lookup.yaml` | Heizkennlinie · Werkzeug |
| `tools/output_profile.yaml` | Raumgefühl anzeigen · Werkzeug |
| `tools/setup_check.yaml` | Raumklima prüfen · Werkzeug |
| `tools/template.yaml` | Raumklima einrichten · Werkzeug |
| `recipes/climate_absolute_humidity.yaml` | Absolute Feuchte · Bauplan |
| `recipes/climate_apparent_temperature.yaml` | Gefühlte Temperatur · Bauplan |
| `recipes/climate_dew_point.yaml` | Taupunkt · Bauplan |
| `recipes/room_comfort.yaml` | Raumklima · Bauplan |

## Zeit und Kalender

| Datei (relativ zu `src/core_contracts/library/`) | Name in der Oberfläche |
| --- | --- |
| `tools/calendar.yaml` | Anlässe · Werkzeug |
| `tools/current_part.py` | Was gilt gerade? · Werkzeug |
| `tools/day_kind.yaml` | Art des Tages · Werkzeug |
| `tools/manual_input.yaml` | Partytag · Werkzeug |
| `tools/phase_times.py` | Zeiten der Tagesphasen · Werkzeug |
| `tools/plain_day.yaml` | Datum · Werkzeug |
| `tools/season_limits.yaml` | Grenzen nach Jahreszeit · Werkzeug |
| `tools/sun_times.py` | Sonnenzeiten · Werkzeug |
| `tools/titles_today.yaml` | Titel von heute · Werkzeug |
| `tools/today.yaml` | Termine heute · Werkzeug |
| `tools/weekday.yaml` | Wochentag · Werkzeug |
| `recipes/activity_homeoffice.yaml` | Homeoffice · Bauplan |
| `recipes/calendar_day.yaml` | Anlässe des Tages · Bauplan |
| `recipes/day_kind.yaml` | Kalendertag · Bauplan |
| `recipes/day_phase.yaml` | Tagesphase · Bauplan |

## Licht

| Datei (relativ zu `src/core_contracts/library/`) | Name in der Oberfläche |
| --- | --- |
| `tools/bright_switch.yaml` | Hell-Schalter mit zwei Grenzen · Werkzeug |
| `tools/calm_darkness.yaml` | Dunkel ohne Flackern · Werkzeug |
| `tools/window_radiation.yaml` | Strahlung am Fenster · Werkzeug |
| `recipes/brightness.yaml` | Dunkelheit · Bauplan |
| `recipes/climate_expected_radiation.yaml` | Erwartete Strahlung · Bauplan |
| `recipes/room_dark.yaml` | Raum dunkel · Bauplan |

## Schlaf

| Datei (relativ zu `src/core_contracts/library/`) | Name in der Oberfläche |
| --- | --- |
| `tools/bed_flow.yaml` | Wach, Übergang, schlafend · Werkzeug |
| `recipes/sleep_flow.yaml` | Schlafablauf · Bauplan |

## Haus und Geräte

| Datei (relativ zu `src/core_contracts/library/`) | Name in der Oberfläche |
| --- | --- |
| `tools/aggregate.yaml` | Alle geschlossen · Werkzeug |
| `tools/composite.yaml` | Umschalter für einen Taster · Werkzeug |
| `tools/pattern.yaml` | Doppeldruck · Werkzeug |
| `tools/state_machine.yaml` | Offene Tür · Werkzeug |
| `tools/timer.yaml` | Mindestdauer · Werkzeug |
| `recipes/double_tap.yaml` | Doppelt gedrückt · Bauplan |
| `recipes/windows_closed.yaml` | Fenster geschlossen · Bauplan |

## Rechnen und Zählen

| Datei (relativ zu `src/core_contracts/library/`) | Name in der Oberfläche |
| --- | --- |
| `tools/accumulator.yaml` | Tageszähler · Werkzeug |
| `tools/daily_sum.yaml` | Tagesverbrauch · Werkzeug |
| `tools/data_list.yaml` | Tonnenfarben · Werkzeug |
| `tools/majority_choice.yaml` | Mehrheitsentscheid · Werkzeug |
| `tools/selection.yaml` | Vorrangauswahl · Werkzeug |
| `tools/transform.yaml` | Minuten in Sekunden · Werkzeug |
| `tools/window.yaml` | Mittelwert über zehn Minuten · Werkzeug |
| `recipes/daily_use.yaml` | Tagesverbrauch · Bauplan |
| `recipes/majority_vote.yaml` | Mehrheitsentscheid · Bauplan |

## Prüfen und Umstellen

| Datei (relativ zu `src/core_contracts/library/`) | Name in der Oberfläche |
| --- | --- |
| `tools/migration.yaml` | Stunden in Minuten · Werkzeug |
| `tools/plausibility.yaml` | Sprungprüfung · Werkzeug |
| `tools/problem.yaml` | Fehlende Messung · Werkzeug |
| `tools/view.yaml` | Werte, die seit gestern fehlen · Werkzeug |
