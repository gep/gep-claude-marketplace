"""The six rules of the hygiene check, run on plain strings.

This file is scanned by the check too, so an offender is assembled at run time. The provider names are invented.
"""

import pytest

from gated_dev.hygiene.allow_list import AllowList
from gated_dev.hygiene.email_rule import EmailRule
from gated_dev.hygiene.finding import Finding
from gated_dev.hygiene.local_path_rule import LocalPathRule
from gated_dev.hygiene.mcp_server_rule import McpServerRule
from gated_dev.hygiene.provider_rule import ProviderRule
from gated_dev.hygiene.remote_finder import RemoteFinder
from gated_dev.hygiene.text_check import TextCheck
from gated_dev.hygiene.ticket_key_rule import TicketKeyRule
from gated_dev.hygiene.url_rule import UrlRule

ALLOW = AllowList(
    {
        "ticketPrefixes": ["PROJ"],
        "lookAlikes": ["UTF-8"],
        "hosts": ["localhost", "::1", ".example.com", "host"],
        "githubRepositories": ["acme/*", "o/r"],
        "emails": ["author@example.com"],
        "paths": ["/Users/jdoe/*", "/tmp/x"],
        "mcpServers": ["db"],
        "providers": ["acmecloud", "acme cloud platform"],
        "exemptions": [],
    }
)

KEY = "ZETA" + "-12"
WEB = "https://"
HUB = "https://github.com/"
AT = "bob@"


def found(line: str) -> list[tuple[str, str]]:
    return [(finding.rule, finding.text) for finding in TextCheck(ALLOW).findings(line)]


@pytest.mark.parametrize(
    ("line", "text"),
    [
        (f"see {KEY}.", KEY),
        ("git switch feature-" + KEY, KEY),
        ("name_" + KEY, KEY),
        (KEY + "a", KEY),
        ("ZE\u200bTA" + "-12", KEY),
        ("ZETA" + "\u2011" + "12", KEY),
        ("UTF-8" + "0", "UTF-8" + "0"),
    ],
)
def test_a_ticket_key_that_is_not_listed_is_reported(line, text):
    assert found(line) == [("ticket-key", text)]


@pytest.mark.parametrize(
    ("line", "text"),
    [
        (f"see ({WEB}" + "zeta.net/a).", WEB + "zeta.net/a"),
        ("HTTPS://" + "zeta.net", "HTTPS://" + "zeta.net"),
        (WEB + "example.com" + "@zeta.net/", WEB + "example.com" + "@zeta.net/"),
        (WEB + "example.com.zeta.net", WEB + "example.com.zeta.net"),
        (WEB + "notexample.com", WEB + "notexample.com"),
        (WEB + "{tenant}.zeta.net/x", WEB + "{tenant}.zeta.net/x"),
        ("postgres://" + "user:pw" + "@db.zeta.net:5432/app", "postgres://" + "user:pw" + "@db.zeta.net:5432/app"),
        ('"https:' + '\\/\\/zeta.net\\/a"', WEB + "zeta.net/a"),
        ("git@" + "zeta.net:team/app.git", "git@" + "zeta.net:team/app.git"),
        ("http://" + "buildbox:8080/x", "http://" + "buildbox:8080/x"),
        (HUB + "zeta/app", HUB + "zeta/app"),
        (HUB + "o/other", HUB + "o/other"),
        (HUB + "o/r2.git", HUB + "o/r2.git"),
        ("see github.com/" + "zeta/app", "github.com/" + "zeta/app"),
        ("https://api.github.com/" + "repos/zeta/app", "https://api.github.com/" + "repos/zeta/app"),
        ("https://api.github.com/" + "users/zeta", "https://api.github.com/" + "users/zeta"),
        (
            "https://raw.githubusercontent.com/" + "zeta/app/main/x",
            "https://raw.githubusercontent.com/" + "zeta/app/main/x",
        ),
        (HUB + "orgs/zeta", HUB + "orgs/zeta"),
        ("git@github.com:" + "zeta/app.git", "git@github.com:" + "zeta/app.git"),
        ("git@" + "ssh.github.com:443/zeta/app", "git@" + "ssh.github.com:443/zeta/app"),
        ("ssh://git@ssh.github.com:443/" + "zeta/app", "ssh://git@ssh.github.com:443/" + "zeta/app"),
        # A further reference in the same run of characters.
        ("[" + WEB + "example.com/p](" + WEB + "zeta.net/x)", WEB + "zeta.net/x"),
        ("[" + WEB + "example.com](" + WEB + "zeta.net)", WEB + "zeta.net"),
        ("[" + HUB + "o/r](" + HUB + "zeta/app)", HUB + "zeta/app"),
        ("[![b](" + WEB + "example.com/b.svg)](" + WEB + "zeta.net)", WEB + "zeta.net"),
        (WEB + "example.com/p," + WEB + "zeta.net", WEB + "zeta.net"),
        ("http://localhost:8080,http://" + "zeta.net", "http://" + "zeta.net"),
        (WEB + "example.com/?next=" + WEB + "zeta.net", WEB + "zeta.net"),
        (WEB + "example.com/p,github.com/" + "zeta/app", "github.com/" + "zeta/app"),
    ],
)
def test_a_url_that_is_not_allowed_is_reported(line, text):
    assert found(line) == [("url", text)]


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("ask " + AT + "zeta.net", AT + "zeta.net"),
        ("mailto:" + AT + "zeta.net", AT + "zeta.net"),
        (WEB + "example.com/?to=" + AT + "zeta.net", AT + "zeta.net"),
        ("author@example.com" + ".zeta.net", "author@example.com" + ".zeta.net"),
        ("<BOB@" + "ZETA.NET>", "BOB@" + "ZETA.NET"),
        ("bob+ci@" + "zeta.net: hello", "bob+ci@" + "zeta.net"),
    ],
)
def test_an_address_that_is_not_allowed_is_reported(line, text):
    assert found(line) == [("email", text)]


