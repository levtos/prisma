# 2.0.0b2 · Abnahmebilder

Prisma 2.0.0b2 ([#346](https://github.com/Levtos/prisma/issues/346)). Jedes Bild zeigt links den PC (1280 Pixel) und rechts
das Handy (360 Pixel), beides in Firefox. Haus, Namen und Werte sind erfunden.

## Verlauf, Speichern und Verbindung

| Ansicht | Bild | Was sie zeigt |
| --- | --- | --- |
| Sieben Tage | [Dunkel](bilder/verlauf-7-tage.webp) | Ein Vertrag mit 11.000 Antworten in einer Woche. |
| Wechsel als Liste | [Dunkel](bilder/verlauf-liste.webp) | Jeder Wechsel mit seinem Grund. |
| Versionen | [Dunkel](bilder/versionen.webp) | Was sich geändert hat, in Worten. |
| Aufbewahrung | [Dunkel](bilder/aufbewahrung.webp) | Ohne Wahl bleibt alles. |
| Speicherplatz | [Dunkel](bilder/speicherplatz.webp) | Aufräumen erst nach einer Vorschau. |

## Klare Aussagen

| Ansicht | Bild | Was sie zeigt |
| --- | --- | --- |
| Übersicht | [Dunkel](bilder/uebersicht.webp) | Jede Ursache einmal, mit den betroffenen Verträgen. |
| Braucht dich | [Dunkel](bilder/braucht-dich.webp) | Dieselben Dinge mit denselben Worten. |
| Warum weiß ich das? | [Dunkel](bilder/warum.webp) | Namen und Werte statt Kennungen. |

## Selbst einstellen

| Ansicht | Bild | Was sie zeigt |
| --- | --- | --- |
| Bereiche | [Dunkel](bilder/raeume.webp) · [Vorschau](bilder/bereiche-mehrere.webp) | Mehrere Quellen auf einmal. |
| Grenzen | [Dunkel](bilder/grenzen.webp) | Zwei Grenzen, die zusammengehören. |
| Farbwelten | [Auswahl](bilder/farbwelten.webp) · [Ändern](bilder/farbwelt-aendern.webp) | Eigene Farben mit Vorschau. |
| Personenbild | [Ausschnitt](bilder/bild-ausschnitt.webp) · [Ergebnis](bilder/personen-mit-bild.webp) | Bild wählen, verschieben, übernehmen. |

## Die Spielwiese

| Ansicht | Bild | Was sie zeigt |
| --- | --- | --- |
| Werkzeuge | [Dunkel](bilder/werkzeuge.webp) | Eigener Hauptreiter. |
| Neu anlegen | [Dunkel](bilder/werkzeug-neu.webp) · [Als Text](bilder/werkzeug-text.webp) | Neu, aus Werkzeugen, in Python oder als Kopie. |
| Was du benutzen kannst | [Dunkel](bilder/benutzbar.webp) · [Hell](bilder/benutzbar-hell.webp) | Jede Quelle und jede Antwort mit ihrem Wert von jetzt. |
| Ausprobieren | [Jetzt](bilder/mit-echten-werten.webp) · [Vergangene Tage](bilder/mit-vergangenen-tagen.webp) | Rechnet mit echten Werten und ändert nichts. |
| Werkzeug aus Werkzeugen | [Dunkel](bilder/werkzeug-aus-werkzeugen.webp) · [Umstellen](bilder/umstellen.webp) | Alle Betroffenen in einer Vorschau. |
| Deine Wechsel | [Liste](bilder/deine-wechsel.webp) · [Ein Wechsel](bilder/ein-wechsel.webp) · [Zurücknehmen](bilder/ein-wechsel-zurueck.webp) | Der Weg zurück. |
| Tagesphase | [Mitgeliefert](bilder/tagesphase.webp) · [Eigene](bilder/eigene-tagesphase.webp) · [Eigene, hell](bilder/eigene-tagesphase-hell.webp) | Die Zeiten des Vertrags, der gerade gilt. |
| Was ein Update braucht | [Dunkel](bilder/updates.webp) | Was weiterhin eine neue Version braucht. |

`frontend/browser/walk.spec.ts` geht in der CI über alle Seiten eines erfundenen Hauses mit über 100 Verträgen und sucht
nach Abstürzen, inneren Kennungen und Widersprüchen.
