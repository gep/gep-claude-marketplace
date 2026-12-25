"""The second plugin's copy of the hygiene check equals the one of this plugin.

Each plugin's tests run on their own, so `destructive-guard` imports nothing from here and holds the same
rule classes and test helpers. Only the import prefixes differ.
"""

from pathlib import Path

import pytest

from gd_testkit.tracked_files import TrackedFiles

PLUGIN = Path(__file__).resolve().parents[1]
ROOT = PLUGIN.parents[1]
OTHER = ROOT / "plugins" / "destructive-guard"
HELPERS = ("tracked_files.py", "tree_check.py", "offenders.py")
PREFIXES = (("gated_dev.hygiene", "dg_testkit.hygiene"), ("gd_testkit", "dg_testkit"))


def normalised(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    for old, new in PREFIXES:
        text = text.replace(old, new)
    return text


@pytest.mark.skipif(not OTHER.is_dir(), reason="destructive-guard is not checked out")
def test_the_copy_of_the_other_plugin_has_the_same_files_with_the_same_content():
    rules = PLUGIN / "scripts" / "gated_dev" / "hygiene"
    copies = OTHER / "tests" / "dg_testkit" / "hygiene"
    names = sorted(path.name for path in rules.glob("*.py"))
    assert names
    assert sorted(path.name for path in copies.glob("*.py")) == names
    pairs = [(rules / name, copies / name) for name in names]
    pairs += [(PLUGIN / "tests" / "gd_testkit" / name, OTHER / "tests" / "dg_testkit" / name) for name in HELPERS]
    for original, copy in pairs:
        assert normalised(copy) == normalised(original), copy.relative_to(ROOT).as_posix()


def test_every_plugin_has_its_own_hygiene_test():
    plugins = TrackedFiles(ROOT).plugins()
    assert plugins
    assert [name for name in plugins if not (ROOT / "plugins" / name / "tests" / "test_hygiene.py").is_file()] == []
