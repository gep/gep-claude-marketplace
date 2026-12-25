# PF-4 plan: allow-list hygiene test

Short names: `GD` = `plugins/gated-dev-simple-workflow`, `DG` = `plugins/destructive-guard`. Run every command from `<WORKTREE>`.

Conventions for every step: Python as classes with instance methods, one class per file named after it, constants as class attributes, standard library only, a docstring on each module. No version field changes.

The regular expressions and lists below come from a prototype run over the whole tree (both scopes scan in under 3 seconds). With the lists of Steps 3 and 5 it reported no finding.

**This file is scanned too.** The new check reads every tracked file, stage files and test sources included. So neither a test source nor `dev-report.md` may hold an offender literally: tests build offenders at run time (`"ZETA" + "-12"`), and a report names an offender by `file:line`. New files must be staged with `git add` before the tree tests see them.

## Mode

keep

## Steps

### Step 1: Allow-list and text helpers

New package `GD/scripts/gated_dev/hygiene/`, shipped so that the later feedback step can use it. Nothing in it reads git, and only `AllowListFile` reads a file. Imports are absolute (`from gated_dev.hygiene.finding import Finding`), as in the sibling packages. Docstrings and messages name no plugin, because Step 5 copies the files.

- `Finding` (frozen dataclass): `line: int`, `text: str`, `rule: str`; `located(file: str) -> str` returns `<file>:<line>: <text> [<rule>]`.
- `ScannedText(text)`: `lines() -> Iterator[tuple[int, str]]`, numbered from 1 and split on `\n` only, so numbers agree with editors. Each line is normalised before matching: drop invisible characters (`[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]`), turn U+2010 and U+2011 into `-`, turn the JSON-escaped slash (backslash, slash) into `/`.
- `TemplateText(text)`: `PATTERN = r"(?:\{[^{}]*\}|\$\{?\w+\}?|<[^<>]*>|\.\.\.|…|\*+)"`; `matches() -> bool` is a full match (`{host}`, `<name>`, `$USER`, `...`).
- `AllowListError(ValueError)`.
- `AllowList(data: Mapping)`: validates and answers questions. Keys, all required, all lists: `ticketPrefixes`, `lookAlikes`, `hosts`, `githubRepositories`, `emails`, `paths`, `mcpServers`, `providers`, `exemptions`. An unknown or missing key, a value that is not a list of non-empty strings, or an exemption without exactly the non-empty strings `file`, `rule`, `text`, `reason` raises `AllowListError`.
  - `allows_key(prefix, key)`: prefix listed, or the whole key (`UTF-8`) in `lookAlikes`. Case-sensitive.
  - `allows_host(host)`: without regard to case or a trailing dot. A plain entry matches exactly; an entry that starts with `.` matches the domain itself and its subdomains.
  - `allows_repository(owner, repository)`: without regard to case. Entries are `owner/repo` or `owner/*`. With `repository=None` the owner must occur in some entry.
  - `allows_email(address)`: exact, without regard to case.
  - `allows_path(path)`: double backslashes become single ones first. A plain entry matches exactly; an entry that ends in `/*` or `\*` matches the directory and everything below it. A path with a `..` segment matches only an exact entry.
  - `allows_server(server)`: exact, without regard to case.
  - `providers`: the excluded names, the only deny-list in the file.
  - `exempts(file, finding)`: an exemption with the same file, rule and text (exact).
  - `owns(finding)`: for the list file only. True when the text equals a provider name (any case) or an exemption's `text`, either as it is or as JSON writes it (`json.dumps(text)[1:-1]`).
- `AllowListFile(path: Path | None = None)`: the default is `allow_list.json` next to the module; `path` attribute; `read() -> AllowList`; unreadable or invalid JSON raises `AllowListError`.

Write the tests first: each `allows_*` method with a hit and a near miss (a host that only ends with the same letters as an entry, an allowed host as a prefix of another domain, a repository name that extends an allowed one, a home directory that extends an allowed one), each kind of invalid data, line numbers, each normalisation.

Files: `GD/scripts/gated_dev/hygiene/{__init__,finding,scanned_text,template_text,allow_list_error,allow_list,allow_list_file}.py`, `GD/tests/test_hygiene_allow_list.py`

