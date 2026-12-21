"""A fake `uv` for the bootstrap tests: installs a FakePython instead of downloading CPython."""

import json
import os
import stat

from .fake_bin import FakeBin
from .fake_python import FakePython
from .pythons import Pythons


class FakeUv:
    """Writes `uv` into a FakeBin directory; each call appends its argv as one JSON line to `uv-calls.jsonl`.

    The global `--no-config` is ignored. Handled, the way the bootstrap uses them:
    - `python install ... --install-dir D ... 3.14`: `D/cpython-3.14.0-fake/bin/python3.14` (a FakePython `new`
      wrapper), the link `D/cpython-3.14-fake -> D/cpython-3.14.0-fake` and `D/.lock`;
    - `python find ...`: prints `$UV_PYTHON_INSTALL_DIR/cpython-3.14-fake/bin/python3.14` (exit 2 when it is not there);
    - `venv ... --python P D`: `D/bin/python -> P` (absolute) and `D/pyvenv.cfg`; without `--allow-existing` it fails
      when `D` is not empty, as uv does.
    `install` and `venv` also print a line on stdout, so a test sees whether the caller keeps uv's stdout apart.
    `FAKE_UV_FAIL=install|venv` makes that command exit 1 after it has written part of its output.
    """

    _STUB = """#!{python} -I
import json, os, sys
calls = {calls!r}
wrapper = {wrapper!r}
with open(calls, "a") as handle:
    handle.write(json.dumps(sys.argv[1:]) + "\\n")
args = [a for a in sys.argv[1:] if a != "--no-config"]
fail = os.environ.get("FAKE_UV_FAIL", "")


def value(flag):
    return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else None


def die(message, code):
    sys.stderr.write("error: " + message + "\\n")
    sys.exit(code)


if args[:2] == ["python", "install"]:
    root = value("--install-dir")
    if root is None or args[-1] != "3.14":
        die("fake uv: python install needs --install-dir D ... 3.14", 2)
    full = os.path.join(root, "cpython-3.14.0-fake")
    os.makedirs(os.path.join(full, "bin"), exist_ok=True)
    if fail == "install":
        die("Failed to download cpython-3.14.0 (fake)", 1)
    exe = os.path.join(full, "bin", "python3.14")
    with open(exe, "w") as handle:
        handle.write(wrapper)
    os.chmod(exe, 0o755)
    link = os.path.join(root, "cpython-3.14-fake")
    if not os.path.lexists(link):
        os.symlink(full, link)
    open(os.path.join(root, ".lock"), "w").close()
    print("Installed Python 3.14.0 (fake)")
elif args[:2] == ["python", "find"]:
    base = os.environ.get("UV_PYTHON_INSTALL_DIR", "")
    exe = os.path.join(base, "cpython-3.14-fake", "bin", "python3.14")
    if not base or not os.path.exists(exe):
        die("No interpreter found for Python 3.14 in managed installations", 2)
    print(exe)
elif args[:1] == ["venv"]:
    python = value("--python")
    target = args[-1]
    if python is None or target.startswith("-"):
        die("fake uv: venv needs --python P D", 2)
    if os.path.isdir(target) and os.listdir(target) and "--allow-existing" not in args:
        die("Failed to create virtual environment: " + target + " is not empty", 2)
    os.makedirs(os.path.join(target, "bin"), exist_ok=True)
    if fail == "venv":
        die("Failed to create virtual environment (fake)", 1)
    link = os.path.join(target, "bin", "python")
    if os.path.lexists(link):
        os.remove(link)
    os.symlink(os.path.abspath(python), link)
    with open(os.path.join(target, "pyvenv.cfg"), "w") as handle:
        handle.write("home = " + os.path.dirname(os.path.abspath(python)) + "\\nversion_info = 3.14.0\\n")
    print("Creating virtual environment at: " + target)
else:
    die("fake uv: unhandled command " + " ".join(args), 2)
"""

    def __init__(self, fake: FakeBin, python: FakePython):
        self._calls = fake.path.parent / "uv-calls.jsonl"
        self.path = fake.path / "uv"
        self.path.write_text(
            FakeUv._STUB.format(
                python=Pythons.require_new_python(os.environ),
                calls=str(self._calls),
                wrapper=python.text("new"),
            )
        )
        self.path.chmod(self.path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def calls(self) -> list[list[str]]:
        """The argv of every call, in order."""
        if not self._calls.exists():
            return []
        return [json.loads(line) for line in self._calls.read_text().splitlines() if line]

    def call(self, *command: str) -> list[str]:
        """The argv of the one call whose arguments, `--no-config` left out, start with `command`."""
        found = [argv for argv in self.calls() if [a for a in argv if a != "--no-config"][: len(command)] == list(command)]
        if len(found) != 1:
            raise AssertionError(f"expected one uv {' '.join(command)} call, got {found}")
        return found[0]
