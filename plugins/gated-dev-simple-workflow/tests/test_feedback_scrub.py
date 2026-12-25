"""The local scrub: which names of the project and which hygiene findings keep a note from being offered."""

import json
import tempfile
import unicodedata
from collections.abc import Callable
from pathlib import Path

import pytest

from gated_dev.feedback.feedback_error import FeedbackError
from gated_dev.feedback.feedback_issue import FeedbackIssue
from gated_dev.feedback.project_keys import ProjectKeys
from gated_dev.feedback.project_names import ProjectNames
from gated_dev.feedback.scrub_entry import ScrubEntry
from gated_dev.feedback.scrub_hit import ScrubHit
from gated_dev.feedback.text_scrub import TextScrub
from gated_dev.guidance.plugin_note import PluginNote
from gated_dev.hygiene.allow_list_file import AllowListFile
from gated_dev.hygiene.text_check import TextCheck
from gated_dev.launch.ticket_project import TicketProject
from gated_dev.launch_error import LaunchError
from gd_testkit.maint_repo import MaintRepo
from gd_testkit.offenders import Offenders

ALLOW = AllowListFile().read()
CHECK = TextCheck(ALLOW)
OFFENDERS = Offenders(ALLOW).by_rule()

REMOTE = "https://git.example.com/acme/storefront.git"
USER = "jdoe"
HOST = "buildbox.lan"
SLUG = "plan/known-flag"
CLEAN = "A plan step named a flag the tool does not have."
ZERO_WIDTH_SPACE = "\u200b"
JIRA = {"type": "jira", "site": "tracker.example.com"}


def built(tmp: Path) -> MaintRepo:
    """A project with the top-level directories `docs`, `tests` and `billing` and the ticket PROJ-1."""
    repo = MaintRepo(tmp)
    repo.add_ticket("PROJ-1")
    for name in ("tests", "billing"):
        (repo.root / name).mkdir()
        (repo.root / name / "one.txt").write_text("1\n")
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "directories")
    repo.git("remote", "set-url", "origin", REMOTE)
    return repo


@pytest.fixture
def repo(tmp_path) -> MaintRepo:
    """A project of its own, for a test that changes it."""
    return built(tmp_path)


@pytest.fixture(scope="module")
def project(tmp_path_factory) -> MaintRepo:
    """The project the tests share that only read it."""
    return built(tmp_path_factory.mktemp("project"))


