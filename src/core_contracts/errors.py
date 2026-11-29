"""Expected request failures, shared without importing their owners."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .validation import ValidationIssue


# Only these literal exception messages may leave their exception boundary.
_DIAGNOSTIC_CODES = frozenset(
    {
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
