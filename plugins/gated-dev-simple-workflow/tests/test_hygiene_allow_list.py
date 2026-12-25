"""The allow-list of the hygiene check and its text helpers.

This file is scanned by the check too, so a value that must be reported is assembled at run time.
"""

import json

import pytest

from gated_dev.hygiene.allow_list import AllowList
from gated_dev.hygiene.allow_list_error import AllowListError
from gated_dev.hygiene.allow_list_file import AllowListFile
from gated_dev.hygiene.finding import Finding
from gated_dev.hygiene.scanned_text import ScannedText
from gated_dev.hygiene.template_text import TemplateText

LISTS = ("ticketPrefixes", "lookAlikes", "hosts", "githubRepositories", "emails", "paths", "mcpServers", "providers")


def data(**values: object) -> dict:
    return {**{key: [] for key in LISTS}, "exemptions": [], **values}


def exemption(**values: object) -> dict:
    return {"file": "docs/a.md", "rule": "provider", "text": "acmecloud", "reason": "names what it excludes", **values}


def test_a_finding_is_one_line_with_file_line_text_and_rule():
    assert Finding(3, "acmecloud", "provider").located("docs/a.md") == "docs/a.md:3: acmecloud [provider]"


def test_lines_are_numbered_from_one_and_split_on_newlines_only():
    text = "one\r\ntwo\u2028still two\x0cstill two\nthree"
    assert [number for number, _ in ScannedText(text).lines()] == [1, 2, 3]
    assert list(ScannedText(text).lines())[2] == (3, "three")


@pytest.mark.parametrize(
    "invisible", ["\u00ad", "\u200b", "\u200f", "\u202a", "\u202e", "\u2060", "\u2064", "\ufeff"]
)
def test_invisible_characters_are_dropped(invisible):
    assert list(ScannedText(f"a{invisible}b").lines()) == [(1, "ab")]


@pytest.mark.parametrize("hyphen", ["\u2010", "\u2011"])
def test_other_hyphens_become_a_hyphen(hyphen):
    assert list(ScannedText(f"a{hyphen}b").lines()) == [(1, "a-b")]


def test_a_json_escaped_slash_becomes_a_slash():
    assert list(ScannedText("a\\/b").lines()) == [(1, "a/b")]


@pytest.mark.parametrize("text", ["{host}", "<name>", "$USER", "${USER}", "...", "…", "*", "**"])
def test_templates(text):
    assert TemplateText(text).matches()


@pytest.mark.parametrize("text", ["", "name", "{a}b", "a<b>", "$", "..", "{a}{b}"])
def test_texts_that_are_no_template(text):
    assert not TemplateText(text).matches()


def test_a_key_is_allowed_by_its_prefix_or_as_a_listed_look_alike():
    allow = AllowList(data(ticketPrefixes=["PROJ"], lookAlikes=["UTF-8"]))
    assert allow.allows_key("PROJ", "PROJ-7")
    assert allow.allows_key("UTF", "UTF-8")
    assert not allow.allows_key("PRO", "PRO" + "-7")
    assert not allow.allows_key("UTF", "UTF-8" + "0")
    assert not allow.allows_key("proj", "proj-7")


def test_a_plain_host_entry_matches_exactly():
    allow = AllowList(data(hosts=["example.com"]))
    assert allow.allows_host("example.com")
    assert allow.allows_host("Example.COM.")
    assert not allow.allows_host("www.example.com")
    assert not allow.allows_host("notexample.com")
    assert not allow.allows_host("example.com.zeta.net")


def test_a_host_entry_with_a_leading_dot_matches_the_domain_and_its_subdomains():
    allow = AllowList(data(hosts=[".example.com"]))
    assert allow.allows_host("example.com")
    assert allow.allows_host("a.b.EXAMPLE.com")
    assert not allow.allows_host("notexample.com")
    assert not allow.allows_host("example.com.zeta.net")


def test_repositories_are_allowed_by_name_or_by_owner():
    allow = AllowList(data(githubRepositories=["acme/*", "o/r"]))
    assert allow.allows_repository("acme", "anything")
    assert allow.allows_repository("O", "R")
    assert allow.allows_repository("o", None)
    assert allow.allows_repository("acme", None)
    assert not allow.allows_repository("o", "r2")
    assert not allow.allows_repository("acme2", "a")
    assert not allow.allows_repository("ac", None)