def configured(config: dict | None = None) -> dict:
    """The checked settings of a config file that holds `config`."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / TicketProject.CONFIG_PATH
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(config or {}))
        return TicketProject(directory).read_config()


def names(repo: MaintRepo, config: dict | None = None, run: Callable | None = None, **machine: str) -> list[ScrubEntry]:
    settings = configured(config)
    who = {"user": USER, "host": HOST, **machine}
    return ProjectNames(repo.root, repo.root, settings, run or repo.run, who["user"], who["host"]).entries()


def scrub(repo: MaintRepo, config: dict | None = None) -> TextScrub:
    keys = ProjectKeys(repo.root, repo.root, configured(config), ALLOW.look_alikes)
    return TextScrub(names(repo, config), keys, CHECK)


def hits(repo: MaintRepo, text: str, *, slug: str = SLUG, config: dict | None = None) -> list[ScrubHit]:
    """The hits of a note with `text` in its first item."""
    values = {**dict.fromkeys(PluginNote.ITEMS, CLEAN), PluginNote.ITEMS[0]: text}
    return scrub(repo, config).hits(FeedbackIssue(slug, values, "1.2.3").parts())


def found(repo: MaintRepo, text: str, **options) -> list[tuple[str, str]]:
    return [(hit.category, hit.text) for hit in hits(repo, text, **options)]


# --- one test per category and rule -------------------------------------------


def test_a_clean_note_passes(project):
    assert hits(project, CLEAN) == []


@pytest.mark.parametrize(
    ("category", "text"),
    [
        ("repository", "storefront"),
        ("repository", "acme"),
        ("repository", "repo"),
        ("remote", "git.example.com"),
        ("directory", "billing"),
        ("person", "Test Author"),
        ("person", "author@example.com"),
        ("machine", USER),
        ("machine", "buildbox"),
        ("ticket-key", "PROJ-1"),
    ],
)
def test_each_category_blocks_a_note(project, category, text):
    assert hits(project, f"It failed for {text}, twice.") == [ScrubHit(category, text, "What happened")]


def test_the_tracker_site_blocks_a_note(project):
    assert found(project, "See tracker.example.com.", config={"tracker": JIRA}) == [("tracker", "tracker.example.com")]


@pytest.mark.parametrize("rule", list(OFFENDERS))
def test_each_hygiene_rule_blocks_a_note(project, rule):
    assert found(project, f"It failed for {OFFENDERS[rule]} twice.") == [(rule, OFFENDERS[rule])]


def test_a_hygiene_finding_is_also_found_in_full_width_letters(project):
    key = OFFENDERS["ticket-key"]
    wide = "".join(chr(ord(char) + 0xFEE0) for char in key)
    assert unicodedata.normalize("NFKC", wide) == key
    assert found(project, f"See {wide}.") == [("ticket-key", key)]


def test_the_exemptions_of_the_allow_list_do_not_apply(project):
    exempted = next(entry for entry in ALLOW.exemptions if entry["rule"] == "provider")
    assert found(project, f"Uses {exempted['text']}.") == [("provider", exempted["text"])]


def test_a_repeated_name_is_one_hit_per_field(project):
    values = dict.fromkeys(PluginNote.ITEMS, "billing, then billing again")
    found_hits = scrub(project).hits(FeedbackIssue(SLUG, values, "1.2.3").parts())
    assert [hit.field for hit in found_hits] == list(FeedbackIssue.FIELDS[3:])
    assert {(hit.category, hit.text) for hit in found_hits} == {("directory", "billing")}


# --- top-level directories ----------------------------------------------------


@pytest.mark.parametrize("text", ["The docs and the tests differ.", "Docs-only change", "`tests`", "docs, tests"])
def test_a_plugin_word_passes_as_a_word(project, text):
    assert hits(project, text) == []


def test_a_plugin_word_passes_as_the_area(project):
    assert hits(project, CLEAN, slug="docs/known-flag") == []


@pytest.mark.parametrize(
    ("text", "name"),
    [("docs/", "docs"), ("/tests", "tests"), ("apps/docs", "docs"), ("docs\\x", "docs"), ("DOCS/x", "docs"), ("docs\\/x", "docs")],
)
def test_a_plugin_word_is_blocked_as_a_path(project, text, name):
    assert found(project, f"It wrote {text} again.") == [("directory", name)]


def test_the_vocabulary_is_the_areas_and_the_parts_of_the_plugin():
    parts = {"agents", "hooks", "references", "scripts", "skills", "templates", "tests"}
    assert ProjectNames.VOCABULARY == parts | set(PluginNote.AREAS)


def test_a_repository_named_like_a_plugin_word_is_blocked_as_a_word(repo):
    repo.git("remote", "set-url", "origin", "https://git.example.com/acme/docs.git")
    assert found(repo, "The docs differ.") == [("repository", "docs")]


def test_a_directory_with_letters_beyond_ascii_is_read(repo):
    name = "r\u00e9sum\u00e9s"
    (repo.root / name).mkdir()
    (repo.root / name / "one.txt").write_text("1\n")
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "one more")
    assert [category for category, _ in found(repo, f"It read {unicodedata.normalize('NFD', name)}.")] == ["directory"]


# --- spellings ----------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "BILLING",
        "billing-service",
        "old_billing",
        "billing.py",
        "`billing`",
        f"bil{ZERO_WIDTH_SPACE}ling",
        "".join(chr(ord(char) + 0xFEE0) for char in "billing"),
        "first line\nthen billing",
    ],
)
def test_a_name_is_found_in_other_spellings(project, text):
    assert found(project, text) == [("directory", "billing")]


@pytest.mark.parametrize("text", ["billingservice", "rebilling", "billing2"])
def test_a_name_joined_to_letters_or_digits_is_not_found(project, text):
    assert hits(project, text) == []


@pytest.mark.parametrize("between", ["\n", "  ", "\u00a0", "\n  "])
def test_a_name_of_two_words_is_found_over_any_white_space(project, between):
    assert found(project, f"Reported by Test{between}Author.") == [("person", "Test Author")]


@pytest.mark.parametrize("name", ["acme-shop", "acme_shop", "Acme Shop", "acme - shop"])
@pytest.mark.parametrize("text", ["acme-shop", "acme_shop", "Acme Shop", "AcmeShop", "acme\nshop", "acme\u2011shop", "old-acme_shop-2"])
def test_the_words_of_a_name_are_found_with_any_separator_or_none(name, text):
    assert ScrubEntry("repository", name).matches(f"It failed for {text}, twice.")


@pytest.mark.parametrize("text", ["acme-shops", "myacme shop", "acme.shop", "acme/shop", "acme", "the shop of acme"])
def test_the_words_of_a_name_need_their_order_and_whole_words(text):
    assert not ScrubEntry("repository", "acme-shop").matches(f"It failed for {text}, twice.")


def test_a_separator_at_the_edge_of_a_name_is_part_of_it():
    entry = ScrubEntry("directory", "__two-words__")
    assert entry.matches("in __two_words__ only")
    assert not entry.matches("in two words only")


def test_a_path_only_name_of_two_words_needs_the_path_with_any_separator():
    entry = ScrubEntry("directory", "two-words", path_only=True)
    assert entry.matches("in two_words/ only")
    assert entry.matches("in apps/Two Words only")
    assert not entry.matches("in two words only")


@pytest.mark.parametrize("text", ["acme-shop", "acme_shop", "Acme Shop", "AcmeShop"])
def test_an_owner_and_a_repository_are_blocked_in_other_spellings(repo, text):
    repo.git("remote", "set-url", "origin", "https://git.example.com/acme-shop/first_app.git")
    assert found(repo, f"It failed for {text}.") == [("repository", "acme-shop")]
    assert found(repo, "It failed for First App.") == [("repository", "first_app")]


@pytest.mark.parametrize("text", ["test-author", "test_author", "TestAuthor"])
def test_an_author_is_blocked_as_a_handle(project, text):
    assert found(project, f"Reported by {text}.") == [("person", "Test Author")]


def test_an_author_as_a_handle_in_the_pattern_half_of_the_slug(project):
    assert hits(project, CLEAN, slug="plan/test-author-flag") == [ScrubHit("person", "Test Author", "Pattern slug")]


def test_a_name_in_the_pattern_half_of_the_slug(project):
    assert hits(project, CLEAN, slug="plan/billing-flag") == [ScrubHit("directory", "billing", "Pattern slug")]


# --- ticket keys --------------------------------------------------------------


@pytest.mark.parametrize("text", ["proj-12", "PROJ-99", "Proj-1", "PROJ-99-fix", "feature/PROJ-99", "PROJ-99b", "#12", "acme2#12"])
def test_a_key_is_blocked(project, text):
    [(category, _)] = found(project, f"Seen in {text}.")
    assert category == "ticket-key"


def test_a_key_is_named_once_as_the_note_has_it_unless_it_is_known(project):
    assert found(project, "proj-1, PROJ-1, proj-12 and #7") == [
        ("ticket-key", "PROJ-1"),
        ("ticket-key", "proj-12"),
        ("ticket-key", "#7"),
    ]


def test_a_known_key_without_a_number_is_blocked(repo):
    repo.add_ticket("add-csv-export", push=False)
    assert found(repo, "Seen in Add-CSV-Export.") == [("ticket-key", "add-csv-export")]


def test_the_known_keys_of_both_checkouts_count(project, tmp_path):
    top = tmp_path / "session"
    (top / "docs" / "tickets" / "lonely-key").mkdir(parents=True)
    keys = ProjectKeys(project.root, top, configured(), ALLOW.look_alikes)
    assert keys.matches("lonely-key and PROJ-1") == ["PROJ-1", "lonely-key"]


def test_a_project_without_tickets_has_no_known_keys(project, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert ProjectKeys(empty, empty, configured(), ALLOW.look_alikes).matches("PROJ-1") == []


def test_a_ticket_directory_of_digits_only_is_not_a_known_key(repo):
    (repo.root / "docs" / "tickets" / "2").mkdir()
    assert hits(repo, "round 2 of 3", config={"keyPattern": "^[A-Z0-9-]+$"}) == []


@pytest.mark.parametrize("text", ["round 2 of 3", "step-2", "UTF-8", "SHA-256", "utf-8", "#1a2b3c", "# 2"])
def test_a_text_that_only_looks_like_a_key_passes_with_the_default_pattern(project, text):
    assert hits(project, text) == []


def test_a_look_alike_is_no_key_even_with_a_known_key_of_its_prefix(repo):
    known = "UTF" + "-9"
    repo.add_ticket(known, push=False)
    assert found(repo, f"UTF-8 and {known.lower()}") == [("ticket-key", known)]


@pytest.mark.parametrize("text", ["round 2 of 3", "step-2", "UTF-8", "SHA-256", "a SHA-256-sum"])
def test_a_text_that_only_looks_like_a_key_passes_with_the_jira_pattern(project, text):
    assert hits(project, text, config={"tracker": JIRA}) == []


@pytest.mark.parametrize("text", ["AB-7", "AB-7-fix", "fix_AB-7", "SHA-256-AB-7", f"A{ZERO_WIDTH_SPACE}B-7"])
def test_the_pattern_finds_a_key_with_a_prefix_no_ticket_has(project, text):
    assert AllowListFile().read().allows_key("AB", "AB-7")
    assert hits(project, text) == []
    assert found(project, text, config={"tracker": JIRA}) == [("ticket-key", "AB-7")]


def test_an_unreadable_ticket_directory_raises(project, monkeypatch):
    def refuse(path):
        raise PermissionError(13, "Permission denied", str(path))

    settings = configured()
    monkeypatch.setattr(Path, "iterdir", refuse)
    with pytest.raises(FeedbackError, match="Permission denied"):
        ProjectKeys(project.root, project.root, settings, ALLOW.look_alikes)


# --- building the list --------------------------------------------------------


def listed(entries: list[ScrubEntry], category: str) -> set[str]:
    return {entry.text for entry in entries if entry.category == category}


@pytest.mark.parametrize(
    ("url", "remote", "repository"),
    [
        ("https://git.example.com/acme/web.git", {"git.example.com/acme/web", "git.example.com"}, {"web", "acme"}),
        ("https://git.example.com:8443/a/b/web/", {"git.example.com:8443/a/b/web", "git.example.com"}, {"web", "a", "b"}),
        ("git@git.example.com:acme/web.git", {"git.example.com:acme/web", "git.example.com"}, {"web", "acme"}),
        ("ssh://git@git.example.com:22/~jdoe/web", {"git.example.com:22/~jdoe/web", "git.example.com"}, {"web", "jdoe"}),
        ("https://git.example.com/Shop%20Team/web", {"git.example.com/Shop%20Team/web", "git.example.com"}, {"web", "Shop Team"}),
        ("https://github.com/acme/web.git", {"github.com/acme/web"}, {"web", "acme"}),
        ("git@github.com:acme/web.git", {"github.com:acme/web"}, {"web", "acme"}),
        ("../shared/web.git", {"../shared/web"}, {"web"}),
        ("file://" + "/srv/shared/web.git", {"/srv/shared/web"}, {"web"}),
        ("D:/data/x", {"D:/data/x"}, {"x"}),
    ],
)
def test_the_entries_of_a_remote(repo, url, remote, repository):
    repo.git("remote", "set-url", "origin", url)
    entries = names(repo)
    assert listed(entries, "remote") == remote
    assert listed(entries, "repository") == {*repository, "repo"}


def test_every_remote_and_every_address_of_it_counts(repo):
    repo.git("remote", "add", "fork", "https://git.example.com/other/first")
    repo.git("remote", "set-url", "--add", "fork", "https://git.example.com/other/second")
    repo.git("remote", "set-url", "--push", "fork", "https://git.example.com/other/third")
    assert {"storefront", "first", "second", "third"} <= listed(names(repo), "repository")


@pytest.mark.parametrize("userinfo", ["bob:hunter7@", "bob:hun@ter7@", "token7@"])
def test_the_user_information_of_a_remote_is_never_in_an_entry_or_a_hit(repo, userinfo):
    url = "https://" + userinfo + "zeta.dev/acme/web.git"
    repo.git("remote", "set-url", "origin", url)
    texts = [entry.text for entry in names(repo)]
    blocked = found(repo, f"Pushed to {url} again.")
    assert {category for category, _ in blocked} == {"repository", "remote", "url"}
    for part in ("bob", "hun", "ter7", "token7"):
        assert not [text for text in (*texts, *(text for _, text in blocked)) if part in text]


def test_the_persons_are_the_authors_of_all_branches_and_the_configured_user(repo):
    repo.git("checkout", "-q", "-b", "side")
    repo.git("commit", "-q", "--allow-empty", "-m", "side", "--author", "Side Writer <git@example.com>")
    repo.git("checkout", "-q", "main")
    repo.git("config", "user.name", "Config Name")
    repo.git("config", "user.email", "maintenance@users.noreply.github.com")
    assert listed(names(repo), "person") == {
        "Test Author", "author@example.com", "Side Writer", "git@example.com", "Config Name", "maintenance@users.noreply.github.com",
    }  # fmt: skip


def test_no_remote_no_user_config_and_no_tracker_are_not_failures(repo):
    repo.git("remote", "remove", "origin")
    entries = names(repo)
    assert listed(entries, "remote") == listed(entries, "tracker") == set()
    assert listed(entries, "repository") == {"repo"}


def test_an_empty_name_is_no_entry(project):
    assert listed(names(project, user="", host=""), "machine") == set()


@pytest.mark.parametrize("command", ["remote", "get-url", "ls-tree", "log", "config"])
def test_a_failing_git_command_raises(project, command):
    def run(file, argv):
        if command in argv:
            raise LaunchError("git failed: broken")
        return project.run(file, argv)

    with pytest.raises(FeedbackError, match="broken"):
        names(project, run=run)


def test_git_output_that_is_not_utf_8_raises(project):
    def run(file, argv):
        raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")

    with pytest.raises(FeedbackError, match="invalid start byte"):
        names(project, run=run)
