"""Explicit administrative route admissions. Machine endpoints stay local."""

import re

READ_ROUTES = {
    "GET": frozenset(
        {
            "catalogs",
            "catalogs/entries",
            "catalogs/revision",
            "catalogs/care",
            "catalogs/care/queue",
            "catalogs/care/detail",
            "catalogs/care/inspect",
            "catalogs/care/export",
            "catalogs/classes/rollback",
            "catalogs/classes/outputs",
            "diagnostics/problems",
            "registry/adopted",
            "registry/revisions",
            "title-sync/mapping",
            "title-sync/page",
            "title-sync/diff",
            "title-sync/requests",
        }
    ),
    "POST": frozenset(
        {
            "portable/export",
            "portable/preview",
            "registry/batch/preview",
            "title-import/preview",
            "title-sync/preview",
            "catalogs/classes/migration",
            "catalogs/preview",
            "catalogs/care/preview",
            "catalogs/scope/preview",
            "catalogs/cleanup/preview",
            "registry/freshness",
            "registry/freshness/proposals",
            "registry/validate",
            "history/retention/preview",
        }
    ),
}

# These are separate from the read-only worker set because their lifecycle
# includes an artifact change or a truth commit.
PLAN_ROUTES = frozenset(
    {
        "portable/stage",
        "title-import/stage",
        "title-sync/apply",
        "title-sync/cancel",
        "catalogs/entries",
        "catalogs/care/write",
        "catalogs/scope/apply",
        "catalogs/cleanup/apply",
        "catalogs/classes/rollback",
        "history/retention/run",
    }
)
HISTORY_KIND = "contracts|observations|transitions|episodes|deadlines|commands|gaps|diagnostics|revisions|activations"
_HISTORY_QUERY = re.compile(r"history/query/(?:" + HISTORY_KIND + r")")
HISTORY_WINDOWS = frozenset({"history/rollups", "history/changes", "history/events"})
_DRAFT_PREVIEW = re.compile(r"registry/drafts/[^/]+/(?P<action>validate|activation-preview)")
_DRAFT_ACTIVATE = re.compile(r"registry/drafts/[^/]+/activate")
_JOB_PATH = re.compile(r"work/jobs/[0-9A-Fa-f-]{36}(?P<result>/result)?")


def job_route(method: str, path: str) -> bool:
    if path == "work/jobs":
        return method == "GET"
    match = _JOB_PATH.fullmatch(path)
    return match is not None and (method == "GET" or method == "DELETE" and not match["result"])


WRITE_PLANS = {
    ("POST", "registry/batch/save"): "activation_prepared",
    ("POST", "portable/stage"): "portable_stage_prepared",
    ("POST", "title-import/stage"): "portable_stage_prepared",
    ("POST", "history/retention/run"): "retention_run_prepared",
    ("POST", "catalogs/entries"): "catalog_write_prepared",
    ("POST", "catalogs/care/write"): "catalog_write_prepared",
    ("POST", "catalogs/cleanup/apply"): "catalog_cleanup_prepared",
    ("POST", "catalogs/scope/apply"): "catalog_scope_prepared",
    ("POST", "title-sync/apply"): "title_sync_apply_prepared",
    ("POST", "catalogs/classes/rollback"): "catalog_class_rollback_prepared",
}


def write_operation(method: str, path: str) -> str | None:
    if method == "POST" and _DRAFT_ACTIVATE.fullmatch(path):
        return "activation_prepared"
    return WRITE_PLANS.get((method, path))


def work_route(method: str, path: str) -> bool:
    return read_route(method, path) or write_operation(method, path) is not None


def read_route(method: str, path: str) -> bool:
    return read_operation(method, path) is not None


def read_operation(method: str, path: str) -> str | None:
    """Return the route name without user-supplied path parameters."""
    if path in READ_ROUTES.get(method, ()):
        return path
    if method == "GET":
        if path in HISTORY_WINDOWS or _HISTORY_QUERY.fullmatch(path):
            return path
        # The clean-ups run beside the writer; only the main process knows how far they are.
        if path != "history/storage" and re.fullmatch(r"history/[^/]+", path):
            return "history/{id}"
        if re.fullmatch(r"registry/revisions/[^/]+", path):
            return "registry/revisions/{id}"
    if method == "POST" and (match := _DRAFT_PREVIEW.fullmatch(path)):
        return "registry/drafts/{id}/" + match["action"]
    return None


def is_long(method: str, path: str) -> bool:
    return method == "POST" and not (path == "registry/validate" or _DRAFT_PREVIEW.fullmatch(path))
