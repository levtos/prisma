# --- prisma
# kind: tool
# category: calculation
# id: double_value
# interface: 1
# version: 1
# origin: local
# text: {name: "Verdoppeln", description: "Du erhältst das Doppelte.", help: "Wähle eine Zahl.", diagnosis: "Du erhältst {result}.", unavailable: "Prüfe deine Zahl."}
# inputs:
#   value: {type: integer, minimum: 0, maximum: 10, required: true, quality: valid, label: "Zahl", help: "Wähle null bis zehn."}
# settings: {}
# outputs:
#   result: {type: integer, minimum: 0, maximum: 20, label: "Ergebnis", help: "Hier siehst du das Doppelte."}
# requires: {python: 1}
# cost: small
# compute: {entry: evaluate}
# state: {}
# schedule: {}
# tests:
#   cases:
#     - {case: normal, input: {value: 3}, expect: {status: valid, result: 6}}
#     - {case: boundary, input: {value: 10}, expect: {status: valid, result: 20}}
#     - {case: missing, input: {value: null}, expect: {status: unknown, reason: input_unavailable}}
# --- end
def evaluate(call):
    return {"outputs": {"result": 2 * call["inputs"]["value"]["value"]}, "used": ["value"]}
