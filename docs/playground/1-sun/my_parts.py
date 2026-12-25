# --- prisma
# # Ein zweites eigenes Werkzeug: Es teilt den Tag nach der Sonne in vier Teile.
# kind: tool
# category: calculation
# id: my_parts
# interface: 1
# version: 1
# origin: local
# text: {name: "Eigene Tagesteile", description: "Teilt den Tag in Morgen, Tag, Abend und Nacht.", help: "Verbinde Aufgang und Untergang der Sonne.", diagnosis: "Gerade ist {now_is}.", unavailable: "Die Sonnenzeiten fehlen."}
# inputs:
#   sunrise: {type: instant, required: true, quality: valid, label: "Aufgang", help: "Wann die Sonne heute aufgeht."}
#   sunset: {type: instant, required: true, quality: valid, label: "Untergang", help: "Wann die Sonne heute untergeht."}
# settings:
#   morning: {type: integer, unit: min, minimum: 5, maximum: 180, default: 60, label: "Morgen", help: "So lange vor und nach dem Aufgang ist Morgen."}
#   evening: {type: integer, unit: min, minimum: 5, maximum: 180, default: 60, label: "Abend", help: "So lange vor und nach dem Untergang ist Abend."}
# outputs:
#   now_is: {type: text, label: "Jetzt", help: "Der Teil des Tages, der gerade gilt."}
#   start: {type: instant, label: "Beginn", help: "Wann dieser Teil begann."}
#   end: {type: instant, label: "Ende", help: "Wann der nächste Teil beginnt."}
#   phases: {type: list, label: "Alle Teile", help: "Von gestern bis morgen, mit Name, Beginn und Ende."}
# requires: {python: 1, tzdata: 2026}
# cost: small
# compute: {entry: evaluate}
# state: {}
# schedule: {next: end}
# tests:
#   cases:
#     - {case: noon, now: "2030-03-20T12:00:00Z", input: {sunrise: "2030-03-20T05:00:00Z", sunset: "2030-03-20T17:00:00Z"}, expect: {status: valid, now_is: "Tag", start: "2030-03-20T06:00:00Z", end: "2030-03-20T16:00:00Z", phases: [{name: "Morgen", main: "morning", date: "2030-03-19", start: "2030-03-19T04:00:00Z", end: "2030-03-19T06:00:00Z"}, {name: "Tag", main: "day", date: "2030-03-19", start: "2030-03-19T06:00:00Z", end: "2030-03-19T16:00:00Z"}, {name: "Abend", main: "evening", date: "2030-03-19", start: "2030-03-19T16:00:00Z", end: "2030-03-19T18:00:00Z"}, {name: "Nacht", main: "night", date: "2030-03-19", start: "2030-03-19T18:00:00Z", end: "2030-03-20T04:00:00Z"}, {name: "Morgen", main: "morning", date: "2030-03-20", start: "2030-03-20T04:00:00Z", end: "2030-03-20T06:00:00Z"}, {name: "Tag", main: "day", date: "2030-03-20", start: "2030-03-20T06:00:00Z", end: "2030-03-20T16:00:00Z"}, {name: "Abend", main: "evening", date: "2030-03-20", start: "2030-03-20T16:00:00Z", end: "2030-03-20T18:00:00Z"}, {name: "Nacht", main: "night", date: "2030-03-20", start: "2030-03-20T18:00:00Z", end: "2030-03-21T04:00:00Z"}, {name: "Morgen", main: "morning", date: "2030-03-21", start: "2030-03-21T04:00:00Z", end: "2030-03-21T06:00:00Z"}, {name: "Tag", main: "day", date: "2030-03-21", start: "2030-03-21T06:00:00Z", end: "2030-03-21T16:00:00Z"}, {name: "Abend", main: "evening", date: "2030-03-21", start: "2030-03-21T16:00:00Z", end: "2030-03-21T18:00:00Z"}, {name: "Nacht", main: "night", date: "2030-03-21", start: "2030-03-21T18:00:00Z", end: "2030-03-22T04:00:00Z"}], next_due: "2030-03-20T16:00:00Z"}}
#     - {case: longer_evening, now: "2030-03-20T15:30:00Z", input: {sunrise: "2030-03-20T05:00:00Z", sunset: "2030-03-20T17:00:00Z"}, settings: {evening: 120}, expect: {status: valid, now_is: "Abend", start: "2030-03-20T15:00:00Z", end: "2030-03-20T19:00:00Z", phases: [{name: "Morgen", main: "morning", date: "2030-03-19", start: "2030-03-19T04:00:00Z", end: "2030-03-19T06:00:00Z"}, {name: "Tag", main: "day", date: "2030-03-19", start: "2030-03-19T06:00:00Z", end: "2030-03-19T15:00:00Z"}, {name: "Abend", main: "evening", date: "2030-03-19", start: "2030-03-19T15:00:00Z", end: "2030-03-19T19:00:00Z"}, {name: "Nacht", main: "night", date: "2030-03-19", start: "2030-03-19T19:00:00Z", end: "2030-03-20T04:00:00Z"}, {name: "Morgen", main: "morning", date: "2030-03-20", start: "2030-03-20T04:00:00Z", end: "2030-03-20T06:00:00Z"}, {name: "Tag", main: "day", date: "2030-03-20", start: "2030-03-20T06:00:00Z", end: "2030-03-20T15:00:00Z"}, {name: "Abend", main: "evening", date: "2030-03-20", start: "2030-03-20T15:00:00Z", end: "2030-03-20T19:00:00Z"}, {name: "Nacht", main: "night", date: "2030-03-20", start: "2030-03-20T19:00:00Z", end: "2030-03-21T04:00:00Z"}, {name: "Morgen", main: "morning", date: "2030-03-21", start: "2030-03-21T04:00:00Z", end: "2030-03-21T06:00:00Z"}, {name: "Tag", main: "day", date: "2030-03-21", start: "2030-03-21T06:00:00Z", end: "2030-03-21T15:00:00Z"}, {name: "Abend", main: "evening", date: "2030-03-21", start: "2030-03-21T15:00:00Z", end: "2030-03-21T19:00:00Z"}, {name: "Nacht", main: "night", date: "2030-03-21", start: "2030-03-21T19:00:00Z", end: "2030-03-22T04:00:00Z"}], next_due: "2030-03-20T19:00:00Z"}}
#     - {case: missing, input: {sunrise: "2030-03-20T05:00:00Z"}, expect: {status: unknown, reason: input_unavailable}}
# --- end
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Europe/Berlin")


