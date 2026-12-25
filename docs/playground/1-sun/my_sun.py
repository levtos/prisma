# --- prisma
# # Ein eigenes Werkzeug: Wann geht die Sonne heute auf und unter?
# kind: tool
# category: calculation
# id: my_sun
# interface: 1
# version: 1
# origin: local
# text: {name: "Eigene Sonnenzeiten", description: "Rechnet Aufgang und Untergang für einen Ort aus.", help: "Verbinde Breite und Länge.", diagnosis: "Aufgang {sunrise}, Untergang {sunset}.", unavailable: "Breite oder Länge fehlt."}
# inputs:
#   latitude: {type: number, unit: "°", minimum: -60, maximum: 60, required: true, quality: valid, label: "Breite", help: "Breitengrad, nach Norden positiv."}
#   longitude: {type: number, unit: "°", minimum: -180, maximum: 180, required: true, quality: valid, label: "Länge", help: "Längengrad, nach Osten positiv."}
# settings: {}
# outputs:
#   sunrise: {type: instant, label: "Aufgang", help: "Wann die Sonne heute aufgeht."}
#   sunset: {type: instant, label: "Untergang", help: "Wann die Sonne heute untergeht."}
# requires: {python: 1, tzdata: 2026}
# cost: small
# compute: {entry: evaluate}
# state: {}
# schedule: {next: midnight}
# tests:
#   cases:
#     - {case: summer, now: "2030-06-21T12:00:00Z", input: {latitude: 50, longitude: 10}, expect: {status: valid, sunrise: "2030-06-21T03:10:10Z", sunset: "2030-06-21T19:32:28Z", next_due: "2030-06-21T22:00:00Z"}}
#     - {case: winter, now: "2030-12-21T12:00:00Z", input: {latitude: 50, longitude: 10}, expect: {status: valid, sunrise: "2030-12-21T07:15:47Z", sunset: "2030-12-21T15:19:52Z", next_due: "2030-12-21T23:00:00Z"}}
#     - {case: missing, input: {latitude: 50}, expect: {status: unknown, reason: input_unavailable}}
# --- end
from datetime import UTC, datetime, time, timedelta
from math import acos, asin, cos, degrees, pi, radians, sin, tan
from typing import Any
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Europe/Berlin")


def text(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def evaluate(call: dict[str, Any]) -> dict[str, Any]:
    latitude = radians(call["inputs"]["latitude"]["value"])
    longitude = call["inputs"]["longitude"]["value"]
    today = datetime.fromisoformat(call["now"]).astimezone(ZONE).date()
    # Die Bahn der Sonne, auf wenige Minuten genau.
    turn = 2 * pi * (today.timetuple().tm_yday - 1) / 365
    height = asin(0.39795 * cos(0.98563 * radians(today.timetuple().tm_yday - 173)))
    drift = 229.18 * (0.000075 + 0.001868 * cos(turn) - 0.032077 * sin(turn)
                      - 0.014615 * cos(2 * turn) - 0.040849 * sin(2 * turn))  # fmt: skip
    noon = datetime.combine(today, time(12), UTC) - timedelta(minutes=4 * longitude + drift)
    edge = sin(radians(-0.833)) / (cos(latitude) * cos(height)) - tan(latitude) * tan(height)
    half = timedelta(minutes=4 * degrees(acos(edge)))
    midnight = text(datetime.combine(today + timedelta(days=1), time(), ZONE))
    return {
        "outputs": {"sunrise": text(noon - half), "sunset": text(noon + half)},
        "used": ["latitude", "longitude"],
        "next_due": midnight,
    }
