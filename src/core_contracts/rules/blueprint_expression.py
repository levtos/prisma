"""Small expression grammar. No host expression compiler or attribute access."""

import json
import math
import operator
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from fractions import Fraction
from typing import Any

from ..model import utc

_TOKEN = re.compile(
    r'[a-z][a-z0-9_]{0,63}\b|(?:0|[1-9]\d*)(?:\.\d+)?|<=|>=|==|!=|[-+*/(),<>]|"(?:[^"\\]|\\.)*"'
)
_PRECEDENCE = {
    "or": 1,
    "and": 2,
    "<": 3,
    "<=": 3,
    ">": 3,
    ">=": 3,
    "==": 3,
    "!=": 3,
    "in": 3,
    "+": 4,
    "-": 4,
    "*": 5,
    "/": 5,
}
_FUNCTIONS = {
    "elapsed": 2,
    "interpolate_time": 3,
    "floor": 1,
    "round": 2,
    "contains": 2,
    "concat": 2,
    "select": 3,
    "lookup": 2,
    # Records, lists and values that may be missing.
    "field": 2,
    "item": 2,
    "count": 1,
    "has": 2,
    "moment": 1,
    "known": 1,
    "either": 2,
    # A moment some seconds later, and a piece of a text such as the month of a date.
    "later": 2,
    "part": 3,
    "lower": 1,
}

# Only for ``binary64`` calculations: the processor's own numbers and mathematics.
NATIVE: dict[str, tuple[int, Callable[..., Any]]] = {
    "exp": (1, math.exp),
    "ln": (1, math.log),
    "sin": (1, math.sin),
    "cos": (1, math.cos),
    "radians": (1, math.radians),
    "mod": (2, operator.mod),
    "min": (2, min),
    "max": (2, max),
    # Python adds floats with a correction term; ``a + b + c`` can differ in the last digit.
    "sum": (3, lambda *values: sum(values)),
}
_BINARY64: dict[str, Callable[..., Any]] = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "==": operator.eq,
    "!=": operator.ne,
    "neg": operator.neg,
    "not": operator.not_,
    "round": lambda value, digits: round(value, int(digits)),
    **{name: function for name, (_, function) in NATIVE.items()},
}

type Tree = tuple[Any, ...]


def parse(text: str, native: bool = False) -> Tree:
    if type(text) is not str or len(text) > 2048:
        raise ValueError("expression_size")
    parts: list[str] = []
    pos = 0
    while pos < len(text):
        if text[pos].isspace():
            pos += 1
            continue
        token = _TOKEN.match(text, pos)
        if not token or len(parts) >= 128:
            raise ValueError("expression_token")
        parts.append(token[0])
        pos = token.end()
    parts.append("")
    at = 0

    def take() -> str:
        nonlocal at
        if at >= len(parts) - 1:
            raise ValueError("expression_end")
        at += 1
        return parts[at - 1]

    def read(low: int = 1, depth: int = 0) -> Tree:
        if depth > 32:
            raise ValueError("expression_depth")
        word = take()
        node: Tree
        if word in ("not", "-"):
            node = ("neg" if word == "-" else word, read(6, depth + 1))
        elif word == "(":
            node = read(1, depth + 1)
            if take() != ")":
                raise ValueError("expression_group")
        elif word[0].isdigit():
            if len(word) > 24:
                raise ValueError("literal_size")
            node = ("literal", Fraction(word))
        elif word.startswith('"') or word in ("true", "false"):
            node = ("literal", json.loads(word))
        elif word[0].isalpha() and word not in ("and", "or", "in", "null"):
            if parts[at] == "(":
                take()
                count = _FUNCTIONS.get(word) or (NATIVE[word][0] if word in NATIVE else 0)
                if not count or (native and word not in _BINARY64 and word != "select"):
                    raise ValueError("operation_unknown")
                if not native and word in NATIVE:
                    raise ValueError("operation_unknown")
                args = [read(1, depth + 1)]
                while parts[at] == ",":
                    take()
                    args.append(read(1, depth + 1))
                if take() != ")" or len(args) != count:
                    raise ValueError("argument_count")
                node = (word, *args)
            else:
                node = ("ref", word)
        else:
            raise ValueError("expression_atom")
        compared = False
        while (level := _PRECEDENCE.get(parts[at], 0)) >= low:
            if level == 3 and compared:
                raise ValueError("comparison_chain")
            compared = level == 3
            node = (take(), node, read(level + 1, depth + 1))
        return node

    result = read()
    if parts[at]:
        raise ValueError("expression_trailing")
    return result


def refs(node: Tree) -> set[str]:
    if node[0] == "ref":
        return {node[1]}
    if node[0] == "literal":
        return set()
    return {ref for child in node[1:] for ref in refs(child)}


def lacking(node: Tree, values: dict[str, Any]) -> bool:
    """No result without a missing value. ``known`` and ``either`` cope with a gap."""
    if node[0] == "ref":
        return values[node[1]] is None
    if node[0] in ("known", "literal"):
        return False
    if node[0] == "either":  # the substitute counts only when the first value is missing
        return lacking(node[1], values) and lacking(node[2], values)
    return any(lacking(child, values) for child in node[1:])


def inner(value: Any) -> Any:
    """A value taken out of a record counts like every other value of an expression."""
    return Fraction(str(value)) if type(value) in (int, float) else value


