"""Warm base process. Confines itself, loads one library profile, forks one child per order.

Started as a plain script with an empty environment. It never sees tool text or
household data: the order travels through the child's own pipe after the fork.
"""

import ast
import gc
import importlib
import json
import os
import resource
import socket
import sys
import types
from typing import Any, NoReturn

if __package__ in (None, ""):
    _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, _root)
    from prisma_worker import kernel, wire

    sys.path.remove(_root)
else:
    from . import kernel, wire

# A helpful early answer for the author. The protection itself is the kernel boundary.
STANDARD_LIBRARY = frozenset(
    {
        "__future__", "abc", "array", "base64", "binascii", "bisect", "calendar", "cmath",
        "collections", "copy", "csv", "dataclasses", "datetime", "decimal", "difflib", "enum",
        "fractions", "functools", "hashlib", "heapq", "io", "itertools", "json", "math",
        "numbers", "operator", "re", "statistics", "string", "struct", "textwrap", "tomllib",
        "typing", "unicodedata", "zlib", "zoneinfo",
    }
)  # fmt: skip
# Extension modules cannot be mapped after the lock, so every permitted one loads here.
PRELOAD = tuple(sorted(STANDARD_LIBRARY - {"__future__"}))


def _limit(name: int, value: int) -> None:
    _, hard = resource.getrlimit(name)
    if hard != resource.RLIM_INFINITY:
        value = min(value, hard)
    resource.setrlimit(name, (value, value))
    if resource.getrlimit(name) != (value, value):
        raise OSError("limit_not_applied")


def plain_numba() -> None:
    """Stand in for numba: the lock forbids generated machine code, so run plain Python.

    A profile that names ``numba`` gets the decorated functions unchanged. The real package
    is not installed; libraries that only like to use it take their own Python path.
    """
    import numpy

    def keep(function: Any = None, *_: Any, **__: Any) -> Any:
        if not callable(function):
            return keep
        function.py_func, function.recompile = function, lambda: None
        return function

    def vectorize(signatures: Any = None, **_: Any) -> Any:
        return numpy.vectorize(signatures) if callable(signatures) else numpy.vectorize

    module: Any = types.ModuleType("numba")
    module.jit = module.njit = keep
    module.vectorize, module.prange = vectorize, range
    module.float64 = lambda *_: None
    sys.modules["numba"] = module


def _failure(code: str, **details: str) -> dict[str, Any]:
    return {"failure": code, **details}


def _place(error: BaseException) -> dict[str, str]:
    """Class, line in the tool and failing code position. Never the text of the error."""
    found = {"type": type(error).__name__[:64]}
    trace = error.__traceback__
    while trace:
        name = trace.tb_frame.f_code.co_filename
        found["where"] = f"{os.path.basename(name)[:64]}:{trace.tb_lineno}"
        if name == "tool":
            found["line"] = str(trace.tb_lineno)
        trace = trace.tb_next
    return found


def calculate(order: dict[str, Any]) -> dict[str, Any]:
    """Syntax check, imports and calculation share the same lock and the same limits."""
    try:
        tree = ast.parse(order["source"], filename="tool")
        code = compile(tree, "tool", "exec")
    except (SyntaxError, ValueError, RecursionError) as error:
        line = getattr(error, "lineno", None)
        return _failure("invalid_source", **({"line": str(line)} if line else {}))
    allowed = STANDARD_LIBRARY | set(order["modules"])
    for node in ast.walk(tree):
        names = (
            [alias.name for alias in node.names]
            if isinstance(node, ast.Import)
            else [node.module or ""]
            if isinstance(node, ast.ImportFrom)
            else []
        )
        for name in names:
            if name.partition(".")[0] not in allowed:
                return _failure("import_not_allowed", line=str(node.lineno))  # type: ignore[attr-defined]
    space: dict[str, Any] = {"__name__": "prisma_tool"}
    try:
        exec(code, space)  # The purpose of this locked, disposable process
        result = space[order["entry"]](order["call"])
        if not isinstance(result, dict):
            return _failure("invalid_result")
        # Encode here so that an unusable value is reported instead of a broken frame.
        try:
            wire.encode({"result": result}, wire.REPLY_LIMIT)
        except wire.WireError:
            return _failure("output")
        except TypeError, ValueError:  # for example a number type of NumPy
            return _failure("invalid_result")
        return {"result": result}
    except MemoryError:
        space.clear()
        return _failure("memory")
    except BaseException as error:  # SystemExit must not skip the answer
        # Texts of errors may contain household values and stay inside.
        return _failure("raised", **_place(error))


def _child(job: int, reply: int, limits: dict[str, Any]) -> NoReturn:
    code = 70
    try:
        os.setsid()
        os.dup2(job, 0)
        os.dup2(reply, 1)
        os.closerange(3, 256)
        sys.stdin = sys.stdout = sys.stderr = None
        if wire.receive(0, 64) != {"go": True}:
            os._exit(code)
        for name, value in limits["rlimits"].items():
            _limit(getattr(resource, name), value)
        # Same start for every calculation, whatever the base did while warming up.
        sys.modules["random"].seed(0)
        if "numpy.random" in sys.modules:
            sys.modules["numpy.random"].seed(0)
        kernel.private_process()
        if limits["landlock"]:
            kernel.landlock(limits["landlock"], limits["paths"])
        if limits["seccomp"]:
            kernel.seccomp(kernel.child_program(paths=bool(limits["landlock"])))
        wire.send(1, {"armed": True}, 64)
        answer = calculate(wire.receive(0, wire.ORDER_LIMIT))
        code = 71
        wire.send(1, answer, wire.REPLY_LIMIT + 64)
        code = 0
    finally:
        os._exit(code)


def _serve(control: socket.socket) -> None:
    while True:
        message, handles, _, _ = socket.recv_fds(control, 65536, 2)
        if not message:
            return
        job, reply = handles
        pid = os.fork()
        if not pid:
            _child(job, reply, json.loads(message))
        os.close(job)
        os.close(reply)
        control.send(json.dumps({"pid": pid}).encode())
        _, status, usage = os.wait4(pid, 0)
        control.send(
            json.dumps(
                {
                    "status": os.waitstatus_to_exitcode(status),
                    "cpu": usage.ru_utime + usage.ru_stime,
                    "peak": usage.ru_maxrss * 1024,
                }
            ).encode()
        )


def main() -> None:
    control = socket.socket(fileno=int(sys.argv[1]))
    setup = json.loads(sys.argv[2])
    kernel.no_new_privileges()
    for name, value in setup["rlimits"].items():
        _limit(getattr(resource, name), value)
    # The guard answers only after this process sits in its own bounded group.
    if control.recv(16) != b"go":
        return
    stage, name = "lock", ""
    try:
        if setup["landlock"]:
            kernel.landlock(setup["landlock"], setup["paths"])
        if setup["seccomp"]:
            kernel.seccomp(kernel.base_program())
        stage = "import"
        sys.path[:] = setup["search"]
        for name in (*PRELOAD, "random", *setup["modules"]):
            if name == "numba":
                plain_numba()
            else:
                importlib.import_module(name)
        if parallel := sys.modules.get("sklearn.utils.parallel"):
            # Finds its native libraries through /proc, which no child can read.
            parallel._get_threadpool_controller()
    except Exception as error:  # any library may fail in any way
        control.send(json.dumps({"failed": stage, "module": name, **_place(error)}).encode())
        return
    gc.collect()
    gc.freeze()
    control.send(b'{"ready":true}')
    _serve(control)


if __name__ == "__main__":
    main()
