# --- prisma
# kind: tool
# category: calculation
# id: phase_times
# interface: 1
# version: 1
# origin: local
# text: {name: "Zeiten der Tagesphasen", description: "Teilt den Tag in zwölf Phasen. Jede beginnt automatisch, zur Sonne oder zur festen Uhrzeit.", help: "Verbinde die Sonnenzeiten und sag für jede Phase, wann sie beginnt.", diagnosis: "Die Zeiten der Phasen sind berechnet.", unavailable: "Prüfe die Sonnenzeiten und die Angaben der Phasen. Erlaubt sind auto, 06:30, Aufgang+30 und Untergang-15."}
# inputs:
#   sun: {type: list, required: true, quality: valid, label: "Sonnenzeiten", help: "Fünf Tage mit Aufgang, Untergang und Jahreszeit."}
#   begins: {type: object, required: true, quality: valid, label: "Beginn je Phase", help: "Zu jeder Phase auto, eine Uhrzeit, Aufgang+30 oder Untergang-15."}
# settings: {}
# outputs:
#   phases: {type: list, label: "Phasen", help: "Alle Phasen von gestern bis morgen mit Name, Beginn und Ende."}
# requires: {python: 1, tzdata: 2026}
# cost: small
# compute: {entry: evaluate}
# state: {}
# schedule: {}
# tests:
#   cases:
#     - {case: automatic, now: "2030-03-20T12:00:00Z", input: {sun: [{date: "2030-03-19", sunrise: "2030-03-19T05:00:00Z", sunset: "2030-03-19T17:00:00Z", season: 0}, {date: "2030-03-20", sunrise: "2030-03-20T05:00:00Z", sunset: "2030-03-20T17:00:00Z", season: 0}, {date: "2030-03-21", sunrise: "2030-03-21T05:00:00Z", sunset: "2030-03-21T17:00:00Z", season: 0}], begins: {}}, expect: {status: "valid", phases: [{name: "early_morning", main: "morning", date: "2030-03-20", start: "2030-03-20T02:36:00Z", end: "2030-03-20T05:00:00Z"}, {name: "morning", main: "morning", date: "2030-03-20", start: "2030-03-20T05:00:00Z", end: "2030-03-20T06:42:51Z"}, {name: "late_morning", main: "morning", date: "2030-03-20", start: "2030-03-20T06:42:51Z", end: "2030-03-20T08:25:42Z"}, {name: "forenoon", main: "day", date: "2030-03-20", start: "2030-03-20T08:25:42Z", end: "2030-03-20T10:08:34Z"}, {name: "midday", main: "day", date: "2030-03-20", start: "2030-03-20T10:08:34Z", end: "2030-03-20T12:12:00Z"}, {name: "afternoon", main: "day", date: "2030-03-20", start: "2030-03-20T12:12:00Z", end: "2030-03-20T14:36:00Z"}, {name: "late_afternoon", main: "day", date: "2030-03-20", start: "2030-03-20T14:36:00Z", end: "2030-03-20T15:48:00Z"}, {name: "early_evening", main: "evening", date: "2030-03-20", start: "2030-03-20T15:48:00Z", end: "2030-03-20T17:00:00Z"}, {name: "evening", main: "evening", date: "2030-03-20", start: "2030-03-20T17:00:00Z", end: "2030-03-20T18:42:51Z"}, {name: "late_evening", main: "evening", date: "2030-03-20", start: "2030-03-20T18:42:51Z", end: "2030-03-20T20:25:42Z"}, {name: "early_night", main: "evening", date: "2030-03-20", start: "2030-03-20T20:25:42Z", end: "2030-03-20T22:08:34Z"}, {name: "night", main: "night", date: "2030-03-20", start: "2030-03-20T22:08:34Z", end: "2030-03-21T02:36:00Z"}]}}
#     - {case: own_times, now: "2030-03-20T12:00:00Z", input: {sun: [{date: "2030-03-19", sunrise: "2030-03-19T05:00:00Z", sunset: "2030-03-19T17:00:00Z", season: 0}, {date: "2030-03-20", sunrise: "2030-03-20T05:00:00Z", sunset: "2030-03-20T17:00:00Z", season: 0}, {date: "2030-03-21", sunrise: "2030-03-21T05:00:00Z", sunset: "2030-03-21T17:00:00Z", season: 0}], begins: {early_morning: "Aufgang-30", morning: "06:30", late_morning: "06:00", evening: "Untergang + 15", night: "00:30"}}, expect: {status: "valid", phases: [{name: "early_morning", main: "morning", date: "2030-03-20", start: "2030-03-20T04:30:00Z", end: "2030-03-20T05:30:00Z"}, {name: "late_morning", main: "morning", date: "2030-03-20", start: "2030-03-20T05:30:00Z", end: "2030-03-20T08:25:42Z"}, {name: "forenoon", main: "day", date: "2030-03-20", start: "2030-03-20T08:25:42Z", end: "2030-03-20T10:08:34Z"}, {name: "midday", main: "day", date: "2030-03-20", start: "2030-03-20T10:08:34Z", end: "2030-03-20T12:12:00Z"}, {name: "afternoon", main: "day", date: "2030-03-20", start: "2030-03-20T12:12:00Z", end: "2030-03-20T14:36:00Z"}, {name: "late_afternoon", main: "day", date: "2030-03-20", start: "2030-03-20T14:36:00Z", end: "2030-03-20T15:48:00Z"}, {name: "early_evening", main: "evening", date: "2030-03-20", start: "2030-03-20T15:48:00Z", end: "2030-03-20T17:15:00Z"}, {name: "evening", main: "evening", date: "2030-03-20", start: "2030-03-20T17:15:00Z", end: "2030-03-20T18:42:51Z"}, {name: "late_evening", main: "evening", date: "2030-03-20", start: "2030-03-20T18:42:51Z", end: "2030-03-20T20:25:42Z"}, {name: "early_night", main: "evening", date: "2030-03-20", start: "2030-03-20T20:25:42Z", end: "2030-03-20T23:30:00Z"}, {name: "night", main: "night", date: "2030-03-20", start: "2030-03-20T23:30:00Z", end: "2030-03-21T04:30:00Z"}]}}
#     - {case: not_understood, now: "2030-03-20T12:00:00Z", input: {sun: [{date: "2030-03-19", sunrise: "2030-03-19T05:00:00Z", sunset: "2030-03-19T17:00:00Z", season: 0}, {date: "2030-03-20", sunrise: "2030-03-20T05:00:00Z", sunset: "2030-03-20T17:00:00Z", season: 0}, {date: "2030-03-21", sunrise: "2030-03-21T05:00:00Z", sunset: "2030-03-21T17:00:00Z", season: 0}], begins: {morning: "halb sieben"}}, expect: {status: "unknown", reason: "invalid_value"}}
#     - {case: missing, input: {begins: {}}, expect: {status: unknown, reason: input_unavailable}}
# --- end
import re
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Europe/Berlin")
DAY = timedelta(days=1)
PHASES = {
    "early_morning": "morning",
    "morning": "morning",
    "late_morning": "morning",
    "forenoon": "day",
    "midday": "day",
    "afternoon": "day",
    "late_afternoon": "day",
    "early_evening": "evening",
    "evening": "evening",
    "late_evening": "evening",
    "early_night": "evening",
    "night": "night",
}
# "auto": the first phase after sunrise, the first after sunset, and how much of the time
# between them each phase takes. The first parts belong to the day, the rest to the night.
SUMMER = (0, 9, (110, 111, 110, 111, 126, 142, 72, 71, 142, 89, 89, 267))
BETWEEN = (1, 8, (1, 1, 1, 1.2, 1.4, 0.7, 0.7, 1, 1, 1, 2.6, 1.4))
WINTER = (3, 6, (188, 126, 157, 54, 54, 108, 107, 108, 354, 61, 61, 62))
OWN = re.compile(r"(?:(\d{1,2}):(\d{2})|(aufgang|untergang)(?:([+-])(\d{1,3}))?)")