def run(node: Tree, values: dict[str, Any]) -> Any:
    op = node[0]
    if op == "ref":
        return values[node[1]]
    if op == "literal":
        return node[1]
    # Asking whether something is there must not fail because it is missing.
    spare = op in ("known", "either")
    args: list[Any] = [None if spare and lacking(n, values) else run(n, values) for n in node[1:]]
    a: Any = args[0]
    b: Any = args[1] if len(args) > 1 else None
    if op in ("and", "or", "not", "select"):
        if type(a) is not bool or (op in ("and", "or") and type(b) is not bool):
            raise ValueError("boolean_required")
        if op == "select":
            return b if a else args[2]
        if op == "not":
            return not a
        return (a and b) if op == "and" else (a or b)
    if op == "<":
        return a < b
    if op == "<=":
        return a <= b
    if op == ">":
        return a > b
    if op == ">=":
        return a >= b
    if op == "==":
        return a == b
    if op == "!=":
        return a != b
    if op == "in":
        return a in b
    if op == "contains":
        return b in a
    if op == "lookup":
        return a[b]
    if op == "known":
        return a is not None
    if op == "either":
        return b if a is None else a
    if op in ("field", "has"):
        if not isinstance(a, dict) or not isinstance(b, str):
            raise ValueError("record_required")
        return inner(a.get(b)) if op == "field" else a.get(b) is not None
    if op in ("item", "count"):
        if not isinstance(a, list):
            raise ValueError("list_required")
        if op == "count":
            return Fraction(len(a))
        # Counted from one, as people do. Beyond the end there is nothing.
        if type(b) is not Fraction or b.denominator != 1 or b < 1:
            raise ValueError("position_required")
        return inner(a[int(b) - 1]) if b <= len(a) else None
    if op == "moment":
        if not isinstance(a, str):
            raise ValueError("instant_required")
        return utc(datetime.fromisoformat(a))
    if op == "later":
        if not isinstance(a, datetime) or not isinstance(b, Fraction):
            raise ValueError("instant_required")
        return a + timedelta(microseconds=round(b * 1_000_000))
    if op == "lower":
        if not isinstance(a, str):
            raise ValueError("text_required")
        return a.casefold()
    if op == "part":
        # Counted from one like ``item``. Beyond the end there is nothing left.
        if not isinstance(a, str) or any(
            type(n) is not Fraction or n.denominator != 1 or n < 1 for n in args[1:]
        ):
            raise ValueError("position_required")
        return a[int(b) - 1 : int(b) - 1 + int(args[2])]
    if op == "concat" and isinstance(a, str) and isinstance(b, str) and len(a) + len(b) <= 4096:
        return a + b
    if op in ("elapsed", "interpolate_time"):
        if not isinstance(a, datetime) or not isinstance(b, datetime):
            raise ValueError("instant_required")
        span = (b - a) // timedelta(microseconds=1)
        if op == "elapsed":
            return Fraction(span)
        if not isinstance(args[2], Fraction):
            raise ValueError("fraction_required")
        return a + timedelta(microseconds=math.ceil(span * args[2]))
    if not all(isinstance(arg, Fraction) for arg in args):
        raise ValueError("number_required")
    result: Fraction
    if op == "neg":
        result = -a
    elif op == "floor":
        result = Fraction(math.floor(a))
    elif op == "round" and 0 <= b <= 12 and int(b) == b:
        result = round(a, int(b))
    elif op == "+":
        result = a + b
    elif op == "-":
        result = a - b
    elif op == "*":
        result = a * b
    elif op == "/":
        result = a / b
    else:
        raise ValueError("invalid_arguments")
    if max(result.numerator.bit_length(), result.denominator.bit_length()) > 256:
        raise ValueError("numeric_limit")
    return result


def run_binary64(node: Tree, values: dict[str, Any]) -> Any:
    """The same steps in the same order as program code, so the last digit agrees too."""
    op = node[0]
    if op == "ref":
        return values[node[1]]
    if op == "literal":
        return float(node[1]) if isinstance(node[1], Fraction) else node[1]
    args = [run_binary64(child, values) for child in node[1:]]
    if op in ("and", "or", "not", "select"):
        if type(args[0]) is not bool or (op in ("and", "or") and type(args[1]) is not bool):
            raise ValueError("boolean_required")
        if op == "select":
            return args[1] if args[0] else args[2]
        if op != "not":
            return (args[0] and args[1]) if op == "and" else (args[0] or args[1])
    if op not in _BINARY64:
        raise ValueError("operation_unknown")
    return _BINARY64[op](*args)


def ordered(dependencies: dict[str, set[str]], names: set[str]) -> list[str]:
    """Dependency order of named steps. ``names`` grows by every resolved step."""
    waiting = dict(dependencies)
    result: list[str] = []
    while waiting:
        ready = sorted(key for key, needed in waiting.items() if needed <= names)
        if not ready:
            raise ValueError("cycle_or_unknown_name")
        for key in ready:
            del waiting[key]
            names.add(key)
            result.append(key)
    return result


def unit_of(tree: Tree, units: dict[str, str | None]) -> str | None:
    """Unit of an expression. Adding or comparing different units is an error."""
    if tree[0] == "ref":
        return units.get(tree[1])
    if tree[0] == "literal":
        return None
    args = [unit_of(child, units) for child in tree[1:]]
    if len(set(args) - {None}) > 1 and tree[0] in _SAME_UNIT:
        raise ValueError("unit_mismatch")
    return args[0] if tree[0] in ("+", "-", "neg", "round", "floor") else None


_SAME_UNIT = frozenset({"+", "-", "<", "<=", ">", ">=", "==", "!=", "select"})