def test_an_address_that_starts_before_a_remote_reference_is_reported():
    line = "bob+ci@" + "zeta.net:42"
    assert [finding.text for finding in EmailRule(ALLOW).findings(line)] == ["bob+ci@" + "zeta.net"]


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("cd /Users/" + "zeta/notes", "/Users/" + "zeta/notes"),
        ("cd /home/" + "zeta/notes.", "/home/" + "zeta/notes"),
        ("file:///home/" + "zeta/a", "/home/" + "zeta/a"),
        ("print('\\n/tmp/" + "zeta')", "/tmp/" + "zeta"),
        ("DIR=/var/" + "zeta", "/var/" + "zeta"),
        ("PATH:/opt/" + "zeta", "/opt/" + "zeta"),
        ("2>/tmp/" + "zeta.log", "/tmp/" + "zeta.log"),
        ("C:" + "\\Users\\zeta\\a", "C:" + "\\Users\\zeta\\a"),
        ("C:" + "\\\\Users\\\\zeta", "C:" + "\\\\Users\\\\zeta"),
        ("/Users/jdoe" + "x/a", "/Users/jdoe" + "x/a"),
        ("/Users/<name>/" + "secret", "/Users/<name>/" + "secret"),
        ("/Users/jdoe/" + "../zeta", "/Users/jdoe/" + "../zeta"),
    ],
)
def test_a_local_path_that_is_not_allowed_is_reported(line, text):
    assert found(line) == [("local-path", text)]


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("call mcp__" + "zeta__run", "mcp__" + "zeta"),
        ("mcp__" + "plugin_zeta_zeta__run", "mcp__" + "plugin_zeta_zeta"),
        ('"allow": ["mcp__' + 'zeta"]', "mcp__" + "zeta"),
        ("MCP__" + "ZETA__RUN", "MCP__" + "ZETA"),
        ("mcp__db" + "_admin__run", "mcp__" + "db_admin"),
        ("mcp__" + "ze\u200bta__run", "mcp__" + "zeta"),
    ],
)
def test_a_server_that_is_not_listed_is_reported(line, text):
    assert found(line) == [("mcp-server", text)]


