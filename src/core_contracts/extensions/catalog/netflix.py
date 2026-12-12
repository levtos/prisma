"""One resolver observation, scoped to the current Apple TV session."""

from datetime import datetime, timedelta
from typing import Any

from core_contracts.model import checksum
from core_contracts.quality import FieldValue, Reason, ReasonCode, unknown
from core_contracts.value_origin import ValueOrigin

from .catalog_playback import live_input, record_title
from .managed_catalog import definition, head, head_key, identity


def stamp(value: Any) -> datetime | None:
    try:
        dt = datetime.fromisoformat(value)
        return dt if dt.tzinfo else None
    except TypeError, ValueError:
        return None


def resolver_origin(attributes: Any, freshness: Any) -> ValueOrigin | None:
    observed = stamp(attributes.get("observed_at"))
    if observed and freshness.mode == "periodic_ttl" and freshness.interval_s:
        try:
            return ValueOrigin(
                kind="measured",
                provider="netflix",
                valid_from=observed,
                valid_until=observed + timedelta(seconds=freshness.interval_s),
            )
        except OverflowError, ValueError:
            return None
    return None


def resolver_frame(frame: dict[str, Any], attrs: Any, adapter: Any, state: Any) -> dict[str, Any]:
    # Preserve only the decision inputs from this single HA event.
    frame.clear()
    frame.update(
        catalog_profile="netflix_title",
        source=checksum(adapter.ha_entity_id),
        reference=checksum([attrs.get("reference_entity"), "apple_tv_title"]),
        state=(state or {}).get("state"),
        poll_error=bool(attrs.get("poll_error")),
    )
    for name in (
        "provider",
        "reference_app",
        "reference_state",
        "playback_state",
        "attribution",
        "title_identity",
        "current_title_quality",
        "title_evidence",
        "title_reason",
        "observed_at",
        "last_successful_poll",
        "netflix_session_started_at",
        "netflix_session_generation",
        "netflix_series_id",
        "media_content_id",
        "media_title",
        "media_series_title",
        "media_season",
        "media_episode",
        "media_content_type",
        "history_date",
        "candidate_decision",
        "session_phase",
        "input_restored",
    ):
        value = attrs.get(name)
        if type(value) in (str, int, bool) and len(str(value)) <= 512:
            frame[name] = value
    frame["event"] = checksum(frame)
    return frame


def identifier(value: Any) -> str | None:
    key = str(value)
    return (
        str(int(key))
        if key.isascii() and key.isdigit() and len(key) <= 32 and int(key) > 0
        else None
    )