Check: `uv run pytest GD/tests/test_hygiene_allow_list.py GD/tests/test_one_class_per_file.py` passes; `uv run ruff check .` is clean.

### Step 2: The six rules

- `HygieneRule` (base): class attribute `NAME`; `__init__(allow: AllowList)`; `matches(line: str) -> Iterator[str]` is implemented by each rule and yields the texts that are not allowed; `findings(text: str) -> list[Finding]` runs it over `ScannedText`.
- `TicketKeyRule` (`ticket-key`): `(?<![A-Za-z0-9])([A-Z][A-Z0-9]*)-[0-9]+(?![0-9])`.
- `RemoteReference(text)`: parses one match of `RemoteFinder`; `text` (trailing `.,;:!?)*_` stripped, and `]` and `}` as well when the text holds no `{`), `host` (`None` when empty or a template), `owner`, `repository` (each `None` when absent or a template).
  - Authority: up to the first `/`, `?` or `#`; the host follows the **last** `@`; the port and IPv6 brackets are removed. A template inside a longer host does not make the host a template.
  - `GITHUB_HOSTS`: `github.com`, `www.github.com`, `ssh.github.com`, `api.github.com`, `raw.githubusercontent.com`, `codeload.github.com`, `gist.github.com`. They are code constants, not list entries. Path rules: `ssh.` skips a leading numeric port segment; `api.` looks only at `repos/<owner>/<repo>`, `orgs/<owner>` and `users/<owner>`; the others skip a leading `orgs` or `users` and then hold only an owner. Strip a trailing `.git` before the segments are compared with a template.
