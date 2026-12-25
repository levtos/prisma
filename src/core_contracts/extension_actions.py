"""One table of tool actions for the service, the CLI and MCP: rights, help and refusals.

Pure data without imports from the runtime, so the thin clients stay thin.
"""

import re
from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any

# Each mode includes the ones before it. "prepare" is the emergency step "only prepare".
MODES = ("off", "read", "prepare", "switch")
KEYS = ("cli", "mcp")
OVERLAP_MINUTES = 15
HOUR = timedelta(hours=1)

# action: (needed mode, help). ``None`` as mode: only you, never a key.
ACTIONS: dict[str, tuple[str | None, str]] = {
    "list": ("read", "Zeigt Werkzeuge, Baupläne, Verträge, Entwürfe und wartende Vorlagen."),
    "show": ("read", "Zeigt eine Fassung oder deinen Entwurf."),
    "uses": ("read", "Zeigt die Verträge, die eine Fassung benutzen."),
    "explain": ("read", "Erklärt die aktuelle Antwort eines Vertrags."),
    "view": ("read", "Öffnet die gespeicherten Sichten eines Vertrags."),
    "query": ("read", "Öffnet die gespeicherten Sichten eines Vertrags."),
    "suggest": ("read", "Schlägt passende Quellen für die Rollen vor."),
    "usable": ("read", "Zeigt Name und Art von allem, was eine Regel lesen kann."),
    "receipt": ("read", "Zeigt die Quittung zu einer Auftragsnummer."),
    "activity": ("read", "Zeigt erfolgte Wechsel und das freie Kontingent."),
    "equivalence": ("read", "Vergleicht feste Zweige mit ihren Bauplänen, nur in Zahlen."),
    "create": ("prepare", "Legt einen Entwurf an. Er gilt noch nicht."),
    "edit": ("prepare", "Ändert deinen Entwurf. Nenne dazu seinen letzten Zähler."),
    "import": ("prepare", "Prüft ein Paket und legt daraus einen Entwurf an."),
    "export": ("prepare", "Liefert eine Fassung als Paket ohne Verknüpfungen."),
    "check": ("prepare", "Prüft eine Fassung vollständig, ohne etwas zu ändern."),
    "test": ("prepare", "Rechnet alle Beispiele einer Fassung."),
    "simulate": ("prepare", "Rechnet mit deinen Beispielwerten, ohne etwas zu ändern."),
    "replay": ("prepare", "Vergleicht beide Fassungen über den bisherigen Verlauf."),
    "preview": ("prepare", "Zeigt alle Auswirkungen und merkt den Plan 15 Minuten."),
    "stage": ("prepare", "Legt die Änderung zur Entscheidung vor."),
    "withdraw": ("prepare", "Zieht eine eigene Vorlage zurück."),
    "activate": ("switch", "Übernimmt genau den gezeigten Plan."),
    "rollback": ("switch", "Nimmt einen Wechsel zurück oder kehrt zu einer Fassung zurück."),
    # Real reports of the whole house: for the person only, never for an AI access.
    "trial": (None, "Rechnet mit echten Werten von jetzt und bis zu sieben Tagen."),
    "accept": (None, "Übernimmt eine wartende Vorlage."),
    "reject": (None, "Lehnt eine wartende Vorlage ab."),
    "recheck": (None, "Prüft eine wartende Vorlage neu."),
    "policy": (None, "Ändert Schutz und Obergrenze."),
    "access": (None, "Ändert Rechte und Schlüssel eines Zugangs."),
    "readers": (None, "Trägt ein, welches Plugin welchen Vertrag liest."),
}
CLIENT_ACTIONS = tuple(name for name, (mode, _) in ACTIONS.items() if mode)

