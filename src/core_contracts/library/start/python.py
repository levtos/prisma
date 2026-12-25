# --- prisma
# # Der Kopf bis zur Endezeile beschreibt das Werkzeug, darunter steht das Programm.
# kind: tool
# category: calculation
# id: my_python_tool
# interface: 1
# version: 1
# origin: local
# text: {name: "Neues Python-Werkzeug", description: "Rechnet einen Wert um.", help: "Verbinde eine Zahl.", diagnosis: "Das Ergebnis ist {result}.", unavailable: "Der Wert fehlt."}
# inputs:
#   measured: {type: number, minimum: -1000000, maximum: 1000000, required: true, quality: valid, label: "Wert", help: "Die Zahl, die umgerechnet wird."}
# settings:
#   factor: {type: number, minimum: -1000, maximum: 1000, default: 2, label: "Faktor", help: "Damit wird der Wert malgenommen."}
# outputs:
#   result: {type: number, minimum: -1000000000, maximum: 1000000000, label: "Ergebnis", help: "Der umgerechnete Wert."}
# requires: {python: 1}
# cost: small
# compute: {entry: evaluate}
# state: {}
# schedule: {}
# tests:
#   cases:
#     - {case: doubled, input: {measured: 4}, expect: {status: valid, result: 8}}
#     - {case: other_factor, input: {measured: 4}, settings: {factor: 3}, expect: {status: valid, result: 12}}
#     - {case: missing, input: {measured: null}, expect: {status: unknown, reason: input_unavailable}}
# --- end
from typing import Any


def evaluate(call: dict[str, Any]) -> dict[str, Any]:
    # call["inputs"] nennt die Eingänge, call["settings"] deine Einstellungen,
    # call["now"] den Zeitpunkt und call["state"] das eigene Gedächtnis.
    measured = call["inputs"]["measured"]["value"]
    result = measured * call["settings"]["factor"]
    # "used" zählt auf, welche Eingänge das Ergebnis erklärt haben.
    return {"outputs": {"result": result}, "used": ["measured"]}
