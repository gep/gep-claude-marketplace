"""The default target: the GitHub repository of the marketplace the plugin was installed from."""

import json
from pathlib import Path

import pytest

from gated_dev.feedback.feedback_unavailable import FeedbackUnavailable
from gated_dev.feedback.marketplace_source import MarketplaceSource

PLUGIN = "gated-dev-simple-workflow"
GITHUB = {"source": "github", "repo": "acme/web"}


class ClaudeRecords:
    """A Claude Code directory with an installed plugin and the records of its marketplaces."""

    def __init__(self, tmp: Path) -> None:
        self.directory = tmp / "claude"
        self.cache = self.directory / "plugins" / "cache" / "market" / PLUGIN
        self.root = self.cache / "1.1.0"
        self.write(self.root / ".claude-plugin" / "plugin.json", {"name": PLUGIN})
        self.installed({f"{PLUGIN}@market": [self.install("1.1.0")]})
        self.known({"market": {"source": GITHUB}})

    def install(self, version: str, cache: Path | None = None) -> dict:
        return {"scope": "user", "installPath": str((cache or self.cache) / version), "version": version}

    def installed(self, plugins: object) -> None:
        self.write(self.directory / "plugins" / "installed_plugins.json", {"version": 2, "plugins": plugins})

    def known(self, marketplaces: object) -> None:
        self.write(self.directory / "plugins" / "known_marketplaces.json", marketplaces)

    def write(self, file: Path, data: object) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(data) if not isinstance(data, str) else data, encoding="utf-8")

    def repo(self, env: dict | None = None, root: Path | None = None) -> str:
        return MarketplaceSource(root or self.root, {"CLAUDE_CONFIG_DIR": str(self.directory)} if env is None else env).repo()


@pytest.fixture
def records(tmp_path) -> ClaudeRecords:
    return ClaudeRecords(tmp_path)


def unavailable(records: ClaudeRecords, **options) -> str:
    with pytest.raises(FeedbackUnavailable) as raised:
        records.repo(**options)
    message = str(raised.value)
    assert "pluginFeedback.repo" in message
    assert "\n" not in message
    return message


def test_the_repository_of_a_github_source(records):
    assert records.repo() == "acme/web"


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/acme/web.git",
        "https://github.com/acme/web",
        "https://github.com/acme/web/",
        "git@github.com:acme/web.git",
        "git@github.com:acme/web",
        "ssh://git@github.com/acme/web.git",
    ],
)
def test_the_repository_of_a_git_source_on_github(records, url):
    records.known({"market": {"source": {"source": "git", "url": url}}})
    assert records.repo() == "acme/web"


@pytest.mark.parametrize("name", ["web_", "web.", "web-"])
def test_a_name_that_ends_in_punctuation_is_kept_whole(records, name):
    records.known({"market": {"source": {"source": "git", "url": f"https://github.com/acme/{name}"}}})
    assert records.repo() == f"acme/{name}"


@pytest.mark.parametrize(
    "source",
    [
        {"source": "git", "url": "https://git.example.com/acme/web.git"},
        {"source": "git", "url": "git@example.com:acme/web.git"},
        {"source": "git", "url": "https://github.com.example.com/acme/web"},
        {"source": "git", "url": "https://github.com/acme"},
        {"source": "git", "url": None},
        {"source": "git"},
        {"source": "directory", "path": "marketplace"},
        {"source": "github", "repo": "web"},
        {"source": "github", "repo": "acme/web/issues"},
        {"source": "github", "repo": "acme/.."},
        {"source": "github", "repo": 5},
        {"repo": "acme/web"},
        "acme/web",
        None,
    ],
)
def test_a_source_that_is_not_a_github_repository(records, source):
    records.known({"market": {"source": source}})
    assert "not a GitHub repository" in unavailable(records)


def test_a_marketplace_that_is_not_recorded(records):
    records.known({"other": {"source": GITHUB}})
    unavailable(records)


def test_an_install_of_another_version_in_the_same_directory_counts(records):
    records.installed({f"{PLUGIN}@market": [records.install("1.0.0")]})
    assert records.repo() == "acme/web"


def test_two_installs_of_one_marketplace_count_once(records):
    records.installed({f"{PLUGIN}@market": [records.install("1.0.0"), records.install("1.1.0")]})
    assert records.repo() == "acme/web"


def test_a_single_install_object_counts(records):
    records.installed({f"{PLUGIN}@market": records.install("1.1.0")})
    assert records.repo() == "acme/web"


def test_a_plugin_root_reached_through_a_link_counts(records, tmp_path):
    link = tmp_path / "link"
    link.symlink_to(records.directory)
    assert records.repo(root=link / records.root.relative_to(records.directory)) == "acme/web"


@pytest.mark.parametrize(
    "plugins",
    [
        {},
        [],
        None,
        {"other-plugin@market": [{"installPath": "relative/path"}]},
        {f"{PLUGIN}@market": []},
        {f"{PLUGIN}@market": [{"version": "1.1.0"}, {"installPath": ""}, {"installPath": 5}, None]},
        {PLUGIN: [{"installPath": "relative/path"}]},
    ],
)
def test_no_install_of_this_plugin(records, plugins):
    records.installed(plugins)
    assert "no marketplace" in unavailable(records)


def test_an_install_of_another_plugin_or_in_another_directory_does_not_count(records, tmp_path):
    records.installed({f"{PLUGIN}-other@market": [records.install("1.1.0")], f"{PLUGIN}@market": [records.install("1.1.0", tmp_path / "elsewhere")]})
    assert "no marketplace" in unavailable(records)


def test_two_marketplaces_for_this_directory(records):
    records.installed({f"{PLUGIN}@market": [records.install("1.1.0")], f"{PLUGIN}@other": [records.install("1.0.0")]})
    records.known({"market": {"source": GITHUB}, "other": {"source": GITHUB}})
    assert "more than one marketplace" in unavailable(records)


@pytest.mark.parametrize("name", ["installed_plugins.json", "known_marketplaces.json"])
@pytest.mark.parametrize("content", [None, "{not json", "[]", b"\xff"])
def test_a_record_that_cannot_be_read(records, name, content):
    file = records.directory / "plugins" / name
    if content is None:
        file.unlink()
    elif isinstance(content, bytes):
        file.write_bytes(content)
    else:
        file.write_text(content)
    assert name in unavailable(records)


def test_a_plugin_without_its_manifest(records):
    (records.root / ".claude-plugin" / "plugin.json").unlink()
    assert "plugin.json" in unavailable(records)


def test_without_claude_config_dir_the_directory_is_dot_claude_in_the_home(records, tmp_path):
    records.directory.rename(tmp_path / ".claude")
    records.directory = tmp_path / ".claude"
    records.cache = records.directory / "plugins" / "cache" / "market" / PLUGIN
    records.root = records.cache / "1.1.0"
    records.installed({f"{PLUGIN}@market": [records.install("1.1.0")]})
    for env in ({"HOME": str(tmp_path)}, {"HOME": str(tmp_path), "CLAUDE_CONFIG_DIR": ""}):
        assert records.repo(env=env) == "acme/web"