_TEXT = {"type": "string"}
_COUNT = {"type": "integer", "minimum": 0}
FIELDS: dict[str, dict[str, Any]] = {
    "target": {**_TEXT, "description": "Kennung@Fassung, tool:Kennung@Fassung oder Vertrag"},
    "source": {**_TEXT, "description": "Vollständiger Dateitext"},
    "tools": {"type": "object", "description": "Mitgebrachte Werkzeugdateien je Fassung"},
    "document": {"type": "object", "description": "Geänderte Felder der Datei als Objekt"},
    "draft_id": _TEXT,
    "edit_no": _COUNT,
    "bindings": {"type": "array", "items": {"type": "object"}},
    "receipt": {**_TEXT, "description": "Auftragsnummer des Wechsels, der zurück soll"},
    "base_revision": _COUNT,
    "inputs": {"type": "object"},
    "settings": {"type": "object"},
    "now": {**_TEXT, "description": "Zeitpunkt der Probe, ISO 8601 mit Zeitzone"},
    "reason": {**_TEXT, "maxLength": 256},
    "dry_run": {"type": "boolean", "description": "Nur prüfen, nichts ändern"},
    "request_id": {**_TEXT, "minLength": 1, "maxLength": 128},
    "plan_id": _TEXT,
    "plan_digest": _TEXT,
    "pending_id": _TEXT,
    "display_revision": _COUNT,
    "bundle": {"type": "object"},
    "choices": {"type": "object"},
    "offset": _COUNT,
    "days": {"type": "integer", "minimum": 0, "maximum": 7},
    "start": {**_TEXT, "description": "Leerer Anfang: blueprint, tool oder python"},
    "copy": {**_TEXT, "maxLength": 80, "description": "Name für einen eigenen neuen Entwurf"},
    "renumber": {"type": "boolean", "description": "Eine belegte Nummer wird die nächste freie"},
    "outline": {"type": "boolean", "description": "Auch die Felder und ihr Schema liefern"},
}
_CONTENT = ("target", "source", "tools", "document", "draft_id", "edit_no")
_PLAN = (*_CONTENT, "bindings", "receipt", "base_revision", "inputs", "settings", "now", "reason")
_SWITCH = ("request_id", "plan_id", "plan_digest", "dry_run", *_PLAN)
USED: dict[str, tuple[str, ...]] = {
    "list": (),
    "equivalence": (),
    "usable": (),
    "trial": (*_CONTENT, "inputs", "settings", "days"),
    "show": ("target", "draft_id", "outline"),
    "receipt": ("request_id",),
    "activity": ("offset",),
    "suggest": ("target", "choices"),
    "create": (*_CONTENT, "start", "copy", "renumber"),
    "edit": (*_CONTENT, "renumber"),
    "import": ("bundle",),
    "withdraw": ("pending_id", "display_revision"),
    "activate": _SWITCH,
    "rollback": _SWITCH,
    **dict.fromkeys(("uses", "explain", "view", "query", "export"), ("target",)),
    **dict.fromkeys(
        ("check", "test", "simulate", "replay", "preview", "stage"), (*_PLAN, "dry_run")
    ),
}
REQUIRED = {
    "receipt": ["request_id"],
    "edit": ["draft_id", "edit_no"],
    "import": ["bundle"],
    "withdraw": ["pending_id", "display_revision"],
    **dict.fromkeys(("uses", "explain", "view", "query", "export", "suggest"), ["target"]),
}


def mcp_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": "extension_" + name,
            "description": ACTIONS[name][1],
            "inputSchema": {
                "type": "object",
                "properties": {field: FIELDS[field] for field in USED[name]},
                "required": REQUIRED.get(name, []),
                "additionalProperties": False,
            },
            "annotations": {
                "readOnlyHint": ACTIONS[name][0] == "read",
                "openWorldHint": False,
            },
        }
        for name in CLIENT_ACTIONS
    ]


def allowed(mode: str, action: str) -> bool:
    needed = ACTIONS[action][0]
    return needed is not None and MODES.index(mode) >= MODES.index(needed)


def live_fingerprints(entry: Mapping[str, Any] | None, now: datetime) -> list[str]:
    """The current key and, during a rotation you allowed, the previous one."""
    if not entry or entry.get("mode") not in MODES[1:]:
        return []
    found = [entry["fingerprint"]] if entry.get("fingerprint") else []
    before = entry.get("previous")
    if before and now < datetime.fromisoformat(before["until"].replace("Z", "+00:00")):
        found.append(before["fingerprint"])
    return found


