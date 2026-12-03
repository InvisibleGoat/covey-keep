"""The suite's subprocess limits are for what hangs, never for what is slow
(CK-107; the code root's first Gotcha).

Six runs of a child Python — four in `test_billing.py`, two in
`test_worker.py` — were limited to 60 s, and each failed a full run on a
stalled machine with nothing hung. Each file now names its limit once,
`SUBPROCESS_LIMIT`, at 300 s, and those six pass that name.
Read from the syntax tree, so no comment or string can pass for either."""

import ast
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent


# The one limit the phase left as it was: `test_worker.py`'s boot of
# `python -m app.worker --once`, at 120 s, which the kickoff did not name and
# no run has been reported failing. Listed so a change to it is seen here.
OTHER_LIMITS = {"test_billing.py": [], "test_worker.py": [120]}


@pytest.mark.parametrize("name, runs", [("test_billing.py", 4), ("test_worker.py", 2)])
def test_every_subprocess_limit_is_the_one_named_constant_at_300_seconds(name, runs):
    tree = ast.parse((TESTS / name).read_text(encoding="utf-8"))
    constants = [
        node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and [getattr(t, "id", None) for t in node.targets] == ["SUBPROCESS_LIMIT"]
        and isinstance(node.value, ast.Constant)
    ]
    assert constants == [300]
    timeouts = [
        keyword.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        for keyword in node.keywords
        if keyword.arg == "timeout"
    ]
    named = [value for value in timeouts if isinstance(value, ast.Name)]
    assert len(named) == runs
    assert all(value.id == "SUBPROCESS_LIMIT" for value in named)
    others = [value.value for value in timeouts if not isinstance(value, ast.Name)]
    assert others == OTHER_LIMITS[name]
