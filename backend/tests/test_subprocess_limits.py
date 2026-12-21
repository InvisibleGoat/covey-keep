"""The suite's subprocess limits are for what hangs, never for what is slow
(CK-107, widened at CK-108; the code root's first Gotcha).

Six runs of a child Python — four in `test_billing.py`, two in
`test_worker.py` — were limited to 60 s, and each failed a full run on a
stalled machine with nothing hung. CK-107 gave each of those files one name
for its limit, `SUBPROCESS_LIMIT`, at 300 s. The eighth doc audit found four
more files with a number of their own (`test_cover_images.py` and
`test_covers.py` at 60 s, `test_destruction.py` and `test_member_places.py`
at 180 s), and CK-108 put them on the same name. This pin reads EVERY test
file now, so a fifth cannot arrive unseen.
Read from the syntax tree, so no comment or string can pass for either."""

import ast
from pathlib import Path

TESTS = Path(__file__).resolve().parent

# The one limit left as it was, on purpose: `test_worker.py`'s boot of
# `python -m app.worker --once`, at 120 s, which no run has been reported
# failing. Listed so a change to it is seen here.
OTHER_LIMITS = {"test_worker.py": [120]}

# Every file that starts a child process, and how many runs pass the name.
RUNS = {
    "test_billing.py": 4,
    "test_cover_images.py": 1,
    "test_covers.py": 1,
    "test_destruction.py": 1,
    "test_member_places.py": 1,
    # CK-113.1: the two scripts that read the settings, run with a malformed
    # endpoint, each stopping there, in one loop.
    "test_r2_endpoint.py": 1,
    # CK-114: the restore script loaded with the worker's seven alone, in a child.
    "test_restore_from_backup.py": 1,
    "test_worker.py": 2,
}


def _subprocess_calls(tree: ast.AST) -> list[ast.Call]:
    """Every `subprocess.<anything>(…)` call in a file."""
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "subprocess"
    ]


def _limits() -> dict[str, tuple[list, list[ast.expr], int]]:
    """For each test file that starts a child process: its module-level
    `SUBPROCESS_LIMIT` values, the `timeout` each call passes, and how many
    calls it makes."""
    found = {}
    for path in sorted(TESTS.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        calls = _subprocess_calls(tree)
        if not calls:
            continue
        constants = [
            node.value.value
            for node in tree.body
            if isinstance(node, ast.Assign)
            and [getattr(t, "id", None) for t in node.targets] == ["SUBPROCESS_LIMIT"]
            and isinstance(node.value, ast.Constant)
        ]
        timeouts = [keyword.value for call in calls for keyword in call.keywords if keyword.arg == "timeout"]
        found[path.name] = (constants, timeouts, len(calls))
    return found


def test_every_file_that_starts_a_child_process_is_the_one_we_know():
    assert set(_limits()) == set(RUNS)


def test_every_subprocess_limit_is_the_one_named_constant_at_300_seconds():
    for name, (constants, timeouts, calls) in _limits().items():
        assert constants == [300], name
        # Every call has a limit: one that waits forever is what hangs.
        assert len(timeouts) == calls, name
        named = [value for value in timeouts if isinstance(value, ast.Name)]
        assert len(named) == RUNS[name], name
        assert all(value.id == "SUBPROCESS_LIMIT" for value in named), name
        others = [value.value for value in timeouts if not isinstance(value, ast.Name)]
        assert others == OTHER_LIMITS.get(name, []), name
