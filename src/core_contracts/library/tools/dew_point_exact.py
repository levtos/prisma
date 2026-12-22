# --- prisma
# kind: tool
# category: calculation
# id: dew_point_exact
# interface: 1
# version: 1
# origin: local
# text: {name: "Taupunkt (Magnus)", description: "Berechnet den Taupunkt mit der Magnus-Formel.", help: "Wähle Temperatur und relative Luftfeuchte.", diagnosis: "Der Taupunkt liegt bei {dew_point} °C.", unavailable: "Prüfe Temperatur und Feuchte."}
# inputs:
#   temperature: {type: number, unit: "°C", minimum: -45, maximum: 60, required: true, quality: valid, label: "Temperatur", help: "Wähle die Raumtemperatur."}
#   humidity: {type: number, unit: "%", minimum: 0, maximum: 100, required: true, quality: valid, label: "Luftfeuchte", help: "Wähle die relative Feuchte."}
# settings: {}
# outputs:
#   dew_point: {type: number, unit: "°C", minimum: -100, maximum: 60, label: "Taupunkt", help: "Hier siehst du den Taupunkt."}
# requires: {python: 1}
# cost: small
# compute: {entry: evaluate}
# state: {}
# schedule: {}
# tests:
#   cases:
#     - {case: mild, input: {temperature: 20, humidity: 50}, expect: {status: valid, dew_point: 9.3}}
#     - {case: warm, input: {temperature: 25, humidity: 60}, expect: {status: valid, dew_point: 16.7}}
#     - {case: no_water, input: {temperature: 20, humidity: 0}, expect: {status: unknown, reason: invalid_value}}
#     - {case: missing, input: {temperature: 20}, expect: {status: unknown, reason: input_unavailable}}
# --- end
import math
from typing import Any


def evaluate(call: dict[str, Any]) -> dict[str, Any]:
    temperature = call["inputs"]["temperature"]["value"]
    humidity = call["inputs"]["humidity"]["value"]
    used = ["temperature", "humidity"]
    if humidity <= 0:
        return {"error": {"code": "invalid_value", "used": used}}
    gamma = math.log(humidity / 100) + 17.62 * temperature / (243.12 + temperature)
    return {"outputs": {"dew_point": round(243.12 * gamma / (17.62 - gamma), 1)}, "used": used}
