# --- prisma
# kind: tool
# category: calculation
# id: sun_times
# interface: 1
# version: 1
# origin: local
# text: {name: "Sonnenzeiten", description: "Berechnet Aufgang und Untergang der Sonne für deinen Ort.", help: "Gib Breite und Länge deines Ortes an. Eine Stelle nach dem Komma genügt.", diagnosis: "Die Sonnenzeiten sind berechnet.", unavailable: "Prüfe Breite und Länge."}
# inputs:
#   latitude: {type: number, unit: "°", minimum: -65, maximum: 65, required: true, quality: valid, label: "Breite", help: "Breitengrad deines Ortes, nach Norden positiv."}
#   longitude: {type: number, unit: "°", minimum: -180, maximum: 180, required: true, quality: valid, label: "Länge", help: "Längengrad deines Ortes, nach Osten positiv."}
# settings: {}
# outputs:
#   days: {type: list, label: "Tage", help: "Fünf Tage mit Aufgang, Untergang und Jahreszeit. Heute steht in der Mitte."}
#   sunrise: {type: instant, label: "Aufgang heute", help: "Wann die Sonne heute aufgeht."}
#   sunset: {type: instant, label: "Untergang heute", help: "Wann die Sonne heute untergeht."}
#   until: {type: instant, label: "Gilt bis", help: "Um Mitternacht wird neu gerechnet."}
# requires: {python: 1, astral: 3, tzdata: 2026}
# cost: small
# compute: {entry: evaluate}
# state: {}
# schedule: {next: until}
# tests:
#   cases:
#     - {case: summer, now: "2030-06-21T12:00:00Z", input: {latitude: 50, longitude: 10}, expect: {status: "valid", days: [{date: "2030-06-19", sunrise: "2030-06-19T03:10:43Z", sunset: "2030-06-19T19:32:08Z", season: 0.999292}, {date: "2030-06-20", sunrise: "2030-06-20T03:10:51Z", sunset: "2030-06-20T19:32:23Z", season: 0.999677}, {date: "2030-06-21", sunrise: "2030-06-21T03:11:02Z", sunset: "2030-06-21T19:32:37Z", season: 0.999769}, {date: "2030-06-22", sunrise: "2030-06-22T03:11:16Z", sunset: "2030-06-22T19:32:47Z", season: 0.999566}, {date: "2030-06-23", sunrise: "2030-06-23T03:11:33Z", sunset: "2030-06-23T19:32:54Z", season: 0.99907}], sunrise: "2030-06-21T03:11:02Z", sunset: "2030-06-21T19:32:37Z", until: "2030-06-21T22:00:00Z", next_due: "2030-06-21T22:00:00Z"}}
#     - {case: winter_after_midnight, now: "2030-12-20T23:30:00Z", input: {latitude: 50, longitude: 10}, expect: {status: "valid", days: [{date: "2030-12-19", sunrise: "2030-12-19T07:15:02Z", sunset: "2030-12-19T15:19:04Z", season: -0.99884}, {date: "2030-12-20", sunrise: "2030-12-20T07:15:38Z", sunset: "2030-12-20T15:19:29Z", season: -0.999455}, {date: "2030-12-21", sunrise: "2030-12-21T07:16:11Z", sunset: "2030-12-21T15:19:56Z", season: -0.999735}, {date: "2030-12-22", sunrise: "2030-12-22T07:16:40Z", sunset: "2030-12-22T15:20:27Z", season: -0.99968}, {date: "2030-12-23", sunrise: "2030-12-23T07:17:07Z", sunset: "2030-12-23T15:21:01Z", season: -0.99929}], sunrise: "2030-12-21T07:16:11Z", sunset: "2030-12-21T15:19:56Z", until: "2030-12-21T23:00:00Z", next_due: "2030-12-21T23:00:00Z"}}
#     - {case: missing, input: {latitude: 50}, expect: {status: unknown, reason: input_unavailable}}
# --- end
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from astral import Observer
from astral.sun import sun_declination, sunrise, sunset

ZONE = ZoneInfo("Europe/Berlin")
DAY = timedelta(days=1)


def text(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def evaluate(call: dict[str, Any]) -> dict[str, Any]:
    used = ["latitude", "longitude"]
    place = Observer(*(float(call["inputs"][name]["value"]) for name in used))
    today = datetime.fromisoformat(call["now"]).astimezone(ZONE).date()
    days = []
    for offset in range(-2, 3):
        day = today + offset * DAY
        # 1 at the summer solstice, -1 at the winter solstice, 0 in between.
        height = sun_declination((day.toordinal() - 730120) / 36525) / 23.44
        days.append(
            {
                "date": day.isoformat(),
                "sunrise": text(sunrise(place, day, ZONE)),
                "sunset": text(sunset(place, day, ZONE)),
                "season": round(max(-1.0, min(1.0, height)), 6),
            }
        )
    midnight = text(datetime.combine(today + DAY, time(), ZONE))
    outputs = {
        "days": days,
        "sunrise": days[2]["sunrise"],
        "sunset": days[2]["sunset"],
        "until": midnight,
    }
    return {"outputs": outputs, "used": used, "next_due": midnight}
