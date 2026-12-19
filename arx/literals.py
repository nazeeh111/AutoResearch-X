"""Locate replaceable numeric/string literals in Python without importing a project."""

import ast

from .common import check, encode, number


def locations(text, fields):
    try:
        tree = ast.parse(text)
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("invalid Python input") from exc
    targets = {}
    stores = [
        n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
    ]
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            lhs, value = stmt.targets[0], stmt.value
        elif isinstance(stmt, ast.AnnAssign):
            lhs, value = stmt.target, stmt.value
        else:
            continue
        if not isinstance(lhs, ast.Name) or lhs.id not in fields:
            continue
        check(stores.count(lhs.id) == 1 and value is not None, "ambiguous assignment")
        check(
            isinstance(value, ast.Constant)
            or (
                isinstance(value, ast.UnaryOp)
                and isinstance(value.op, (ast.USub, ast.UAdd))
                and isinstance(value.operand, ast.Constant)
            ),
            "only scalar constants may change",
        )
        check(value.lineno == value.end_lineno, "multi-line literal")
        scalar = ast.literal_eval(value)
        check(number(scalar) or type(scalar) in (bool, str), "non-scalar")
        targets[lhs.id] = (scalar, value.lineno - 1, value.col_offset, value.end_col_offset)
    check(targets.keys() == fields.keys(), "declare each editable Python literal exactly once")
    return targets


def literals(text, fields):
    return {k: t[0] for k, t in locations(text, fields).items()}


def replace(text, fields, recipe):
    # CPython AST offsets are UTF-8 byte offsets, even with non-ASCII comments.
    spans = locations(text, fields)
    lines = text.encode().splitlines(keepends=True)
    edits = [
        (line, start, end, repr(recipe[k]).encode())
        for k, (v, line, start, end) in spans.items()
        if encode(v) != encode(recipe[k])
    ]
    for line, start, end, value in sorted(edits, reverse=True):
        lines[line] = lines[line][:start] + value + lines[line][end:]
    result = b"".join(lines).decode()
    check(
        encode(literals(result, fields)) == encode(recipe), "literal substitution changed meaning"
    )
    return result