def text(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def evaluate(call: dict[str, Any]) -> dict[str, Any]:
    now = datetime.fromisoformat(call["now"])
    rise, down = (
        datetime.fromisoformat(call["inputs"][name]["value"]).astimezone(ZONE)
        for name in ("sunrise", "sunset")
    )
    wide = {name: timedelta(minutes=call["settings"][name]) for name in ("morning", "evening")}
    rows: list[dict[str, Any]] = []
    # Gestern und morgen gelten dieselben Uhrzeiten wie heute.
    for offset in (-1, 0, 1, 2):
        day = timedelta(days=offset)
        for name, main, start in (
            ("Morgen", "morning", rise + day - wide["morning"]),
            ("Tag", "day", rise + day + wide["morning"]),
            ("Abend", "evening", down + day - wide["evening"]),
            ("Nacht", "night", down + day + wide["evening"]),
        ):
            if rows:
                rows[-1]["end"] = text(start)
            date = (rise + day).date().isoformat()
            rows.append({"name": name, "main": main, "date": date, "start": text(start)})
    phases = rows[:12]
    current = next(
        (row for row in phases if datetime.fromisoformat(row["start"]) <= now
         < datetime.fromisoformat(row["end"])),
        None,
    )  # fmt: skip
    if current is None:
        return {"error": {"code": "outside_interval", "used": ["sunrise", "sunset"]}}
    return {
        "outputs": {
            "now_is": current["name"],
            "start": current["start"],
            "end": current["end"],
            "phases": phases,
        },
        "used": ["sunrise", "sunset"],
        "next_due": current["end"],
    }