def evaluate(call: dict[str, Any]) -> dict[str, Any]:
    used = ["sun", "begins"]
    sun: dict[date, dict[str, datetime]] = {}
    seasons: dict[date, float] = {}
    for row in call["inputs"]["sun"]["value"]:
        day = date.fromisoformat(row["date"])
        sun[day] = {
            "aufgang": datetime.fromisoformat(row["sunrise"]),
            "untergang": datetime.fromisoformat(row["sunset"]),
        }
        seasons[day] = row["season"]
    wishes: list[re.Match[str] | None] = []
    for name in PHASES:
        words = re.sub(r"\s", "", str(call["inputs"]["begins"]["value"].get(name, "auto"))).lower()
        found = OWN.fullmatch(words)
        if words != "auto" and (
            not found or found[1] and (int(found[1]) > 23 or int(found[2]) > 59)
        ):
            return {"error": {"code": "invalid_value", "used": used}}
        wishes.append(found)

    def shared(form: tuple[int, int, tuple[float, ...]], day: date, index: int) -> datetime:
        """The time between two moments of the sun, shared out as the form says."""
        first, evening, shares = form
        if first <= index < evening:
            begin, end = sun[day]["aufgang"], sun[day]["untergang"]
            parts, position = shares[: evening - first], index - first
        else:
            night = day - DAY if index < first else day
            begin, end = sun[night]["untergang"], sun[night + DAY]["aufgang"]
            parts, position = shares[evening - first :], (index - evening) % 12
        return begin + (end - begin) * (sum(parts[:position]) / sum(parts))

    def automatic(day: date, index: int) -> datetime:
        season = seasons[day]
        base = shared(BETWEEN, day, index)
        other = shared(SUMMER if season > 0 else WINTER, day, index)
        return base + (other - base) * abs(season)

    def begin(day: date, index: int) -> datetime:
        found = wishes[index]
        if found is None:
            return automatic(day, index)
        if found[1]:
            return datetime.combine(day, time(int(found[1]), int(found[2])), ZONE)
        minutes = int((found[4] or "+") + (found[5] or "0"))
        return sun[day][found[3]] + timedelta(minutes=minutes)

    rows = []
    for day in sorted(sun)[1:-1]:
        # A day of phases runs from one early morning to the next.
        auto = [*(automatic(day, index) for index in range(12)), automatic(day + DAY, 0)]
        starts = {0: begin(day, 0), 12: begin(day + DAY, 0)}
        for index, wish in list(enumerate(wishes))[1:]:
            if wish:
                own = begin(day, index)
                if own < starts[0] and wish[1]:
                    own = begin(day + DAY, index)
                starts[index] = min(own, starts[12])
        fixed = sorted(starts)
        for before, after in zip(fixed, fixed[1:], strict=False):
            # No phase begins before the one in front of it. An overtaken one is left out.
            starts[after] = max(starts[before], starts[after])
            between = range(before + 1, after)
            if all(starts[before] < auto[index] < starts[after] for index in between):
                starts |= {index: auto[index] for index in between}
                continue
            # Automatic times that no longer fit share the room between two own times.
            for index in between:
                share = (auto[index] - auto[before]) / (auto[after] - auto[before])
                starts[index] = starts[before] + (starts[after] - starts[before]) * share
        ends = [starts[index + 1] for index in range(12)]
        for name, start, end in zip(PHASES, (starts[i] for i in range(12)), ends, strict=True):
            if start < end:
                rows.append(
                    {
                        "name": name,
                        "main": PHASES[name],
                        "date": day.isoformat(),
                        "start": text(start),
                        "end": text(end),
                    }
                )
    return {"outputs": {"phases": rows}, "used": used}


def text(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