def select_title(
    ctx: Any, rule: Any, native: list[FieldValue], resolver: FieldValue
) -> FieldValue | None:
    from .catalog_hierarchy import lookup

    missing = unknown(ReasonCode.INPUT_UNKNOWN, "netflix", ctx.now)
    local = ctx.evidence_observations(native[-1].evidence)
    if len(local) != 1:
        return missing
    player = local[0]
    app = player.catalog_frame or {}
    if app.get("catalog_profile") != "apple_tv_title":
        return missing
    if str(app.get("app_name") or "").strip().lower() != "netflix" and str(
        app.get("app_id") or ""
    ).lower() not in ("com.netflix.netflix", "netflix"):
        return None if app.get("app_id") or app.get("app_name") else missing
    from .catalog_playback import PREFIX, end

    for name, tracker in ctx.state.tables["service_state"].items():
        if name.startswith(PREFIX) and player.binding_id in tracker.get("bindings", ()):
            end(tracker)
    observations = ctx.evidence_observations(resolver.evidence)
    if len(observations) != 1:
        return missing
    observation = observations[0]
    data = observation.catalog_frame or {}
    if data.get("catalog_profile") != "netflix_title" or data.get("reference") != app.get("source"):
        return missing
    if not live_input(player) or not live_input(observation) or app.get("state") != "playing":
        return missing
    if not resolver.usable(ctx.now) or resolver.status != "valid":
        return resolver if resolver.status == "unknown" else missing
    observed = stamp(data.get("observed_at"))
    started = stamp(data.get("netflix_session_started_at"))
    poll = stamp(data.get("last_successful_poll"))
    history = stamp(data.get("history_date"))
    current = ctx.state.tables["service_state"].get("catalog_frame:" + app["source"], {})
    since = stamp(current.get("app_since"))
    generation = data.get("netflix_session_generation")
    content = identifier(data.get("media_content_id"))
    title = data.get("media_title")
    if not (
        data.get("provider") == data.get("reference_app") == "netflix"
        and data.get("reference_state")
        == data.get("playback_state")
        == data.get("state")
        == "playing"
        and data.get("attribution") == "exclusive_profile_correlation"
        and data.get("title_identity") == "observed"
        and data.get("current_title_quality") == "partial_evidence"
        and data.get("title_evidence") in ("accepted", "accepted_on_entry", "bookmark_progress")
        and data.get("session_phase") in (None, "playing")
        and data.get("candidate_decision")
        in (None, "accepted", "accepted_on_entry", "bookmark_progress")
        and not data.get("input_restored")
        and not data.get("poll_error")
        and content
        and identifier(resolver.value) == content
        and isinstance(title, str)
        and title.strip()
        and type(generation) is int
        and generation > 0
        and since
        and started
        and observed
        and poll
        and resolver.valid_until
        and current.get("event") == app.get("event")
        and started <= observed <= poll <= ctx.now < resolver.valid_until
        and since <= observed
        and (not data.get("history_date") or history and history <= poll)
    ):
        reason = missing.reasons[0].model_copy(
            update={
                "detail": "poll_error"
                if data.get("poll_error")
                else str(data.get("title_reason", "unknown"))[:96]
            }
        )
        return missing.model_copy(update={"reasons": (reason,)})
    key = "netflix:item:" + content
    series = identifier(data.get("netflix_series_id"))
    parent = "netflix:series:" + series if series else None
    catalog = definition(ctx.registry, rule.catalog_id, rule.definition_version)
    row_id = identity(str(native[0].value), str(native[1].value), str(native[2].value), key)
    old = ctx.state.tables["catalog_sighting"].get(head_key(catalog) + ":" + row_id, {})
    saved = head(ctx.state, catalog)["entries"].get(row_id, {})
    if saved.get("tombstone"):
        return missing
    if saved:
        parent = saved.get("master_key")
    elif old.get("master_key"):
        parent = old["master_key"]
    if parent:
        master_id = identity(
            str(native[0].value), str(native[1].value), str(native[2].value), parent
        )
        if head(ctx.state, catalog)["entries"].get(master_id, {}).get("tombstone"):
            return missing
    session = checksum([data["source"], data["reference"], started.isoformat(), generation])
    cursor = ctx.node.get("netflix_observation")
    if cursor:
        previous = datetime.fromisoformat(cursor["observed"])
        if (
            started < datetime.fromisoformat(cursor["started"])
            or observed < previous
            or observed == previous
            and (cursor["key"] != key or cursor["session"] != session)
        ):
            return missing
    if ctx.origin == "input" and ctx.event and ctx.event.reference == observation.reference:
        ctx.node["netflix_observation"] = {
            "key": key,
            "session": session,
            "started": started.isoformat(),
            "observed": observed.isoformat(),
        }
    elif not cursor or cursor["key"] != key or cursor["session"] != session or previous != observed:
        return missing
    metadata = {
        k: data[k]
        for k in ("media_season", "media_episode")
        if type(data.get(k)) is int and data[k] >= 0
    }
    for k in ("media_series_title", "media_content_type"):
        if isinstance(data.get(k), str) and 0 < len(data[k]) <= 128:
            metadata[k] = data[k]
    hierarchy = {
        "profile": "netflix",
        "key": key,
        "source": data["source"],
        "observed": observed.isoformat(),
        "master_key": parent,
        "master_display_name": metadata.get("media_series_title") or parent,
        "display_metadata": {"title": title.strip()},
        "catalog_metadata": {
            "app_name": "Netflix",
            "app_id": app.get("app_id") or "netflix",
            **metadata,
        },
    }
    return lookup(ctx, rule, [*native[:3], resolver], key, hierarchy)


def classify(
    ctx: Any,
    result: FieldValue,
    hierarchy: dict[str, Any],
    catalog: str,
    key: str,
    scope: str,
    media: str,
    signal: str,
) -> FieldValue:
    report = checksum(hierarchy)
    previous = ctx.state.tables["catalog_sighting"].get(catalog + ":" + key, {})
    if ctx.origin == "input" and previous.get("report") != report:
        pending = {
            "catalog": catalog,
            "identity": key,
            "scope": scope,
            "media_type": media,
            "signal_type": signal,
            "key": hierarchy["key"],
            "source": hierarchy["source"],
            "observed_at": hierarchy["observed"],
            "display_name": hierarchy["display_metadata"]["title"],
            "hierarchy": hierarchy,
        }
        record_title(ctx.state, pending, report, count=False)
    reason = Reason(
        code=ReasonCode.PARTIAL_EVIDENCE,
        input="netflix",
        since=datetime.fromisoformat(hierarchy["observed"]),
    )
    return result.model_copy(
        update={
            "quality": "degraded",
            "reasons": (*result.reasons, reason),
            **({} if result.configuration.complete else {"status": "unknown", "value": None}),
        }
    )
