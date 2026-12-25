"""Expected request failures, shared without importing their owners."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .validation import ValidationIssue


# Only these literal exception messages may leave their exception boundary.
_DIAGNOSTIC_CODES = frozenset(
    {
        "database_address_refused",
        "shared_state_row_requires_detach",
        "work_chunk_too_large",
        "work_commit_invalid",
        "work_frame_too_large",
        "work_plan_identity_invalid",
        "work_read_only",
        "work_response_invalid",
        "work_route_invalid",
    }
)


def diagnostic_code(error: BaseException, *, location: bool = False) -> str:
    if (
        len(error.args) == 1
        and isinstance(error.args[0], str)
        and error.args[0] in _DIAGNOSTIC_CODES
    ):
        return error.args[0]
    name = type(error).__name__
    trace = error.__traceback__
    if location and trace is not None:
        while trace.tb_next is not None:
            trace = trace.tb_next
        # Code metadata only. Exception text and frame locals may contain values.
        module = trace.tb_frame.f_globals.get("__name__", "").rsplit(".", 1)[-1]
        function = trace.tb_frame.f_code.co_name
        if module.isidentifier() and function.isidentifier():
            return f"{name}@{module}.{function}"
    return name


class LoadProtected(ValueError):
    def __init__(self) -> None:
        super().__init__("load_protected")


class AuthoringError(ValueError):
    """A safe, structured conflict (never include document contents in logs)."""

    def __init__(self, code: str, **details: Any) -> None:
        super().__init__(code)
        self.code = code
        self.details = details


class RegistryValidationError(ValueError):
    def __init__(self, issues: list[ValidationIssue]) -> None:
        self.issues = issues
        super().__init__(issues[0].message)


# Fixed sentences of the database driver. Its other messages can quote a value.
_INTERFACE_TEXTS = (
    "another operation is in progress",
    "another operation is cancelling",
    "connection is closed",
    "connection has been released back to the pool",
    "connection was closed in the middle of operation",
    "pool is closed",
    "pool is closing",
)


def interface_text(error: BaseException) -> str | None:
    """What a driver error says, only from the known list; ``unlisted`` for everything else."""
    if not any(base.__name__ == "InterfaceError" for base in type(error).__mro__):
        return None
    message = str(error)
    return next((text for text in _INTERFACE_TEXTS if text in message), "unlisted")


def failure_details(error: BaseException) -> dict[str, str]:
    """The log fields of a failure: its kind and, for the driver, which known sentence it was."""
    text = interface_text(error)
    return {"error_type": type(error).__name__, **({"error_text": text} if text else {})}