def test_an_address_matches_exactly_without_regard_to_case():
    allow = AllowList(data(emails=["author@example.com"]))
    assert allow.allows_email("Author@Example.com")
    assert not allow.allows_email("x" + "author@example.com")


def test_a_plain_path_entry_matches_exactly():
    allow = AllowList(data(paths=["/tmp/x"]))
    assert allow.allows_path("/tmp/x")
    assert not allow.allows_path("/tmp/x" + "y")
    assert not allow.allows_path("/tmp/x" + "/y")


@pytest.mark.parametrize("entry", ["/Users/jdoe/*", "C:\\Users\\x\\*"])
def test_a_wildcard_path_entry_matches_the_directory_and_everything_below(entry):
    allow = AllowList(data(paths=[entry]))
    directory, separator = entry[:-2], entry[-2]
    assert allow.allows_path(directory)
    assert allow.allows_path(directory + separator + "a" + separator + "b")
    assert allow.allows_path(directory.replace("\\", "\\\\") + separator + "a")
    assert not allow.allows_path(directory + "2" + separator + "a")


def test_a_path_that_climbs_matches_only_an_exact_entry():
    climbing = "/Users/jdoe/" + "../zeta"
    assert not AllowList(data(paths=["/Users/jdoe/*"])).allows_path(climbing)
    assert AllowList(data(paths=[climbing])).allows_path(climbing)


def test_a_server_matches_exactly_without_regard_to_case():
    allow = AllowList(data(mcpServers=["db"]))
    assert allow.allows_server("DB")
    assert not allow.allows_server("db_admin")
    assert not allow.allows_server("d")


def test_providers_are_the_excluded_names():
    assert AllowList(data(providers=["acmecloud"])).providers == ("acmecloud",)


def test_an_exemption_names_the_file_the_rule_and_the_text():
    allow = AllowList(data(exemptions=[exemption()]))
    finding = Finding(9, "acmecloud", "provider")
    assert allow.exempts("docs/a.md", finding)
    assert not allow.exempts("docs/b.md", finding)
    assert not allow.exempts("docs/a.md", Finding(9, "acmecloud", "url"))
    assert not allow.exempts("docs/a.md", Finding(9, "AcmeCloud", "provider"))


def test_the_list_file_owns_its_provider_names_and_exemption_texts():
    text = "a\\b"
    allow = AllowList(data(providers=["acmecloud"], exemptions=[exemption(text=text)]))
    assert allow.owns(Finding(1, "AcmeCloud", "provider"))
    assert allow.owns(Finding(1, text, "local-path"))
    assert allow.owns(Finding(1, json.dumps(text)[1:-1], "local-path"))
    assert not allow.owns(Finding(1, "acmecloud2", "provider"))
    assert not allow.owns(Finding(1, "A\\B", "local-path"))


@pytest.mark.parametrize(
    "broken",
    [
        ["not a mapping"],
        data(more=[]),
        {key: value for key, value in data().items() if key != "hosts"},
        data(hosts="example.com"),
        data(hosts=[""]),
        data(hosts=[1]),
        data(exemptions={}),
        data(exemptions=["text"]),
        data(exemptions=[{"file": "a", "rule": "b", "text": "c"}]),
        data(exemptions=[exemption(extra="x")]),
        data(exemptions=[exemption(reason="")]),
        data(exemptions=[exemption(line=3)]),
        data(exemptions=[exemption(text=3)]),
    ],
)
def test_invalid_data_raises(broken):
    with pytest.raises(AllowListError):
        AllowList(broken)


def test_the_list_file_is_next_to_the_module():
    path = AllowListFile().path
    assert path.name == "allow_list.json"
    assert path.parent.name == "hygiene"


def test_a_list_file_is_read(tmp_path):
    path = tmp_path / "allow_list.json"
    path.write_text(json.dumps(data(mcpServers=["db"])), encoding="utf-8")
    assert AllowListFile(path).read().allows_server("db")


@pytest.mark.parametrize("content", [None, b"{", b"\xff\xfe", b"[]"])
def test_an_unreadable_list_file_raises(tmp_path, content):
    path = tmp_path / "allow_list.json"
    if content is not None:
        path.write_bytes(content)
    with pytest.raises(AllowListError):
        AllowListFile(path).read()
