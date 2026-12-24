# Paket 7 · Vermutete Werte – Abnahmebilder

Prisma 2.0, Paket 7 (#316), Teil #326. Jedes Bild zeigt nebeneinander 1280, 768 und 360 Pixel Breite. Die Daten sind
erfunden.

Für diese Ansichten gibt es keine eigene Vorlage. Sie nutzen die Bausteine und den Aufbau der
[freigegebenen Vorlagen](../../mockups/README.md): Karte unter „braucht dich“, Seite mit einer Frage, Zeilen, Fenster „Warum?“.

| Ansicht | Bild | Was sie zeigt |
| --- | --- | --- |
| Hinweis | [Dunkel](bilder/vermutung-hinweis.webp) · [Hell](bilder/vermutung-hinweis-hell.webp) | Eine Karte je Gerät. Prisma ändert nichts selbst. |
| Schalter | [Dunkel](bilder/vermutung-schalter.webp) · [Hell](bilder/vermutung-schalter-hell.webp) | Vorgabe aus. Andere Angaben desselben Geräts nur mit Haken. |
| Vor dem Speichern | [Dunkel](bilder/vermutung-pruefen.webp) | Nennt jede Quelle, die sich ändert. |
| Quelle, nicht erlaubt | [Dunkel](bilder/vermutung-quelle.webp) | Grund und Weg zum Schalter. |
| Quelle, erlaubt | [Dunkel](bilder/vermutung-erlaubt.webp) | Der Wert zählt, die Vermutung bleibt sichtbar. |
| Warum? | [Dunkel](bilder/vermutung-warum.webp) | Grund in Alltagssprache, führt zum Schalter. |

Geprüft mit `frontend/browser/paket-7.spec.ts` in Firefox: alle Breiten, schmaler Rahmen, niedriges Fenster,
Hauptansichten auch hell und nur mit der Tastatur.