- `RemoteFinder(line)`: yields `(start, authority_end, RemoteReference)`. It returns at once when the line holds none of `://`, `@`, `github` (without this the pattern is slow on `uv.lock`). Three alternatives, case-insensitive:
  - with a scheme: `(?<![A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]*://[^\s"'`<>|\\]+`
  - SSH remote: `(?<![\w.@/-])[\w.-]+@[\w.-]+:(?!//)[^\s"'`<>|\\]+`
  - GitHub without a scheme: `(?<![\w./@-])(?:[a-z-]+\.)?github(?:usercontent)?\.com/[^\s"'`<>|\\]+`
- `UrlRule` (`url`): no host → nothing; a GitHub host → the owner and repository must be allowed (no owner → nothing); any other host → `allows_host`.
- `EmailRule` (`email`): `[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}`, skipping a match that starts inside the authority of a remote reference. An address in a URL's path or query is still read.
- `LocalPathRule` (`local-path`), two alternatives, where `T` is `TemplateText.PATTERN`:
  - `(?:(?<=file://)|(?<=\\[nrt])|(?<![\w.~/$})\]*-]))/(?:Users|home|root|private|var|tmp|opt|Volumes|mnt)/(?:T|[^\s"'`()<>{}\[\],;:|\\])+`
  - a drive: `(?<![A-Za-z0-9])[A-Za-z]:(?:\\{1,2}|/(?!/))[^\s"'`()<>|,;:]+`

  Strip trailing dots. A root alone (`/Users/`) and a path whose segments after the root are all templates (`/Users/<name>/`) are not findings.
- `McpServerRule` (`mcp-server`): `mcp__([A-Za-z0-9-](?:_?[A-Za-z0-9-])*)`, case-insensitive. It also catches a server name without a tool part, which is valid in permission rules.
- `ProviderRule` (`provider`): each name of `providers` as a case-insensitive substring; a space in a name matches `[\s_-]*`.
- `TextCheck(allow)`: `RULES` (the six classes); `findings(text) -> list[Finding]` of all rules, ordered by line and then by rule order.

Not read by the check, and passed without a finding. State it in the docstring of `TextCheck`: file names; binary files; lower-case ticket keys (branch names); hosts without a scheme other than GitHub's; `//host` references; addresses without a top-level domain; paths under roots that are not listed; Windows network shares; bare product names; text that another encoding hides (percent or character escapes).

Tests (written first, offenders assembled at run time, on plain strings and with a small `AllowList` built in the test). Rejected, one parameter each:

- `ticket-key`: a plain key; inside a branch name after `feature-`; after an underscore; followed by a letter; with a zero-width space inside; with a non-breaking hyphen; a look-alike with one more digit.
- `url`: an unknown host; upper-case scheme; an allowed host as userinfo before `@`; an allowed host as a prefix of another domain; an unknown host that ends with the letters of an allowed one; a template as a subdomain; a database scheme; JSON-escaped slashes; an SSH remote; a single-label host; for GitHub an unknown owner, a known owner with an unknown repository, and the forms without scheme, API, raw content, `orgs/`, SSH and SSH over port 443.
- `email`: plain; `mailto:`; in a URL query; an allowed address as a prefix of a longer domain; upper case in angle brackets; with a `+` tag and followed by a colon.
- `local-path`: a home directory on each of the two systems; `file://`; after a backslash-n escape; after `=`, `:` and `>`; a drive with single and with double backslashes; a name that extends an allowed one; a template user followed by a literal directory; `..` below an allowed directory.
- `mcp-server`: plain; with underscores; without a tool; upper case; an allowed name with a suffix; with a zero-width space.
- `provider`: each name; upper case; as part of an environment variable name; the two-word name with two spaces, a hyphen and an underscore.

Accepted (criterion 7): the look-alikes; a URL with userinfo and an allowed host, also with an `@` in the password; `~/...`; repo-relative paths, `$HOME/tmp/x`, `<WORKTREE>/tmp/x`; `/dev/null`, `/usr/bin/env`; `/Users/` alone; `mcp__.*`, `mcp__[a-z]+__`, `mcp__<server>__x`; a templated host or repository; `actions/checkout@v4`. One test shows that a comment such as `noqa` or `hygiene: ignore` on the line does not suppress a finding (criterion 8).

Files: `GD/scripts/gated_dev/hygiene/{hygiene_rule,ticket_key_rule,remote_reference,remote_finder,url_rule,email_rule,local_path_rule,mcp_server_rule,provider_rule,text_check}.py`, `GD/tests/test_hygiene_rules.py`

Check: `uv run pytest GD/tests/test_hygiene_rules.py GD/tests/test_one_class_per_file.py` passes; `uv run ruff check .` is clean.

### Step 3: List and tree test of `gated-dev-simple-workflow`

Test helpers in `gd_testkit`:

- `TrackedFiles(root: Path)`: `all() -> list[str]` from `git -C <root> ls-files -z`, with every `GIT_*` variable removed from the environment; a git failure raises (never a skip, so CI cannot pass without a scan). `in_plugin(name)` returns the files below `plugins/<name>/`; `repo_level()` the files that are in no plugin directory (a file directly in `plugins/` counts here); `plugins() -> list[str]` the directory names. `text(file) -> str | None`: a symbolic link gives its target; a missing file, a directory or a file with a NUL byte gives `None`; otherwise UTF-8 with `errors="replace"`, so a badly encoded text file is still read.
- `TreeCheck(root: Path, allow_file: AllowListFile)`: `lines_of(file, text) -> list[str]` gives the located findings of one file, without those `exempts` covers, and, for the list file itself, without those `owns` covers; `lines(files) -> list[str]` runs it over all of them.
- `Offenders(allow)`: builds one offender per rule at run time; `by_rule() -> dict[str, str]`, in rule order. The provider offender is `allow.providers[0]`.

`allow_list.json` for this plugin and the repo-level files:

- `ticketPrefixes`: `PROJ`, `GH`, `WF`, `AD`, `PF`, `A`, `AB`, `ABC`, `B`, `C`, `EXP`, `K`, `KEY`, `N`, `OLD`, `RUN`, `S`, `T`, `XPROJ`
- `lookAlikes`: `UTF-8`, `ISO-8601`, `SHA-256`, `LICENSE-2` (a licence URL), `Z0-9` (a character class)
- `hosts`: `localhost`, `127.0.0.1`, `::1`, `.example.com`, `.example.net`, `.example`, `.test`, `.invalid`, `host`, `x`, `claude.ai`, `code.claude.com`, `docs.astral.sh`, `files.pythonhosted.org`, `pypi.org`, `www.apache.org`
- `githubRepositories`: `gep/gep-claude-marketplace`, `leanprover/elan`, `acme/*`, `a/b`, `o/r`, `other/web`
- `emails`: `author@example.com`, `git@example.com`, `git@github.com`, `maintenance@users.noreply.github.com`, `noreply@anthropic.com`
- `paths`: `/Users/jdoe/*`, `/Users/someone/*`, `/Users/tester/*`, `/opt/tool/bin/run`, `/tmp/scratch/*`, `/tmp/wt`, `/tmp/x`, `/var/tmp/z`, `/var/x/y`, `C:\x`, `C:\Users\jdoe\*`, `C:\Users\x\*`, `D:/data/x`
- `mcpServers`: `chat`, `db`, `tracker`, `x`
- `providers`: the three names in the second bullet of CLAUDE.md "Public repo hygiene", lower case, and the spelled-out two-word form of the cloud provider
- `exemptions`, each with a short `reason`. The texts are what the check prints for these places once the rest of the list is in:
  - `CLAUDE.md`, `provider`: three texts (the binding rule names what it excludes)
  - `docs/tickets/AD-2/dev-report.md` and `docs/tickets/AD-2/plan.md`, `provider`: two texts each (a recorded search pattern)
  - `docs/tickets/AD-2/notes/retro-dry-run.md`, `local-path`: one text (line 80, a shortened path in a quote)
  - `GD/tests/test_no_named_mcp.py`, `mcp-server`: one text (line 20, the forbidden prefix)
  - `GD/tests/test_github_flow_set.py`, `url`: seven texts (lines 125, 154 and 171, malformed and aliased remotes as test data)

  In the file write the full repo-relative path, not `GD`.

Nothing in the current tree needs rewording. If the check prints something this list does not explain, look at it first: fix a real leak, and extend a list only for a placeholder or a public name.

`test_hygiene.py`:

- the tree test over `in_plugin("gated-dev-simple-workflow")`, which first asserts that more than 100 files were found, and on findings calls `pytest.fail("\n".join(lines), pytrace=False)`, so that pytest prints every line without truncation (criterion 4);
- the fixture (criterion 3): a text with one offender per rule on known lines gives exactly six lines, compared in full;
- two files with offenders give the lines of both in one run;
- criterion 5: for the plugin's `README.md` and `.claude-plugin/plugin.json`, the current text plus one line with an unknown prefix, host, GitHub owner, GitHub repository or MCP server gives exactly one line;
- criterion 9: an exempted text is accepted in its file and reported in another file, and the list file's own entries are reported anywhere else;
- `TrackedFiles` in a repository made with `git init` in `tmp_path`: an untracked file is absent, a binary file gives `None`, a file with invalid UTF-8 is read, a symbolic link gives its target.

Files: `GD/scripts/gated_dev/hygiene/allow_list.json`, `GD/tests/gd_testkit/{tracked_files,tree_check,offenders}.py`, `GD/tests/test_hygiene.py`

Check: `git add` the new files, then `uv run pytest GD/tests/test_hygiene.py GD/tests/test_no_named_mcp.py GD/tests/test_one_class_per_file.py` passes.

### Step 4: Repo-level test

`GD/tests/test_hygiene_repo.py`, with the same list:

- the tree test over `repo_level()`, reported as in Step 3; it asserts that `CLAUDE.md`, `README.md`, `.github/workflows/test.yml` and `release/release.py` are among the files;
- criterion 5 for a repo-level file: the text of `CLAUDE.md` plus one offending line, for the same five kinds;
- criterion 6: the files of `repo_level()` and of `in_plugin(name)` for every name in `plugins()` are together exactly `all()`, each once.

Files: `GD/tests/test_hygiene_repo.py`

Check: `git add` it, then `uv run pytest GD/tests/test_hygiene_repo.py` passes.

### Step 5: `destructive-guard` copy, its tree test and the equality test

- Copy every `.py` file of `GD/scripts/gated_dev/hygiene/` to `DG/tests/dg_testkit/hygiene/`, and `tracked_files.py`, `tree_check.py`, `offenders.py` to `DG/tests/dg_testkit/`. Change only the import prefixes: `gated_dev.hygiene` becomes `dg_testkit.hygiene`, `gd_testkit` becomes `dg_testkit`. Nothing goes into `DG/lib`.
- `DG/tests/dg_testkit/hygiene/allow_list.json`:
  - `ticketPrefixes`: `PROJ`; `lookAlikes`: `UTF-8`, `ISO-8601`, `SHA-256`
  - `hosts`: `localhost`, `127.0.0.1`, `::1`, `.example.com`, `.example`, `.test`, `.invalid`, `host`, `h`, `bucket`, `api.typesafe.ai`, `code.claude.com`
  - `githubRepositories`: `gep/gep-claude-marketplace`; `emails`: `author@example.com`
  - `paths`: four exact entries, namely the log and build files used in `DG/README.md:345`, `DG/tests/test_config.py:55` and `DG/tests/live/corpus.json:232`, and the directory in `DG/tests/live/corpus.json:13`
  - `mcpServers`: `db`, `files`, `plugin_dbhost_dbhost`, `tracker`, `x`; `providers`: as in Step 3
  - `exemptions`: `DG/tests/test_jev_prompt.py`, `provider`, two texts (line 81, the test that forbids them)
- `DG/tests/test_hygiene.py`: as `test_hygiene.py` of Step 3 for this plugin (more than 50 files), without the `TrackedFiles` cases.
- `GD/tests/test_hygiene_copies.py`: the two sets of files have the same names, and equal content once the import prefixes are normalised; it skips when `DG` is absent. A second test asserts that every directory in `plugins()` has a `tests/test_hygiene.py` (criterion 6).

Files: `DG/tests/dg_testkit/hygiene/*.py` (17 files), `DG/tests/dg_testkit/hygiene/allow_list.json`, `DG/tests/dg_testkit/{tracked_files,tree_check,offenders}.py`, `DG/tests/test_hygiene.py`, `GD/tests/test_hygiene_copies.py`

Check: `git add` the new files, then `uv run pytest DG/tests/test_hygiene.py DG/tests/test_one_class_per_file.py GD/tests/test_hygiene_copies.py` passes; `git grep -nE 'gated_dev|gd_testkit' -- DG/tests` (with the real path) prints nothing, as it does today.

### Step 6: Documentation

- `CLAUDE.md`, "Public repo hygiene (binding)": one new bullet. It names `test_hygiene.py` of each plugin and `test_hygiene_repo.py` (every tracked file outside the plugins, committed stage files under `docs/tickets/` included), the two `allow_list.json` files, the six kinds, that a new entry is a reviewed change in the same PR, that there is no per-line marker, and that a bare product name is not caught, so the rules above still need care. Say that the rule classes exist twice and that `test_hygiene_copies.py` keeps them equal. Extend the last sentence of the MCP bullet, which today names only the prompts test. Do not write any excluded provider name again: the exemption is by text, but keep the section short.
- `GD/docs/history.md`: a section `### Allow-list hygiene test (December 2026)` at the end, with the recorded decisions: an allow-list because a public deny-list would leak the names; the rules ship because the feedback step will check outgoing text with them; copies instead of an import across plugins; exemptions per file and text instead of markers.
- No README change: neither README describes these tests, and nothing in them becomes wrong.

Files: `CLAUDE.md`, `GD/docs/history.md`

Check: `uv run pytest GD/tests/test_hygiene.py GD/tests/test_hygiene_repo.py` passes; `wc -l CLAUDE.md` stays below 200.

## Tasks

### Task T1: Rule classes

Steps: 1, 2

Read first: `docs/tickets/PF-4/spec.md`, `plugins/gated-dev-simple-workflow/scripts/gated_dev/telemetry/telemetry_values.py` (style of a shipped class), `plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py`

Provides:
- package `gated_dev.hygiene` in `plugins/gated-dev-simple-workflow/scripts/`
- `Finding(line: int, text: str, rule: str)`, `.located(file: str) -> str`
- `AllowList(data)` with the nine keys and the methods of Step 1, among them `.providers`, `.exempts(file, finding) -> bool`, `.owns(finding) -> bool`; `AllowListError`
- `AllowListFile(path=None)`, `.path`, `.read() -> AllowList`; the default file is `allow_list.json` in the package (not created yet)
- `TextCheck(allow).findings(text: str) -> list[Finding]`; rule names `ticket-key`, `url`, `email`, `local-path`, `mcp-server`, `provider`

Tier: workhorse - 2 steps with the patterns and cases spelled out; the parsing of remotes needs care, but it is pure code without side effects

### Task T2: List, tree test and repo-level test

Steps: 3, 4

Read first: `plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py`, `CLAUDE.md` (section "Public repo hygiene"), the lines named in the exemptions of Step 3

Provides:
- `plugins/gated-dev-simple-workflow/scripts/gated_dev/hygiene/allow_list.json`
- `gd_testkit.tracked_files.TrackedFiles(root)`: `.all()`, `.in_plugin(name)`, `.repo_level()`, `.plugins()`, `.text(file)`
- `gd_testkit.tree_check.TreeCheck(root, allow_file)`: `.lines_of(file, text)`, `.lines(files)`
- `gd_testkit.offenders.Offenders(allow)`: `.by_rule()`
- `test_hygiene.py` as the pattern for the other plugin's test

Tier: workhorse - 2 steps; the list content is given, but every unexpected finding needs judgement

### Task T3: Second plugin and documentation

Steps: 5, 6

Read first: `plugins/gated-dev-simple-workflow/tests/test_hygiene.py`, the last two sections of `plugins/gated-dev-simple-workflow/docs/history.md`

Provides: None

Tier: workhorse - 2 steps, mostly a mechanical copy plus a binding section of CLAUDE.md that must be worded exactly

## Gated operations

None

## Verification

- `uv sync`
- `uv run ruff check .`
- `env -u TYPESAFE_API_KEY uv run pytest`. The full suite takes several minutes; run it in the background or with a long timeout.
- `env -u TYPESAFE_API_KEY uv run pytest plugins/destructive-guard`
- `uv run pytest plugins/gated-dev-simple-workflow`
- `claude plugin validate .`
- `git diff origin/main...HEAD -- '*plugin.json' .claude-plugin/marketplace.json | grep -E '^[+-].*"version"'` prints nothing (criterion 14).
- `git diff --name-only origin/main...HEAD -- plugins/gated-dev-simple-workflow/tests/test_no_named_mcp.py .github/workflows/test.yml` prints nothing (criteria 11 and 12).

After `dev-report.md` is written, stage it and run `uv run pytest plugins/gated-dev-simple-workflow/tests/test_hygiene_repo.py` once more, because the report is scanned as well.

## Risks

- **Stage files of every ticket are now checked.** A `review.md`, `run.json` or feedback file committed after the last local test run can fail CI, for example with an absolute worktree path. That is intended. The CLAUDE.md bullet tells the agents, and the failure line names the place.
- **Open branches.** A branch that adds a new host or prefix fails once it contains this change. The fix is one list entry in that PR.
- **False positives.** Patterns can hit harmless text (character classes, URL routes that start like a local root). They are solved in the list, not in the code; the first run needed two such look-alikes.
- **False negatives.** The parts the check does not read are listed in Step 2 and in the docstring. Wide entries (`acme/*`, one-letter prefixes, `/tmp/scratch/*`) accept invented data only; `gep/*` is deliberately not an entry.
- **The list file names the excluded providers and is shipped.** The spec allows this. `owns` applies to the list file only, so the same text elsewhere is still reported.
- **Two copies of the rules.** `test_hygiene_copies.py` fails when they differ. A run of one plugin alone does not notice it; the full CI run does.
- **Run time.** Without the early return of `RemoteFinder`, the scan took over 7 seconds because of long lines in `uv.lock`. Keep the early return.
- **`git ls-files` misses unstaged new files.** Locally a new file is checked only after `git add`; CI checks a clean checkout and sees everything.

## Dev tier

workhorse - 6 steps in 3 tasks; patterns, lists and test cases are given, no gated operation, no schema or dependency; about 45 new files, 20 of them copies, and two edited documents

## Guidance applied

- G-plan-2
- G-plan-4
