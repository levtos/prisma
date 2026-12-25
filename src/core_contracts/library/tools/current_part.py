# --- prisma
# kind: tool
# category: calculation
# id: current_part
# interface: 1
# version: 1
# origin: local
# text: {name: "Was gilt gerade?", description: "Findet in einer Liste mit Beginn und Ende den Eintrag, der jetzt gilt.", help: "Verbinde eine Liste. Jeder Eintrag braucht start und end.", diagnosis: "Der Eintrag gilt bis {end}.", unavailable: "Zu dieser Zeit steht nichts in der Liste."}
# inputs:
#   parts: {type: list, required: true, quality: valid, label: "Liste", help: "Einträge mit Beginn und Ende."}
# settings: {}
# outputs:
#   part: {type: object, label: "Eintrag", help: "Der Eintrag, der jetzt gilt."}
#   end: {type: instant, label: "Bis", help: "Wann er endet."}
# requires: {python: 1}
# cost: small
# compute: {entry: evaluate}
# state: {}
# schedule: {next: end}
# tests:
#   cases:
#     - {case: second, now: "2030-01-01T10:00:00Z", input: {parts: [{name: a, start: "2030-01-01T08:00:00Z", end: "2030-01-01T10:00:00Z"}, {name: b, start: "2030-01-01T10:00:00Z", end: "2030-01-01T12:00:00Z"}]}, expect: {status: valid, part: {name: b, start: "2030-01-01T10:00:00Z", end: "2030-01-01T12:00:00Z"}, end: "2030-01-01T12:00:00Z", next_due: "2030-01-01T12:00:00Z"}}
#     - {case: later, now: "2030-01-01T13:00:00Z", input: {parts: [{name: a, start: "2030-01-01T08:00:00Z", end: "2030-01-01T10:00:00Z"}]}, expect: {status: unknown, reason: outside_interval}}
#     - {case: first, now: "2030-01-01T08:00:00Z", input: {parts: [{name: "a", start: "2030-01-01T08:00:00Z", end: "2030-01-01T10:00:00Z"}]}, expect: {status: "valid", part: {name: "a", start: "2030-01-01T08:00:00Z", end: "2030-01-01T10:00:00Z"}, end: "2030-01-01T10:00:00Z", next_due: "2030-01-01T10:00:00Z"}}
#     - {case: missing, expect: {status: unknown, reason: input_unavailable}}
# --- end
from datetime import datetime
from typing import Any


def evaluate(call: dict[str, Any]) -> dict[str, Any]:
    now = datetime.fromisoformat(call["now"])
    for part in call["inputs"]["parts"]["value"]:
        if datetime.fromisoformat(part["start"]) <= now < datetime.fromisoformat(part["end"]):
            end = part["end"]
            return {"outputs": {"part": part, "end": end}, "used": ["parts"], "next_due": end}
    return {"error": {"code": "outside_interval", "used": ["parts"]}}
