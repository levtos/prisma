"""Mediathek metadata from a single accepted source frame."""

from typing import Any

RESOLVER_KINDS = {
    "movie": "movie",
    "tvshow": "series",
    "music": "music",
    "other": "other",
}
PLAYER_KINDS = {
    "music": "music",
    "music_video": "music_video",
    "radio": "radio",
    "game": "game",
    "trailer": "trailer",
}
# Apps that play nothing but their own kind of video.
YOUTUBE_APPS = (
    "com.google.ios.youtube",
    "com.google.android.youtube.tv",
    "youtube.leanback.v4",
)
# A title may sit under a main title of another kind (#365 points 10 and 16).
KINDS_ABOVE = {
    "music_video": ("music",),
    "trailer": ("movie", "series"),
    "bonus": ("movie", "series"),
}
# What only belongs to a film or series is no sighting of it.
UNCOUNTED_KINDS = ("trailer", "bonus")
NETFLIX_KINDS = {"movie": "movie", "tvshow": "series", "episode": "series"}


def source_metadata(attributes: dict[str, Any], *, netflix: bool = False) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in ("media_season", "media_episode"):
        value = attributes.get(key)
        if type(value) is int and value >= 0:
            result[key] = value
    for key, limit in (("media_series_title", 512), ("media_content_type", 128)):
        value = attributes.get(key)
        if isinstance(value, str) and value.strip():
            result[key] = value.strip()[:limit]
    reported_kind = attributes.get("media_kind")
    kind = RESOLVER_KINDS.get(reported_kind) if isinstance(reported_kind, str) else None
    content = result.get("media_content_type", "")
    if kind is None:
        kind = (NETFLIX_KINDS if netflix else PLAYER_KINDS).get(content)
    if kind is not None:
        result["media_kind"] = kind
    external = attributes.get("tmdb_id")
    if type(external) is int or isinstance(external, str):
        identifier = str(external)
        if (
            kind in ("movie", "series")
            and len(identifier) <= 32
            and identifier.isascii()
            and identifier.isdigit()
            and int(identifier) > 0
        ):
            result.update(tmdb_id=str(int(identifier)), tmdb_kind=kind)
    return result


def observed_metadata(previous: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """Keep established metadata through partial reports for the same title."""
    result = {**previous, **current}
    if result.get("tmdb_kind") != result.get("media_kind"):
        result.pop("tmdb_id", None)
        result.pop("tmdb_kind", None)
    return result


def series_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in metadata.items()
        if key in {"app_id", "app_name", "media_series_title"}
        or key == "media_kind"
        and value == "series"
    }


def kind_fits(child: str, parent: str) -> bool:
    return "unknown" in (child, parent) or child == parent or parent in KINDS_ABOVE.get(child, ())


def evident_kind(row: dict[str, Any]) -> str | None:
    """What the report itself shows when no source named a kind (#365 points 6 and 15)."""
    if row.get("signal_type") != "title":
        return None
    metadata = row.get("catalog_metadata") or {}
    if metadata.get("live_tv"):
        return "live_tv"
    if metadata.get("app_id") in YOUTUBE_APPS:
        return "youtube_video"
    episode = all(metadata.get(key) is not None for key in ("media_season", "media_episode"))
    return "series" if episode or metadata.get("media_series_title") else None


def app_view(row: dict[str, Any], kind: str) -> dict[str, Any]:
    """The app column: a person's choice, the reported app, or the music path."""
    if chosen := row.get("app_override"):
        identifier, name = chosen["app_id"], chosen["app_name"]
    elif (metadata := row.get("catalog_metadata") or {}).get("app_id"):
        identifier, name = metadata["app_id"], metadata.get("app_name") or ""
    elif row.get("signal_type") == "title" and kind in ("music", "radio"):
        identifier, name = (
            ("airplay", "AirPlay")
            if row.get("played_via") == "airplay"
            else ("music_assistant", "Music Assistant")
        )
    else:
        return {}
    return {"shown_app_id": identifier, "shown_app_name": name}


def numbered(row: dict[str, Any]) -> dict[str, Any]:
    """Season and episode as a person corrected them, else as reported."""
    chosen = {
        target: row[source]
        for source, target in (
            ("season_override", "media_season"),
            ("episode_override", "media_episode"),
        )
        if row.get(source) is not None
    }
    if not chosen:
        return {}
    return {"catalog_metadata": {**(row.get("catalog_metadata") or {}), **chosen}}


def media_view(row: dict[str, Any], parent: dict[str, Any]) -> dict[str, Any]:
    for candidate, origin in ((row, "explicit"), (parent, "inherited")):
        if kind := candidate.get("media_kind_override"):
            return {"media_kind": kind, "media_kind_origin": origin}
    for candidate, origin in (
        (row, "source"),
        (parent, "inherited"),
    ):
        if kind := (candidate.get("catalog_metadata") or {}).get("media_kind"):
            return {"media_kind": kind, "media_kind_origin": origin}
    kind = evident_kind(row) or (
        PLAYER_KINDS.get(row.get("media_type", "")) if row.get("signal_type") == "title" else None
    )
    return {
        "media_kind": kind or "unknown",
        "media_kind_origin": "source" if kind else "unknown",
    }
