# Prisma 1.3.0 im Bestand einrichten

## Vor dem Wechsel

Exportiere die aktive Konfiguration und notiere die Revision. Öffne die Vorlagen
und füge die Versionen für 1.3.0 im Entwurf hinzu. Eine bereits vorhandene
Kombination aus Typ und Version bleibt erhalten. Prüfe eigene Versionen mit
derselben Nummer gegen die Dateien unter `examples`. Das Hinzufügen legt
keine Instanzen an. Lege neue Instanzen zunächst deaktiviert an und stelle
die Eingänge im Referenzeditor ein. Deaktiviere den bisherigen Schlafablauf
im selben Entwurf, in dem du den neuen aktivierst. Nur ein aktiver Ablauf
darf die Weckeinstellungen liefern. Prüfe und übernimm den Entwurf.

## Tagesphase und Kalender

Verbinde `day.phase` v2 mit beiden Sun2-Reihen. Die sechs Eingänge heißen
`rising_yesterday`, `rising_today`, `rising_tomorrow` und entsprechend
`setting_…`. Erwartet werden Zeitstempel mit Zeitzone für das jeweilige
lokale Datum. Begrenze die Gültigkeit an der Quelle. Prüfe `value` (Detail),
`main` (Hauptphase), `operating_day`, `start` und `end`. Nach Mitternacht
kann der Betriebstag noch gestern sein. Ohne ausreichende Anker bleibt die
Phase unbekannt. Die Gewichte im Parametereditor ändern nur diese Instanz.

Lege `day.context_at` v4 für heute und morgen an. Bei mehreren Treffern gilt
Abwesend vor Krank vor Urlaub vor Feiertag vor Wochenende vor Arbeitstag.
Prüfe die drei Musterlisten beim Kalender. Übernommene eigene Muster bleiben
bei Urlaub, das bisherige Krank-Muster wandert nach Krank. Ein ganztägiger
Termin gilt bis zum angegebenen Enddatum ausschließlich. Eine leere Liste
bleibt leer. Abwesenheit ersetzt keine Messung des Aufenthaltsorts.

Binde `daily.window` v3 und `sleep.flow` v3 an die neuen Tagesarten,
die Detailphase und die jeweils verlangten Kalender- und Arbeitsangaben.
Nutze `value` für die Tagesart und `workday` für das Arbeitsprofil.
Verbinde `wake_limits` mit dem gleichnamigen Feld der Tagesphase. Für den
automatischen Plan gilt der Beginn des Frühmorgens. Nach Sun2 kommt die
vorläufige lokale Berechnung, zuletzt 05:35 Uhr. Das Fenster für den
automatischen Vor-Schlaf endet beim Eintritt in die Detailphase Morgen.
Prüfe Handzeiten separat. Sie haben Vorrang.

## Verbraucher schrittweise umstellen

Suche in Definitionen, Instanzen, Parametern, Exporten und Projektionen nach
dem bisherigen Phasenvertrag und seinen neun Werten. Behalte ihn für alle
unbekannten oder noch ungeprüften Nutzer bei. Vergleiche je Regel einen
Winter-, Sommer- und Übergangstag sowie den Neustart nach Mitternacht.

| Verbraucher | Vor dem Wechsel prüfen |
| --- | --- |
| Klima | Vorwärmen nach Nachtstart genau einmal |
| Medien und bisheriges Licht | Zeitfenster je Regel und Szene |
| Rollo | Zeitregeln getrennt von Tageslicht und Sichtschutz |
| Steckdosen | Aliase und Katalog vollständig |
| Alter Schlafablauf | Eigene Freigabe abwarten |
| Prisma-Schlaf | Kurvenkopien, `work_phase`, `other_phase`, `end_phase` und `late_night` einzeln entscheiden |
| Simulation | v2 mit neuer Phase prüfen, Dunkelheit separat messen |

Es gibt keine pauschale Übersetzung der zwölf neuen auf die neun alten
Werte. Zur Rückkehr die betroffenen Referenzen wieder auf die bisherigen
Instanzen setzen oder die gesicherte Revision als Entwurf prüfen und übernehmen.

## Lampen und Raumhelligkeit

Lege je Lampe einen stabilen Vertrag `resource.light` an. Binde den
Schaltzustand und alle unterstützten Attribute direkt an dieselbe HA-Ressource.
Für eine Abdeckung gilt dies entsprechend für `resource.cover`. Tausche
alle Bindungen gemeinsam. Prüfe Ziel, `binding_revision`, Erreichbarkeit,
`snapshot`, `observation_id`, `observed_at` und Herkunft in derselben
Publikation. Ein unbekannter Ursprung belegt keine Handbedienung.
Der Vertrag selbst enthält nur die logische Kennung. Für die administrative
Zielauflösung gilt `GET /api/v1/registry/active?resource=<ID>&binding_revision=<Revision>`.
Bei HTTP 409 die Publikation neu lesen. Ein Verbraucherzugang kann das
physische Ziel nicht auflösen.

Wähle für `light.group` die Felder `snapshot` der Mitglieder. Bis zu 32
verschiedene Lampen pro Vorlage sind möglich. Eine Lampe darf in mehreren
Gruppen vorkommen. Prüfe den Schaltzustand getrennt von der Erreichbarkeit.

Für `room.dark` die Lux-Quellen und die Lampen des Raums verknüpfen.
Trage je Messquelle unter `measurement` die gemessenen Beiträge ein.
`lamps` enthält die logischen Vertragskennungen. Sortiere die Messpunkte
nach `level` von 0 bis 255 und trage in `lux` den Beitrag bei dieser
Helligkeit ein. Bei gleich hellen Lampen kann eine gemeinsame Kurve gelten.
Vermeide überlappende Kurven. Außerhalb der Messpunkte wird kein Beitrag
geschätzt. Prüfe bei konstantem Tageslicht, ob Einschalten die Entscheidung
unverändert lässt. Im Wohnbereich folgen auf die erste Innenmessung die
zweite und zuletzt der saisonale Außenwert. Der Flur hat eine eigene
Schwelle von 100 Lux. Das Bad gilt immer als dunkel.

## Anwesenheit und Arbeitslicht

Verknüpfe für `presence.hallway` die Bewegung, die Etagentür und die
Ankunft. Am vorhandenen Endpunkt `button-events?motion=<Vertragskennung>`
zuerst den Cursor lesen, dann mit `&after=<Cursor>` fortsetzen. Bei
`resync_required` den aktuellen Zustand neu lesen und mit neuem Cursor
beginnen. Eine Lücke belegt keinen Weggang. Das Feld `left` ersetzt keine
Ortsbestimmung. Homeoffice braucht das Signal, Zuhause und Arbeitstag.
Arbeitslicht nutzt den Zeitstempel eines Tastendrucks, den Aufenthaltsort
und den Schlafzustand. Ein alter Tastenstand löst beim Start nichts aus.

## Wiedergabe und PC

Verbinde `media.lead_device` v3 mit TV-Power, normalisierter Bildquelle
und den einzelnen Wiedergabezuständen. Für die Titelerkennung das passende
Titelfeld je Quelle ergänzen. Prüfe Bild und Ton gemeinsam, auch bei
unbekannter TV-Power. Prüfe Pause, Fortsetzen und Titelwechsel mit
`playback`, `paused`, `session_id` und `title_key`. Für den PC steht der
entscheidende Zweig unter `attribution.branch`. Prüfe bei unerwartetem
Ergebnis zuerst, was die Host-Quelle tatsächlich misst.