@pytest.mark.parametrize(
    ("line", "text"),
    [
        ("runs on acmecloud", "acmecloud"),
        ("runs on acme cloud platform", "acme cloud platform"),
        ("ACMECLOUD only", "ACMECLOUD"),
        ("export ACMECLOUD_TOKEN", "ACMECLOUD"),
        ("Acme  Cloud  Platform", "Acme  Cloud  Platform"),
        ("acme-cloud-platform", "acme-cloud-platform"),
        ("ACME_CLOUD_PLATFORM_ID", "ACME_CLOUD_PLATFORM"),
    ],
)
def test_an_excluded_provider_is_reported(line, text):
    assert found(line) == [("provider", text)]


@pytest.mark.parametrize(
    "line",
    [
        "UTF-8 and PROJ-12",
        "https://user:pw@example.com/x",
        "https://user:p@ss@example.com/x",
        "http://[::1]:8080/x and http://[::1]",
        "http://localhost:{port}/x",
        "https://docs.example.com.",
        "~/notes and ~/tmp/x",
        "docs/tickets/PROJ-1/plan.md and apps/web/tmp/x",
        "$HOME/tmp/zeta and ${HOME}/tmp/zeta",
        "<WORKTREE>/tmp/x",
        "2>/dev/null; /usr/bin/env python",
        "under /Users/ and /Users/... and /Users/<name>/ and /home/{user}/$DIR",
        'matcher "mcp__.*" or "mcp__[a-z]+__", tool mcp__<server>__x',
        "mcp__db__execute_sql",
        "https://{host}/x and https://$HOST:8080/x and https://<host>/x",
        "https://github.com/acme/<repo> and https://github.com/<owner>/<repo>",
        "git@github.com:{owner}/{repo}.git",
        "https://github.com/o/{repo}.git and https://github.com/o/r.git",
        "https://github.com/orgs/acme and https://api.github.com/rate_limit",
        "[https://example.com](https://example.com/x)",
        "[https://github.com/o/r](https://github.com/o/r.git) and [github.com/o/r](https://github.com/o/r)",
        "[![b](https://example.com/b.svg)](https://example.com)",
        "https://example.com,https://example.com and http://localhost:8080;http://localhost:8081",
        "uses: actions/checkout@v4",
        "author@example.com",
    ],
)
def test_what_names_nothing_of_the_machine_or_is_listed_is_accepted(line):
    assert found(line) == []


@pytest.mark.parametrize("comment", ["  # noqa", "  <!-- hygiene: ignore -->"])
def test_a_comment_on_the_line_suppresses_nothing(comment):
    assert found(KEY + comment) == [("ticket-key", KEY)]


def test_findings_are_ordered_by_line_and_then_by_rule():
    text = f"acmecloud {KEY}\nfine\n{AT}zeta.net mcp__" + f"zeta {KEY}"
    assert TextCheck(ALLOW).findings(text) == [
        Finding(1, KEY, "ticket-key"),
        Finding(1, "acmecloud", "provider"),
        Finding(3, KEY, "ticket-key"),
        Finding(3, AT + "zeta.net", "email"),
        Finding(3, "mcp__" + "zeta", "mcp-server"),
    ]


@pytest.mark.parametrize(
    ("rule", "line"),
    [
        (TicketKeyRule, KEY),
        (UrlRule, WEB + "zeta.net"),
        (EmailRule, AT + "zeta.net"),
        (LocalPathRule, "/home/" + "zeta"),
        (McpServerRule, "mcp__" + "zeta"),
        (ProviderRule, "acmecloud"),
    ],
)
def test_each_rule_runs_on_a_plain_string(rule, line):
    assert rule(ALLOW).findings("fine\n" + line) == [Finding(2, line, rule.NAME)]


def test_the_text_check_has_the_six_rules():
    assert [rule.NAME for rule in TextCheck.RULES] == [
        "ticket-key",
        "url",
        "email",
        "local-path",
        "mcp-server",
        "provider",
    ]


def test_a_remote_is_split_into_host_owner_and_repository():
    line = "[x](https://user@github.com:443/o/r.git?tab=1) and git@github.com:o/r.git"
    assert [(start, end, ref.host, ref.owner, ref.repository) for start, end, ref in RemoteFinder(line)] == [
        (4, 31, "github.com", "o", "r"),
        (51, 65, "github.com", "o", "r"),
    ]