# One sentence per refusal: what is wrong and what you can do. The same words everywhere.
MESSAGES = {
    "access_denied": "Dieser Zugang darf das nicht – bitte Benni um die Freigabe.",
    "origin_locked": "Der Zugang hinter dieser Vorlage ist gesperrt – gib ihn frei oder lehne ab.",
    "revision_conflict": "Inzwischen hat sich etwas geändert – zeige die Auswirkungen erneut an.",
    "activation_effects_conflict": "Die Folgen haben sich geändert – zeige sie erneut an.",
    "plan_conflict": "Dieser Plan passt nicht mehr – zeige die Auswirkungen erneut an.",
    "plan_expired": "Der Plan ist älter als 15 Minuten – zeige die Auswirkungen erneut an.",
    "pending_conflict": "Diese Vorlage wurde inzwischen geändert – sieh sie dir noch einmal an.",
    "pending_failed": "Diese Vorlage hat einen Fehler – prüfe sie zuerst neu.",
    "pending_limit": "Es warten schon zu viele Vorlagen – entscheide zuerst über einige davon.",
    "request_conflict": "Diese Auftragsnummer gehört zu einem anderen Auftrag – nimm eine neue.",
    "request_id_required": "Es fehlt eine Auftragsnummer – gib eine eindeutige Nummer mit.",
    "draft_conflict": "Der Entwurf wurde inzwischen geändert – öffne ihn neu.",
    "version_conflict": "Diese Fassung gibt es schon mit anderem Inhalt – nimm eine neue Nummer.",
    "contract_conflict": "Dieser Vertrag gehört zu etwas anderem – wähle einen anderen Namen.",
    "rollback_conflict": "Danach kam ein weiterer Wechsel – nimm zuerst den neueren zurück.",
    "rollback_unavailable": "Zu diesem Wechsel fehlt der Rückweg – wähle selbst eine Fassung.",
    "rollback_in_use": "Andere Verträge lesen diese Antwort – stelle sie zuerst um.",
    "not_found": "Das gibt es hier nicht mehr – lade die Liste neu.",
    "missing_binding": "Es fehlt eine Quelle – ordne jede Angabe einer Quelle zu.",
    "invalid_bindings": "Die Auswahl der Verträge stimmt nicht – wähle sie neu.",
    "invalid_target": "Die Auswahl der Verträge stimmt nicht – wähle sie neu.",
    "unknown_setting": "Eine Einstellung kennt diese Fassung nicht – öffne sie neu.",
    "incompatible_reader": "Ein Leser versteht die neuen Antworten nicht – lege einen neuen "
    "Vertrag daneben an.",
    "example_mismatch": "Ein Beispiel ergibt etwas anderes als erwartet – prüfe das Beispiel.",
    "missing_expectation": "Einem Beispiel fehlt das erwartete Ergebnis – trage es nach.",
    "missing_reason": "Einem Beispiel fehlt der erwartete Grund – trage ihn nach.",
    "coverage_required": "Es fehlen Beispiele – nimm zwei gültige und eines ohne Antwort.",
    "sequence_required": "Es fehlt ein Beispiel, das ein früheres fortsetzt – ergänze eines.",
    "unknown_case": "Ein Beispiel setzt ein unbekanntes fort – wähle ein vorhandenes.",
    "duplicate_case": "Zwei Beispiele heißen gleich – benenne eines um.",
    "unordered_sequence": "Ein fortgesetztes Beispiel liegt vor seinem Anfang – prüfe die Zeiten.",
    "unknown_tool": "Ein benutztes Werkzeug fehlt – lies zuerst seine Datei ein.",
    "tool_cycle": "Werkzeuge benutzen sich im Kreis – nimm eines davon heraus.",
    "tool_depth": "Mehr als acht Werkzeuge liegen ineinander – fasse einige zusammen.",
    "tool_count": "Mehr als 32 Werkzeuge sind beteiligt – fasse einige zusammen.",
    "tool_size": "Das Werkzeug ist zu groß – teile es auf.",
    "tool_mismatch": "Eine Werkzeugdatei passt nicht zu ihrem Namen – lies sie neu ein.",
    "unused_tool": "Eine beigelegte Werkzeugdatei wird nicht benutzt – nimm sie heraus.",
    "port_mismatch": "Eingänge und Ausgaben passen nicht zum Werkzeug – prüfe die Zuordnung.",
    "output_mismatch": "Zu einer Ausgabe fehlt der Schritt – gib ihm denselben Namen.",
    "not_a_step": "Dieses Werkzeug ist kein Rechenschritt – wähle ein anderes.",
    "cycle_or_unknown_name": "Ein Schritt nennt etwas Unbekanntes oder sich selbst – prüfe die "
    "Namen.",
    "duplicate_name": "Ein Name steht für zwei Dinge – benenne eines um.",
    "setting_type": "Eine Einstellung kann keine Liste sein – nimm Zahl, Text oder Ja/Nein.",
    "state_size": "Das Werkzeug merkt sich zu viel – erlaubt sind 16 KB.",
    "value_size": "Ein Wert ist zu groß – nimm weniger Einträge.",
    "operation_budget": "Die Rechnung braucht zu viele Schritte – teile sie auf.",
    "evidence_unsupported": "Diese Vorlage kann keine Listen, Ereignisse oder Zeiten benutzen – "
    "nimm den Zusatz für Belege heraus.",
    "unknown_category": "Diese Werkzeugart kennt Prisma nicht – prüfe die Datei.",
    "unsupported_interface": "Diese Datei braucht eine andere Prisma-Fassung – prüfe die Datei.",
    "incomplete_requires": "Unter requires fehlt eine Angabe – jeder Bauplan braucht formula: 1, mit Werkzeugen auch tool: 1.",
    "unknown_state": "Eine Regel nennt einen unbekannten Zustand – wähle einen aus der Liste.",
    "name_required": "Es fehlt ein Name – nimm ein bis achtzig Zeichen.",
    "unknown_name": "Eine Rechnung nennt etwas Unbekanntes – nutze die Namen aus der Hilfe.",
    "unknown_option": "Diese Auswahl gibt es hier nicht – wähle eine aus der Liste.",
    "unknown_zone": "Diese Zeitzone kennt Prisma nicht – nimm zum Beispiel Europe/Berlin.",
    "unit_mismatch": "Die Einheiten passen nicht zusammen – prüfe Eingänge und Ergebnis.",
    "unordered_points": "Die Punkte sind nicht aufsteigend – sortiere sie nach dem ersten Wert.",
    "order_required": "Es fehlt die Reihenfolge – trage ein, was zuerst zählt.",
    "duration_required": "Es fehlt die Dauer – trage ein, wie lange es gilt.",
    "thresholds_required": "Es fehlen zwei Grenzen – die untere muss kleiner als die obere sein.",
    "pace_interval": "Der Mindestabstand fehlt oder ist länger als die Wartezeit – prüfe beide.",
    "pace_remembers": "Zähler, Summen und Ereignisse brauchen jeden Wert – nimm den Takt heraus.",
    "pace_blueprint_only": "Der Rechentakt gehört in den Bauplan – nimm ihn aus dem Werkzeug.",
    "duplicate_entry": "Ein Eintrag steht doppelt in der Liste – entferne einen davon.",
    "same_version": "Der Umzug nennt zweimal dieselbe Fassung – prüfe die Nummern.",
    "bounds_required": "Einer Zahl fehlen die Grenzen – trage kleinsten und größten Wert ein.",
    "invalid_range": "Ein Wert liegt außerhalb seiner Grenzen – wähle einen passenden.",
    "invalid_type": "Ein Wert hat die falsche Art – prüfe deine Eingaben.",
    "missing_role": "Es fehlt eine Quelle – ordne jede Angabe einer Quelle zu.",
    "template_mismatch": "Diese Vorlage gehört zu einer anderen Fassung – wähle die passende.",
    "file_size": "Die Datei ist zu groß – nimm höchstens 1 MB.",
    "digest_mismatch": "Das Paket wurde verändert – sichere es noch einmal neu.",
    "python_unavailable": "Eigene Rechenverfahren sind hier gesperrt – prüfe den Systemzustand.",
    "plan_limit": "Das ist zu viel auf einmal – wähle weniger Verträge.",
    "key_required": "Dieser Zugang hat keinen Schlüssel – erstelle zuerst einen neuen.",
    "registry_required": "Es gibt noch keine Konfiguration – richte zuerst Prisma ein.",
    "invalid_yaml": "Der Text lässt sich nicht lesen – prüfe Klammern, Anführungszeichen und "
    "Einrückung.",
    "single_document": "Der Text beschreibt keine Datei – beginne mit einer Zeile wie kind: tool.",
    "ambiguous_scalar": "Ein Wert ist mehrdeutig – setze ihn in Anführungszeichen.",
    "empty_scalar": "Hinter einem Namen fehlt der Wert – trage ihn ein oder nimm die Zeile heraus.",
    "invalid_key": "Ein Name steht doppelt oder ist keiner – prüfe die markierte Stelle.",
    "unsafe_yaml": "Verweise und besondere Arten sind im Text nicht erlaubt – schreibe den "
    "Wert aus.",
    "structure_limit": "Der Text ist zu groß oder zu tief verschachtelt – teile ihn auf.",
    "list_limit": "Eine Liste hat mehr als 1024 Einträge – kürze sie.",
    "missing_header": "Der Datei fehlt der Kopf – beginne mit einer Zeile # --- prisma.",
    "invalid_header_line": "Im Kopf fehlt am Zeilenanfang ein # – ergänze es.",
    "unfinished_header": "Der Kopf hat kein Ende – ergänze die Zeile # --- end.",
    "reserved_output": "Eine Ausgabe trägt einen Namen, den Prisma selbst braucht – benenne "
    "sie um.",
    "name_collision": "Ein Name steht für zwei Dinge – benenne eines um.",
    "state_collision": "Ein gemerkter Wert heißt wie etwas anderes – benenne ihn um.",
    "missing_test_case": "Es fehlen Beispiele – nimm mindestens eines auf.",
    "sequence_incomplete": "Eine Folge von Beispielen ist unvollständig – prüfe ihre Namen.",
    "argument_count": "Eine Funktion hat zu viele oder zu wenige Angaben – sieh in der Hilfe nach.",
    "operation_unknown": "Diese Funktion gibt es nicht – sieh in der Hilfe nach.",
    "expression_size": "Eine Rechnung ist zu lang – teile sie in zwei Schritte.",
    "expression_depth": "Eine Rechnung ist zu tief verschachtelt – teile sie in zwei Schritte.",
    "expression_token": "Eine Rechnung enthält ein unbekanntes Zeichen – prüfe sie.",
    "expression_end": "Eine Rechnung hört mittendrin auf – ergänze sie.",
    "expression_group": "In einer Rechnung fehlt eine Klammer – ergänze sie.",
    "expression_atom": "In einer Rechnung fehlt ein Wert – ergänze ihn.",
    "expression_trailing": "In einer Rechnung fehlt ein Rechenzeichen – ergänze es.",
    "literal_size": "Ein Text in einer Rechnung ist zu lang – kürze ihn.",
    "comparison_chain": "Vergleiche nur zwei Werte auf einmal – verbinde sie mit and.",
    "blueprint_required": "Das ist kein Bauplan – beginne mit kind: contract_blueprint.",
    "not_attachable": "Dieses Werkzeug lässt sich nicht anhängen – nimm es als Schritt.",
    "unknown_role": "Eine Zuordnung nennt einen Eingang, den es nicht gibt – prüfe die Namen.",
    "unknown_input": "Es ist ein Eingang genannt, den es nicht gibt – prüfe die Namen.",
    "unknown_output": "Es ist eine Ausgabe genannt, die es nicht gibt – prüfe die Namen.",
    "unknown_field": "Es ist eine Angabe genannt, die es nicht gibt – prüfe die Namen.",
    "incomplete_outputs": "Nicht jede Ausgabe wird berechnet – ergänze die fehlende.",
    "binding_mismatch": "Eine Quelle gehört zu keinem Eingang – ordne sie neu zu.",
    "invalid_next_due": "Der nächste Zeitpunkt liegt nicht in der Zukunft – prüfe die Rechnung.",
    "invalid_placeholder": "Ein Satz nennt in Klammern etwas Unbekanntes – nimm den Namen "
    "einer Ausgabe.",
    "invalid_dry_run": "Hier gibt es keine reine Prüfung – lass die Angabe weg.",
    "missing_entry": "An der genannten Stelle fehlt eine Angabe – ergänze sie.",
    "unknown_entry": "Die genannte Stelle kennt Prisma nicht – prüfe die Schreibweise.",
    "invalid_definition": "Die Angaben sind unvollständig oder ungültig – prüfe deine Eingaben.",
}
_CODE = re.compile(r"[a-z_]{1,60}")
_DETAIL = re.compile(r"[a-z0-9_@.,]{1,80}")
_SHAPE = {"missing": "missing_entry", "extra_forbidden": "unknown_entry"}


def refusal(error: Exception) -> dict[str, str]:
    """Code, place and sentence of a refusal. Input never comes back in it."""
    code, _, detail = str(error).partition(":") if type(error) is ValueError else ("", "", "")
    if not _CODE.fullmatch(code):
        code, detail = "invalid_definition", ""
    # A file with a wrong shape: the first place in it that is missing, unknown or invalid.
    places = getattr(error, "errors", None)
    if callable(places) and (found := places()):
        shape = found[0]
        detail = ".".join(str(part) for part in shape["loc"])
        return {
            "code": code,
            "path": detail if _DETAIL.fullmatch(detail) else "",
            "message": MESSAGES[_SHAPE.get(shape["type"], "invalid_definition")],
        }
    message = MESSAGES.get(code) or (
        "Das eigene Rechenverfahren ist gescheitert – prüfe die Datei."
        if code.startswith("python_")
        else MESSAGES["invalid_definition"]
    )
    return {"code": code, "path": detail if _DETAIL.fullmatch(detail) else "", "message": message}
