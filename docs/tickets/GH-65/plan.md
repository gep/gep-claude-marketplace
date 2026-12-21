# Plan GH-65: bump versions in CI after merge, never in PRs

Spec: `docs/tickets/GH-65/spec.md`. Decision (binding): the release workflow pushes with the built-in `GITHUB_TOKEN` and `permissions: contents: write`. The README documents an app-token fallback. No secret is created.

The ticket has no design stage: CI, tooling and docs only.

Ground rules for every step:
- **Change no `version` value** in `.claude-plugin/marketplace.json` or `plugins/*/.claude-plugin/plugin.json`. AC 9 checks this.
- Python style of CLAUDE.md: classes with instance methods, one class per file named after its class, no nested classes, few `@classmethod`/`@staticmethod`, constants as class attributes, standard library only. Neutral placeholders in tests (`PROJ-1`, `acme/demo`, plugin names `alpha`/`beta` in fixtures).
- New tooling location (spec assumption, kept): a top-level `release/` directory. It is not a plugin and is not shipped through the catalog.
  - `release/release.py`: an entry with module-level `main()`.
  - `release/marketplace_release/`: the package.
  - `release/tests/`: tests, with `conftest.py` and the helper package `release/tests/rl_testkit/`.
- Tests that drive git use temporary repositories with an isolated git environment (copy the `GitRepo.git_env` idea from `plugins/gated-dev-simple-workflow/tests/gd_testkit/git_repo.py` into `rl_testkit`). Tests that would call `gh` use a fake. No test reaches GitHub.

Behaviour this plan fixes (from the spec, with the open questions settled as the spec assumed):
- Bump level per PR. Labels come first: `release:major` > `release:minor` > `release:patch` > `release:none`, and with several release labels the highest wins. Without a label the title prefix decides, with regex `^(?P<type>[A-Za-z]+)(\([^)]*\))?(?P<bang>!)?:`:
  - `!` → major;
  - `feat` → minor;
  - any other type, or no conventional prefix → patch.
- A direct push without an associated PR uses the commit subject as its title. A `Merge pull request #N ...` subject without a PR found therefore gives patch.
- Changed plugins: a first-parent commit on `main` touches plugin `P` when `git diff --name-only C^1 C` lists a file under `plugins/P/`.
  - The level of `P` is the highest level of the PRs of its touching commits. `NONE` means no bump.
  - Commits whose subject starts with `chore(release):` are ignored.
  - Changes outside `plugins/<name>/` (repo docs, CI, `docs/tickets`, `release/`) bump nothing.
- Last release of `P`:
  - the highest tag `P/vX.Y.Z` merged into HEAD;
  - otherwise (today) the newest first-parent commit whose `plugins/P/.claude-plugin/plugin.json` `version` differs from its first parent's (or which added the file).
  - Commits after that base are the candidates.
- `metadata.version` bumps once per release at the highest level among the plugins released in that run. It does not move when nothing is released (open question 1).
- Commit message: `chore(release): <plugin> vX.Y.Z, <plugin> vX.Y.Z`, plugins sorted by name. The body has one line `marketplace X.Y.Z`.
- Tags are lightweight `<plugin>/vX.Y.Z`, one per released plugin. Commit and tags are pushed together with `git push --atomic`.
- Guard: compares the manifests at `merge-base(base, head)` with `head`.
  - It fails on a changed `version` in any `plugin.json` present at both, in a catalog entry present at both, or in `metadata.version`.
  - New plugins or entries may bring their first version.
  - The actor `github-actions[bot]` always passes.

## Mode

keep

## Steps

### Step 1: Sync the branch with the base

`origin/main` has moved since the worktree was created. Commit `cf87d20` rewrote the "All tests live in the plugin they test" line of CLAUDE.md, which step 16 edits. Fetch `origin main`, then merge it into the ticket branch: `git merge --no-edit origin/main`. A fast-forward is fine. Stage files under `docs/tickets/GH-65/` stay as they are. No conflict is expected; if one appears, stop and report it as a NEEDS_DECISION.

Files: none (merge only)
Check: `git merge-base --is-ancestor origin/main HEAD` exits 0; `git status --short` shows nothing outside `docs/tickets/GH-65/`.

### Step 2: Scaffold the release tooling and its test wiring

Create the package skeleton and wire it into pytest and ruff.

- `release/marketplace_release/__init__.py`: docstring only.
- `release/marketplace_release/release_error.py`: `class ReleaseError(Exception)`.
- `release/tests/conftest.py`: docstring only for now.
- `release/tests/rl_testkit/__init__.py`: `REPO = Path(__file__).resolve().parents[3]`, `RELEASE = REPO / "release"`, `__all__`.
- `release/tests/test_one_class_per_file.py`: a copy of the gd test, scanning `release/` (skip `__pycache__`, `.venv`). `test_the_scan_finds_files` asserts `> 2`.
- `pyproject.toml`:
  - `testpaths = ["plugins", "release"]`;
  - add `"release"` and `"release/tests"` to `[tool.pytest.ini_options].pythonpath` and to `[tool.ruff].src`.

Files: `pyproject.toml`, `release/marketplace_release/__init__.py`, `release/marketplace_release/release_error.py`, `release/tests/conftest.py`, `release/tests/rl_testkit/__init__.py`, `release/tests/test_one_class_per_file.py`
Check: `uv run pytest release -q` passes; `uv run pytest --co -q | grep -c release/tests` > 0; `uv run ruff check .` clean.

### Step 3: Bump level and version value classes (TDD)

Write the tests first.

- `release/marketplace_release/bump_level.py`: `class BumpLevel(IntEnum)` with `NONE = 0`, `PATCH = 1`, `MINOR = 2`, `MAJOR = 3`. `max()` over levels then gives the highest.
- `release/marketplace_release/release_version.py`: `class ReleaseVersion`, built from text `"X.Y.Z"`. It raises `ReleaseError` on anything else (pre-release suffixes, leading `v`, missing parts).
  - `bumped(level: BumpLevel) -> ReleaseVersion`: `MAJOR` gives `X+1.0.0`, `MINOR` gives `X.Y+1.0`, `PATCH` gives `X.Y.Z+1`, `NONE` gives an equal value.
  - `parts() -> tuple[int, int, int]`, `__str__`, `__eq__`, `__lt__` (via `functools.total_ordering`).

Tests in `release/tests/test_release_version.py`: parse and format; invalid inputs; each level, including `release:major` on `3.1.0` → `4.0.0` and minor on `1.9.0` → `1.10.0`; ordering `1.9.0 < 1.10.0`.

Files: `release/marketplace_release/bump_level.py`, `release/marketplace_release/release_version.py`, `release/tests/test_release_version.py`
Check: `uv run pytest release/tests/test_release_version.py -q` passes.

### Step 4: Pull request level rule (TDD)

`release/marketplace_release/pull_request.py`: `@dataclass(frozen=True) class PullRequest` with `number: int | None`, `title: str`, `labels: tuple[str, ...]`.
- `level() -> BumpLevel`: a release label wins over the title, by the rules above.
- `LABELS` is a class attribute that maps label to level.

Tests in `release/tests/test_pull_request.py` (parametrized):
- `feat: x` → MINOR; `feat(flow): x` → MINOR;
- `fix: x`, `docs: x`, `chore: x`, `refactor: x` → PATCH;
- `feat!: x`, `fix(scope)!: x` → MAJOR;
- `PROJ-1: something`, `Merge pull request #3 from a/b`, empty title → PATCH;
- the label beats the title both ways (`release:patch` on `feat!:` gives PATCH; `release:major` on `docs:` gives MAJOR);
- `release:none` → NONE;
- several release labels → the highest;
- unrelated labels are ignored.

Files: `release/marketplace_release/pull_request.py`, `release/tests/test_pull_request.py`
Check: `uv run pytest release/tests/test_pull_request.py -q` passes.

### Step 5: Changed plugins from a file list (TDD)

`release/marketplace_release/plugin_changes.py`: `class PluginChanges`, built as `PluginChanges(files: Iterable[str], plugins: Iterable[str])`.
- `touched() -> set[str]`: the plugin names that have a file under `plugins/<name>/`. The match is on the exact directory segment, so `plugins/alpha-extra/x` does not touch `alpha`.

Tests in `release/tests/test_plugin_changes.py`:
- a file under `plugins/destructive-guard/` touches only it;
- `README.md`, `CLAUDE.md`, `.github/workflows/test.yml`, `docs/tickets/PROJ-1/plan.md`, `release/release.py` and `.claude-plugin/marketplace.json` touch none;
- both plugins;
- the prefix-collision case.

Files: `release/marketplace_release/plugin_changes.py`, `release/tests/test_plugin_changes.py`
Check: `uv run pytest release/tests/test_plugin_changes.py -q` passes.

### Step 6: Manifest reading, checking and writing (TDD)

`release/marketplace_release/manifests.py`: `class Manifests`, built as `Manifests(root: Path)`. It reads `.claude-plugin/marketplace.json` and every `plugins/*/.claude-plugin/plugin.json`.
- `plugins() -> list[str]`: the plugin directory names, sorted.
- `version(plugin) -> ReleaseVersion`: from `plugin.json`.
- `metadata_version() -> ReleaseVersion`.
- `problems() -> list[str]`, one line each:
  - JSON that does not parse;
  - a plugin without a catalog entry;
  - `plugin.json` and the catalog disagreeing on `version` or on `description`;
  - a version that is not `X.Y.Z`;
  - an empty list means OK.
- `apply(versions: dict[str, ReleaseVersion], metadata: ReleaseVersion | None) -> list[str]`:
  - sets `version` in each named `plugin.json` and its catalog entry, and `metadata.version` when given;
  - writes with `json.dumps(data, indent=2, ensure_ascii=False) + "\n"`. Today this round-trips the current files byte for byte: verified on the three manifests;
  - returns the repo-relative paths it changed;
  - `apply({}, None)` writes nothing.

Tests in `release/tests/test_manifests.py`, on a temp copy of the real manifests (copy `.claude-plugin/` and each `plugins/*/.claude-plugin/` into `tmp_path`):
- unchanged round-trip bytes;
- `apply` of one plugin changes only its two `version` fields plus `metadata.version`. Compare the parsed JSON with the original, with only those keys differing, and the text diff limited to those lines;
- nothing to apply means no file changes (mtime and bytes);
- `problems()` is empty for the real files and names each broken case on crafted copies.

Files: `release/marketplace_release/manifests.py`, `release/tests/test_manifests.py`, `release/tests/rl_testkit/manifest_copy.py` (class `ManifestCopy(root)`: copies the real manifests into a temp root, `text(path)`, `data(path)`)
Check: `uv run pytest release/tests/test_manifests.py -q` passes.

### Step 7: The release plan value (TDD)

`release/marketplace_release/release_plan.py`: `class ReleasePlan`, built from `current: dict[str, ReleaseVersion]`, `levels: dict[str, BumpLevel]` and `metadata: ReleaseVersion`.
- `versions() -> dict[str, ReleaseVersion]`: only the plugins with level > NONE, bumped.
- `metadata_version() -> ReleaseVersion | None`: bumped at `max(levels > NONE)`, or `None` when nothing is released.
- `is_empty() -> bool`.
- `commit_message() -> str`: `chore(release): alpha v1.0.1, beta v2.1.0\n\nmarketplace 1.11.0\n`.
- `tags() -> list[str]`: `["alpha/v1.0.1", "beta/v2.1.0"]`.
- `as_json() -> dict`, for the `plan` CLI output.

Tests in `release/tests/test_release_plan.py`:
- one plugin at patch;
- two plugins with different levels, where the metadata takes the highest;
- all NONE is empty, with no metadata;
- major on `3.1.0` → `4.0.0`;
- message and tag format, sorted.

Files: `release/marketplace_release/release_plan.py`, `release/tests/test_release_plan.py`
Check: `uv run pytest release/tests/test_release_plan.py -q` passes.

### Step 8: Git access, last release and first-parent history (TDD)

- `release/marketplace_release/git_runner.py`: `class GitRunner`, built as `GitRunner(cwd: Path)`.
  - `run(*args, check=True) -> str` runs `git` with `capture_output`, `text=True`. A non-zero exit with `check` raises `ReleaseError` with stderr.
  - `ok(*args) -> bool`.
  - `show(rev, path) -> str | None`: `None` when the path is missing at that rev.
- `release/marketplace_release/merged_commit.py`: `@dataclass(frozen=True) class MergedCommit` with `sha`, `subject`, `files: tuple[str, ...]`.
- `release/marketplace_release/last_release.py`: `class LastRelease`, built as `LastRelease(git: GitRunner, plugin: str, head: str = "HEAD")`.
  - `tag() -> str | None`: the highest `plugin/vX.Y.Z` from `git tag --list '<plugin>/v*' --merged <head>`, sorted by `ReleaseVersion`, ignoring tags that do not parse.
  - `commit() -> str | None`: the commit of that tag (`rev-parse <tag>^{commit}`). Otherwise the fallback: walk `git rev-list --first-parent <head> -- plugins/<plugin>/.claude-plugin/plugin.json`, and return the first commit whose `version` differs from the one at `<sha>^1`, or which has no parent, or whose parent lacks the file. Otherwise `None`.
- `release/marketplace_release/main_history.py`: `class MainHistory`, built as `MainHistory(git, base: str | None, head="HEAD")`.
  - `commits() -> list[MergedCommit]`: oldest first, from `git rev-list --first-parent --reverse <base>..<head>`, or the whole first-parent history when `base` is `None`.
  - Files come from `git diff --name-only <sha>^1 <sha>`, or `git show --name-only --format= <sha>` for a root commit.
  - Commits whose subject starts with `chore(release):` are dropped.

Testkit `release/tests/rl_testkit/release_repo.py`: `class ReleaseRepo`, a temp repo with an isolated git env.
- Plugins `alpha`/`beta` with `plugin.json` and a catalog (`marketplace.json`) in the real layout.
- Helpers:
  - `commit(files: dict, subject) -> sha`;
  - `merge_branch(name, files, subject) -> sha` (a `--no-ff` merge commit, so first-parent history matches GitHub merges);
  - `tag(name)`;
  - `bare_remote()` (creates and pushes to a bare `origin`, returns its path);
  - `clone(path)`.

Tests in `release/tests/test_history.py`:
- the tag beats the fallback, and the highest tag wins (`alpha/v1.10.0` over `alpha/v1.9.0`);
- the fallback finds the commit that changed the version and ignores later commits that changed only the description;
- the plugin.json-added case;
- `MainHistory` lists merge commits with the files of the whole merged branch, skips release commits and honours `base`;
- `show` of a missing path → `None`.

Files: `release/marketplace_release/git_runner.py`, `release/marketplace_release/merged_commit.py`, `release/marketplace_release/last_release.py`, `release/marketplace_release/main_history.py`, `release/tests/rl_testkit/release_repo.py`, `release/tests/test_history.py`
Check: `uv run pytest release/tests/test_history.py -q` passes.

### Step 9: Pull requests of a commit from GitHub (TDD)

`release/marketplace_release/github_pulls.py`: `class GitHubPulls`, built as `GitHubPulls(repo: str, gh: str = "gh")`.
- `for_commit(sha) -> list[PullRequest]` runs `gh api -H "Accept: application/vnd.github+json" repos/<repo>/commits/<sha>/pulls`.
- It keeps the entries with a non-null `merged_at`, mapped to `PullRequest(number, title, tuple(label names))`.
- A non-zero exit or JSON that does not parse raises `ReleaseError`. There is no guessing: the run fails and can be re-run.

Testkit `release/tests/rl_testkit/fake_gh.py`: `class FakeGh(tmp_path)`. It writes an executable `gh` stub (`#!<sys.executable> -I`) that:
- records its argv to `calls.jsonl`;
- prints the JSON configured per commit sha, or exits 1 when configured to.

`.path` gives the stub's full path. Pass it as `gh=`; do not depend on `PATH`.

Tests in `release/tests/test_github_pulls.py`:
- the exact argv;
- merged PRs mapped with labels;
- unmerged PRs dropped;
- an empty list;
- an error exit and invalid JSON raise `ReleaseError`.

Files: `release/marketplace_release/github_pulls.py`, `release/tests/rl_testkit/fake_gh.py`, `release/tests/test_github_pulls.py`
Check: `uv run pytest release/tests/test_github_pulls.py -q` passes.

### Step 10: Release planner (TDD)

`release/marketplace_release/release_planner.py`: `class ReleasePlanner`, built as `ReleasePlanner(git: GitRunner, manifests: Manifests, pulls: GitHubPulls | None)`. `pulls` may be any object with `for_commit(sha) -> list[PullRequest]`; `None` means commit subjects only.

`plan() -> ReleasePlan` works plugin by plugin:
- base = `LastRelease(git, p).commit()`;
- commits = `MainHistory(git, base).commits()`;
- the touching commits come from `PluginChanges(c.files, [p]).touched()`;
- each touching commit's level is the max over `pulls.for_commit(c.sha)` levels, or `PullRequest(None, c.subject, ()).level()` when there are no pulls or the list is empty;
- the plugin's level is the max of those, `NONE` when none.

Cache `for_commit` per sha, so a commit that touches two plugins costs one API call.

Testkit `release/tests/rl_testkit/fake_pulls.py`: `class FakePulls(mapping sha -> list[PullRequest])`, which records the shas asked.

Tests in `release/tests/test_release_planner.py`, on `ReleaseRepo`:
- AC 3: a merged PR touching only `plugins/alpha/` bumps `alpha` and the metadata only;
- a PR touching only `README.md`, `.github/` and `docs/tickets/PROJ-1/` gives an empty plan;
- two merged PRs touching `beta` (`fix:` and `feat:`) give minor once;
- a `release:none` PR gives no bump, but a `release:none` PR plus a `fix:` PR on the same plugin gives patch;
- `release:major` gives `X+1.0.0`;
- after a tag `alpha/vX.Y.Z` on a release commit, only later commits count;
- with no pulls the levels come from the commit subjects;
- one API call per sha.

Files: `release/marketplace_release/release_planner.py`, `release/tests/rl_testkit/fake_pulls.py`, `release/tests/test_release_planner.py`
Check: `uv run pytest release/tests/test_release_planner.py -q` passes.

### Step 11: Version guard for PRs (TDD)

`release/marketplace_release/version_guard.py`: `class VersionGuard`, built as `VersionGuard(git: GitRunner, base: str, head: str, actor: str)`, with class attribute `BOT = "github-actions[bot]"`.
- `violations() -> list[str]`:
  - `[]` when `actor == BOT`;
  - otherwise it computes `git merge-base base head`, then compares `metadata.version`, every catalog entry present at both revs (by `name`) and every `plugins/*/.claude-plugin/plugin.json` present at both. It lists the paths of the head with `git ls-tree -r --name-only <head> plugins .claude-plugin`;
  - a manifest that does not parse at head is a violation;
  - the comparison reads the parsed JSON, so reformatting does not count.
- `message() -> str`: one line per violation, then this text: `Versions are set by the release workflow after the merge (see README "Releases"). Revert the version change; to choose the bump level, add one label: release:major, release:minor, release:patch or release:none.`

Tests in `release/tests/test_version_guard.py`, on `ReleaseRepo` branches:
- a changed `version` in `plugin.json`, in a catalog entry and in `metadata.version` each fail, and the message names the field and the labels;
- a change of `description` only passes;
- the same version change with `actor="github-actions[bot]"` passes;
- a new plugin with its first version passes;
- main moving on (a release commit on base after the branch point) does not fail a PR that did not touch versions, because of the merge-base;
- a PR that merged main in (with a release) passes.

Files: `release/marketplace_release/version_guard.py`, `release/tests/test_version_guard.py`
Check: `uv run pytest release/tests/test_version_guard.py -q` passes.

### Step 12: Release run with checks, commit, tags and push retry (TDD)

`release/marketplace_release/release_run.py`: `class ReleaseRun`, built as `ReleaseRun(git, root: Path, pulls, *, remote="origin", branch="main", checks: list[str] = (), attempts=3, out=sys.stdout)`.

`run(push: bool) -> int`:
- Per attempt (1..attempts), when `push` is set:
  - `git fetch --tags --force <remote> +refs/heads/<branch>:refs/remotes/<remote>/<branch>`;
  - `git checkout -q -B <branch> <remote>/<branch>`;
  - `git reset -q --hard <remote>/<branch>`;
  - delete the local tags made by an earlier attempt.

  Without `push`, it works on the current HEAD, once.
- Plan with a fresh `ReleasePlanner(git, Manifests(root), pulls)`.
- An empty plan prints `nothing to release` and returns 0.
- `Manifests.apply(...)`, then `Manifests(root).problems()`: any problem prints it and returns 1, with no commit.
- Each check runs as `subprocess.run(shlex.split(cmd), cwd=root)`. A non-zero exit prints the check and returns 1, with no commit.
- `git add <changed paths>`, `git commit -q -F -` with `commit_message()`, then `git tag <t>` for each tag.
- Without `push`: print the plan JSON and return 0.
- With `push`: `git push --atomic <remote> HEAD:refs/heads/<branch> refs/tags/<t>...`.
  - Success prints the released versions and returns 0.
  - Failure prints the error and goes to the next attempt, which restarts from the fetch and so recomputes on the new head.
  - After the last attempt it returns 1.
- Isolate `push()` as an instance method, so a test subclass can race it.

Testkit `release/tests/rl_testkit/racing_release_run.py`: `class RacingReleaseRun(ReleaseRun)`. On its first `push()` it first pushes a commit (a merged `feat:` change under `plugins/beta/`) from a second clone to the bare remote, then calls `super().push()`.

Tests in `release/tests/test_release_run.py`, on `ReleaseRepo` with a bare remote and `FakePulls`:
- a push releases `alpha`, and the remote has the commit with the exact message plus the tag `alpha/vX.Y.Z`;
- nothing to release means no commit and remote main unchanged;
- a failing check (`false`) means no commit and exit 1;
- AC "two consecutive release commits": two merges on `alpha`, each followed by a run, give two release commits with consecutive versions and two tags, and no conflict. A run right after both merges gives one release commit;
- the race: the first push is rejected, the second attempt releases `alpha` and `beta` on top of the racing commit, and the remote has both tags, with exit 0;
- attempts exhausted (the racer always races) → exit 1 and no tags on the remote;
- `run(push=False)` makes a local commit and tags only.

These tests push only to temp bare repos inside pytest. Commands run inside the test process are not seen by the approval gate.

Files: `release/marketplace_release/release_run.py`, `release/tests/rl_testkit/racing_release_run.py`, `release/tests/test_release_run.py`
Check: `uv run pytest release/tests/test_release_run.py -q` passes.

### Step 13: CLI and entry script (TDD)

`release/marketplace_release/release_cli.py`: `class ReleaseCli`, built as `ReleaseCli(argv, cwd)`, with `main() -> int` using `argparse`. Subcommands:
- `plan [--repo OWNER/NAME]`: prints `ReleasePlan.as_json()` as JSON. It writes nothing. Without `--repo` it uses commit subjects only, for a local dry run.
- `run --repo OWNER/NAME [--branch main] [--remote origin] [--attempts 3] [--check CMD]... [--push]`.
- `guard --base REV --head REV --actor LOGIN`: prints `VersionGuard.message()` to stderr and returns 1 on violations. Otherwise it prints `no version changes` and returns 0.

`ReleaseError` gives `release: <message>` on stderr, exit 1; usage errors give exit 2.

`release/release.py` is the entry. It follows `plugins/gated-dev-simple-workflow/scripts/run_record.py`: it checks for Python >= 3.14 with a plain message and exit 3, inserts its own directory into `sys.path` (so `python -I` works) and runs `sys.exit(ReleaseCli(sys.argv[1:], Path.cwd()).main())` through a module-level `main()`. Add `release/release.py` to the `UP031`/`UP036` per-file ignores in `pyproject.toml` only if ruff flags the version check.

Tests in `release/tests/test_release_cli.py`, running `[sys.executable, "-I", RELEASE / "release.py", ...]` in a `ReleaseRepo`:
- `plan` JSON for a repo with one change;
- `guard` exit codes and message;
- `run` without `--push` commits locally;
- usage error → 2;
- `ReleaseError` → 1 with the `release:` prefix.

Files: `release/marketplace_release/release_cli.py`, `release/release.py`, `release/tests/test_release_cli.py`, `pyproject.toml` (only if needed)
Check: `uv run pytest release -q` passes; `uv run python release/release.py plan` in the worktree prints JSON (levels from subjects) without changing any file (`git status --short` unchanged).

### Step 14: Release workflow and PR guard job (TDD for the workflow text)

New file `.github/workflows/release.yml`:
- `name: release`.
- `on: push: branches: [main]` and `workflow_dispatch:` (to re-run a failed release).
- `permissions: { contents: write, pull-requests: read }`.
- `concurrency: { group: release-main, cancel-in-progress: false }`.
- Job `release`:
  - `if: github.event_name == 'workflow_dispatch' || !startsWith(github.event.head_commit.message, 'chore(release):')`;
  - `runs-on: ubuntu-latest`, `timeout-minutes: 15`;
  - steps:
    - `actions/checkout@v4` with `fetch-depth: 0`, `ref: main`;
    - `actions/setup-python@v5` with `3.14`;
    - `astral-sh/setup-uv@v6`;
    - `uv sync`;
    - a step `Release`, with env `GH_TOKEN: ${{ github.token }}`, that:
      - sets `git config user.name "github-actions[bot]"` and `user.email "41898282+github-actions[bot]@users.noreply.github.com"`;
      - runs `uv run python release/release.py run --repo "$GITHUB_REPOSITORY" --branch main --push --attempts 3 --check "jq -e . .claude-plugin/marketplace.json" --check "uv run pytest -q -p no:cacheprovider release/tests/test_manifests_agree.py"`.
- A comment notes three things:
  - pushes made with `GITHUB_TOKEN` start no new workflow runs, so the release commit does not trigger itself; the `if:` is a second guard for a later token swap;
  - `[skip ci]` is not used;
  - the token decision and the README fallback.

`.github/workflows/test.yml` gets a job `version-guard`:
- `if: github.event_name == 'pull_request'`, `runs-on: ubuntu-latest`;
- `actions/checkout@v4` with `fetch-depth: 0` and `ref: ${{ github.event.pull_request.head.sha }}`;
- `actions/setup-python@v5` with `3.14`;
- one step with env `BASE_SHA: ${{ github.event.pull_request.base.sha }}`, `HEAD_SHA: ${{ github.event.pull_request.head.sha }}`, `ACTOR: ${{ github.actor }}`, running `python -I release/release.py guard --base "$BASE_SHA" --head "$HEAD_SHA" --actor "$ACTOR"`. There are no `${{ }}` expressions inside `run:`, to avoid script injection.

Tests in `release/tests/test_workflows.py`. They are text and regex checks with no YAML dependency: PyYAML is not a dev dependency and adding one would be an escalation.
- `release.yml`:
  - triggers on push to `main`;
  - has `cancel-in-progress: false` under `concurrency`;
  - has `contents: write`;
  - has the `startsWith(github.event.head_commit.message, 'chore(release):')` skip;
  - calls `release/release.py run` with `--push` and `--attempts`;
  - has `fetch-depth: 0` and `GH_TOKEN`.
- `test.yml` has a `version-guard:` job with the `pull_request` condition, calling `release/release.py guard`.
- No `run:` block in either file holds `${{`.

The tag format `<plugin>/vX.Y.Z` is covered by `test_release_plan.py` and `test_release_run.py`.

Files: `.github/workflows/release.yml`, `.github/workflows/test.yml`, `release/tests/test_workflows.py`
Check: `uv run pytest release/tests/test_workflows.py -q` passes; if `actionlint` is installed, `actionlint .github/workflows/*.yml` is clean (optional; not installed here).

### Step 15: Tests stop pinning versions

New helper `plugins/gated-dev-simple-workflow/tests/gd_testkit/release_notes.py`: `class ReleaseNotes`, built as `ReleaseNotes(readme_text: str, plugin_version: str)`.
- `heading(title) -> str`: the full line `### <title> (X.Y.Z, <month year>)`, found by regex. It fails the assertion when missing.
- `version(title) -> tuple[int, int, int]`.
- `reached(title) -> bool`: true when the heading version is `<=` the plugin version.
- `names_an_earlier_release(pattern_prefix)`: for `(until X.Y.Z, see below)` it checks the named version `<=` the plugin version.

Rewrite:
- `test_retro_docs.py`:
  - `### Retrospective (1.7.0, …)`, `### Richer run record (1.8.0, …)` and `(until 1.8.0, see below)` become `ReleaseNotes(...).reached("Retrospective")` and the like;
  - `test_plugin_json_and_catalog_agree_on_the_release` drops `== "1.9.0"` and `== "1.10.0"` and asserts instead that plugin and entry versions are equal and that both, plus `metadata.version`, match `^\d+\.\d+\.\d+$`;
  - the description asserts are unchanged.
- `test_first_use_python.py`: heading `Project-local Python and headless maintenance`.
- `test_claude_md_review_skill.py`: `CLAUDE.md review`.
- `test_design_docs.py`: `Design stage`. Lines 146-147 split on `ReleaseNotes.heading("Design stage")`; the existing `<=` test stays.
- `test_run_record_skill.py`: `Run record`, split on the heading.

Read the plugin version from `plugin.json` in each test.

New `release/tests/test_manifests_agree.py`: `Manifests(REPO).problems() == []` (every plugin and catalog entry agree on version and description, `X.Y.Z` format). This is the check the release workflow runs before it commits.

Leave the comment in `plugins/destructive-guard/tests/test_gate_hook.py:340` ("3.1.0 brought SessionStart back"). It is history, not an assertion. Editing it would only cause a needless `destructive-guard` release on merge.

Files: `plugins/gated-dev-simple-workflow/tests/gd_testkit/release_notes.py`, `plugins/gated-dev-simple-workflow/tests/test_retro_docs.py`, `plugins/gated-dev-simple-workflow/tests/test_first_use_python.py`, `plugins/gated-dev-simple-workflow/tests/test_claude_md_review_skill.py`, `plugins/gated-dev-simple-workflow/tests/test_design_docs.py`, `plugins/gated-dev-simple-workflow/tests/test_run_record_skill.py`, `release/tests/test_manifests_agree.py`
Check:
- `env -u TYPESAFE_API_KEY uv run pytest plugins/gated-dev-simple-workflow release -q` passes.
- `grep -rnE '"?(1\.(7|8|9|10)\.0|3\.1\.0)' plugins/*/tests release/tests` lists only the `test_gate_hook.py:340` comment.
- `grep -rnE '"[0-9]+\.[0-9]+\.[0-9]+"' plugins/gated-dev-simple-workflow/tests/test_{retro_docs,first_use_python,claude_md_review_skill,design_docs,run_record_skill}.py` is empty.

### Step 16: CLAUDE.md and README rules for versions and releases

CLAUDE.md:
- Replace the paragraph `When a plugin changes, bump its version ...` (section "Adding or changing a plugin") with a new section `## Versions (binding)`. Placed right after "Adding or changing a plugin", it reads:
  - Never change a semver version by hand: not in `plugin.json`, a catalog entry or `metadata.version` of `marketplace.json`, and not in code, tests, docs or PRs. The release workflow (`.github/workflows/release.yml`, `release/release.py`) sets them on `main` after each merge, with per-plugin tags `<plugin>/vX.Y.Z`. The `version-guard` CI job fails a PR that changes one.
  - The level comes from the merged PR: a label `release:major`, `release:minor`, `release:patch` or `release:none` when the default is wrong; otherwise the title prefix (`feat` minor, `type!:` major, anything else patch). Only changes under `plugins/<name>/` release that plugin; `metadata.version` moves once per release.
  - A new plugin brings its first version in `plugin.json` and the catalog entry; after that only the workflow changes it.
  - Descriptions still change in the PR, in `plugin.json` and the catalog entry together.
  - Tests compare versions with each other and check the `X.Y.Z` format, never an exact number. A new "Design decisions and history" heading names the month, not a version; existing headings keep theirs.
- Item 2 of "Adding or changing a plugin": "the same `version` and `description`" stays.
- "Test and validate", the "All tests live in the plugin they test" sentence: add that the release tooling (`release/`, not a plugin) keeps its tests in `release/tests/` with helper package `rl_testkit`. Name it as the exception to "the repo root has no tests" by rewording to "the repo root has no other tests".

`README.md` (repo root; not a plugin file, so no plugin release):
- "Repository layout": add `release/` (release tooling and its tests) and `.github/workflows/` (`test.yml` with the version guard, `release.yml`).
- "Add a plugin":
  - step 2 says the manifest brings the plugin's first version;
  - step 5 becomes "Keep the descriptions in `plugin.json` and the catalog entry equal, never change a version afterwards (see Releases), then validate the JSON manifests before submitting."
- New section `## Releases`, after "Add a plugin":
  - what runs and when (push to `main`, one run at a time, no cancel);
  - the label table (`release:major|minor|patch|none`) and the title-prefix default;
  - which changes release a plugin;
  - `metadata.version`;
  - tags `<plugin>/vX.Y.Z`;
  - the first-run fallback (the commit that last changed the version);
  - push retry on a moved `main`;
  - re-running through `workflow_dispatch`;
  - the PR guard;
  - the labels must exist in the GitHub repo once (`gh label create release:minor ...`, a maintainer step);
  - "Token": the workflow pushes with `GITHUB_TOKEN` (`permissions: contents: write`), which works while `main` has no branch protection or rulesets. If protection is added, create a GitHub App allowed to bypass it, then mint its token in the job with `actions/create-github-app-token` and pass it to `actions/checkout` (`token:`). An app token does start workflows, so the `chore(release):` skip in `release.yml` then prevents the loop.

Tests in `release/tests/test_release_docs.py`:
- CLAUDE.md:
  - has `## Versions (binding)`, `release:none` and `release/release.py`;
  - no longer has "bump its `version`" or "bump `metadata.version`";
  - matches no `(?i)\bbump\b` outside the binding section.
- `README.md`:
  - has `## Releases`, all four labels, `GITHUB_TOKEN`, `contents: write` and `create-github-app-token`;
  - no longer has "Keep the plugin and marketplace versions".
- `plugins/*/README.md`, `plugins/*/skills/**/*.md` and `plugins/*/agents/*.md` have no line matching `(?i)\bbump\w*\b.*\bversion`.

Files: `CLAUDE.md`, `README.md`, `release/tests/test_release_docs.py`
Check:
- `uv run pytest release/tests/test_release_docs.py -q` passes.
- `grep -rniE 'bump' CLAUDE.md README.md plugins/*/README.md plugins/*/skills plugins/*/agents` shows only release-workflow descriptions (README "Releases" and the CLAUDE.md binding section), no instruction to bump by hand.

## Tasks

### Task T1: Base sync, scaffold, version values

Steps: 1, 2, 3
Read first: `pyproject.toml`, `plugins/gated-dev-simple-workflow/tests/test_one_class_per_file.py`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/__init__.py`, CLAUDE.md "Python style (binding)"
Provides:
- package `marketplace_release` importable in tests (pytest `pythonpath` has `release` and `release/tests`);
- `rl_testkit.REPO`, `rl_testkit.RELEASE`;
- `ReleaseError(Exception)` in `marketplace_release/release_error.py`;
- `BumpLevel(IntEnum)` with `NONE=0, PATCH=1, MINOR=2, MAJOR=3` in `bump_level.py`;
- `ReleaseVersion(text)` in `release_version.py`, with `.bumped(level) -> ReleaseVersion`, `.parts()`, `str()`, `==`, `<`, raising `ReleaseError` on non-`X.Y.Z`.
Tier: workhorse - three small, fully specified steps; the only judgment is the pytest/ruff wiring.

### Task T2: Level rule, changed plugins, manifests

Steps: 4, 5, 6
Read first: `.claude-plugin/marketplace.json`, `plugins/destructive-guard/.claude-plugin/plugin.json`
Provides:
- `PullRequest(number: int | None, title: str, labels: tuple[str, ...])` (frozen dataclass, `pull_request.py`) with `.level() -> BumpLevel`;
- `PluginChanges(files, plugins).touched() -> set[str]` (`plugin_changes.py`);
- `Manifests(root: Path)` (`manifests.py`) with `.plugins() -> list[str]`, `.version(plugin) -> ReleaseVersion`, `.metadata_version() -> ReleaseVersion`, `.problems() -> list[str]` and `.apply(versions: dict[str, ReleaseVersion], metadata: ReleaseVersion | None) -> list[str]` (the changed repo-relative paths; byte-stable `json.dumps(indent=2, ensure_ascii=False) + "\n"`);
- `rl_testkit.manifest_copy.ManifestCopy`.
Tier: workhorse - pure logic with tests; the manifest writer must keep the bytes stable.

### Task T3: Release plan, git history, GitHub pulls

Steps: 7, 8, 9
Read first: `plugins/gated-dev-simple-workflow/tests/gd_testkit/git_repo.py`, `plugins/gated-dev-simple-workflow/tests/gd_testkit/fake_bin.py`
Provides:
- `ReleasePlan(current, levels, metadata)` (`release_plan.py`) with `.versions()`, `.metadata_version()`, `.is_empty()`, `.commit_message()`, `.tags()` and `.as_json()`;
- `GitRunner(cwd)` (`git_runner.py`) with `.run(*args, check=True) -> str`, `.ok(*args) -> bool` and `.show(rev, path) -> str | None`;
- `MergedCommit(sha, subject, files)` (`merged_commit.py`);
- `LastRelease(git, plugin, head="HEAD")` with `.tag()` and `.commit()`;
- `MainHistory(git, base, head="HEAD").commits() -> list[MergedCommit]` (first-parent, oldest first, release commits dropped);
- `GitHubPulls(repo, gh="gh").for_commit(sha) -> list[PullRequest]` (merged only; `ReleaseError` on failure);
- testkit `ReleaseRepo` (`commit`, `merge_branch`, `tag`, `bare_remote`, `clone`; plugins `alpha` and `beta` in the real layout) and `FakeGh`.
Tier: workhorse - git plumbing with clear rules; the first-parent and fallback logic needs care but is fully spelled out.

### Task T4: Planner and PR guard

Steps: 10, 11
Read first: `release/tests/rl_testkit/release_repo.py`, `release/marketplace_release/main_history.py`, `release/marketplace_release/last_release.py`
Provides:
- `ReleasePlanner(git, manifests, pulls).plan() -> ReleasePlan` (`pulls`: any object with `for_commit(sha)`, or `None` for commit subjects);
- `VersionGuard(git, base, head, actor)` with `.violations() -> list[str]`, `.message() -> str` and `BOT = "github-actions[bot]"`;
- `rl_testkit.fake_pulls.FakePulls(mapping)`.
Tier: workhorse - combines the earlier contracts; the merge-base handling of the guard is the main subtlety.

### Task T5: Release run and CLI

Steps: 12, 13
Read first: `release/marketplace_release/release_planner.py`, `release/marketplace_release/manifests.py`, `release/tests/rl_testkit/release_repo.py`, `plugins/gated-dev-simple-workflow/scripts/run_record.py`
Provides:
- `ReleaseRun(git, root, pulls, *, remote, branch, checks, attempts, out).run(push: bool) -> int` (exit 0 on success or nothing to release, 1 on failure);
- CLI `release/release.py plan [--repo R]`, `release/release.py run --repo R [--branch B] [--remote O] [--attempts N] [--check CMD]... [--push]` and `release/release.py guard --base REV --head REV --actor LOGIN` (exit 0 pass, 1 violation or error, 2 usage).
Tier: godzilla - fetch/reset/commit/tag/atomic-push retry against a moving remote, with a race test; mistakes here push wrong versions to `main`.

### Task T6: Workflows

Steps: 14
Read first: `.github/workflows/test.yml`, `release/marketplace_release/release_cli.py`
Provides: `.github/workflows/release.yml` and the `version-guard` job in `test.yml`, both calling the CLI from T5.
Tier: workhorse - one YAML file and one job, spelled out, with text tests; permission and token handling follow the recorded decision.

### Task T7: De-pin tests and write the rules

Steps: 15, 16
Read first: `plugins/gated-dev-simple-workflow/tests/gd_testkit/__init__.py`, `plugins/gated-dev-simple-workflow/README.md` (section "Design decisions and history" headings only), `.github/workflows/release.yml`
Provides: `gd_testkit.release_notes.ReleaseNotes(readme_text, plugin_version)` with `.heading(title)`, `.version(title)` and `.reached(title)`; the `## Versions (binding)` section in CLAUDE.md; `## Releases` in README.md.
Tier: workhorse - test rewrites and docs with exact wording given; touches binding repo rules, so not pawn in heavy mode.

## Gated operations

| Command | Reason |
| --- | --- |
| None | No step deletes data, rewrites history, pushes, deploys or touches remote services. Step 1 is a plain `git fetch origin main` + `git merge --no-edit origin/main` (a fast-forward today). The pushes, tags, `reset --hard` and `gh api` calls in steps 8-13 run only inside pytest against temp repos and fakes, and later inside GitHub Actions; the gate does not see them. |

## Verification

```bash
cd <WORKTREE>
claude plugin validate .
jq . .claude-plugin/marketplace.json > /dev/null
env -u TYPESAFE_API_KEY uv run pytest
uv run ruff check .
uv run python release/release.py plan            # local dry run: JSON, no file changes
git status --short                               # only expected files; no manifest change
git diff origin/main -- .claude-plugin plugins/*/.claude-plugin | grep -E '^[+-].*"version"'   # must print nothing (AC 9)
grep -rnE '"?(1\.(7|8|9|10)\.0|3\.1\.0)' plugins/*/tests release/tests                           # only the test_gate_hook.py:340 comment (AC 7)
grep -rniE 'bump' CLAUDE.md README.md plugins/*/README.md plugins/*/skills plugins/*/agents       # no hand-bump instruction (AC 8)
```

If `claude` is not on PATH, note it in the dev report; `jq` and the manifest tests cover the manifests.

## Risks

- **Wrong release on `main`.** A bug in the planner or run would push wrong versions.
  - The logic is unit-tested against real temp repos (AC 1-3, race, retry).
  - The workflow runs the manifest-agreement test and `jq` before it commits, and pushes commit and tags atomically.
  - A failed run leaves `main` untouched, and the next push (or `workflow_dispatch`) recomputes from the last tag.
- **First run after this PR.** No tags exist yet, so the fallback base is the last version change:
  - `destructive-guard`: `79dbbca`, with nothing under `plugins/destructive-guard/` since, so no release;
  - `gated-dev-simple-workflow`: `822024d`; this PR touches its tests, so it gets one release at the level of this PR's label or title. Without a label and with a title like `GH-65: …`, that is a patch.

  This is why step 15 leaves the destructive-guard comment alone. The PR description should mention it, so the reviewer can add `release:none` or another label.
- **Labels missing in GitHub.** Without a label the title prefix decides, so nothing breaks. Creating the four labels is a maintainer step outside the repo (documented in the README), not part of this PR.
- **The release commit triggers itself.** Pushes with `GITHUB_TOKEN` start no workflow runs. The job also skips `chore(release):` head commits, so a later switch to an app token stays loop-free.
- **`main` gets protected later.** The `GITHUB_TOKEN` push would then be rejected and the run fails visibly after 3 attempts. The README fallback (GitHub App token allowed to bypass) covers it; that is the recorded decision.
- **A rejected push for other reasons** (network, permissions): the run retries 3 times, then fails with exit 1 and no partial state. Local tags of a failed attempt are deleted before the retry.
- **Guard on stale bases.** The guard compares against the merge-base, so a release landing on `main` after a PR was opened, or a PR merging `main` in, does not fail the PR.
- **The guard runs PR code.** The `pull_request` checkout runs the PR's own `release/release.py`, so a PR could weaken the guard in the same diff. That is visible in review. The job holds no secrets, and the expressions are passed through `env:` (no script injection).
- **GitHub API shape.** `GET /repos/{owner}/{repo}/commits/{sha}/pulls` returns the PRs associated with a commit, including merge commits. Only entries with `merged_at` count. API errors fail the run instead of guessing.
- **Repo convention change.** `release/tests/` breaks "the repo root has no tests". Step 16 rewords that CLAUDE.md sentence. The one-class-per-file rule is enforced for `release/` by its own test.
- **Base drift.** `origin/main` already changed CLAUDE.md; step 1 merges it first, so step 16 edits the current text.
- **README history headings.** Older headings keep their numbers, and tests now check only "a version the plugin has reached". New headings name the month (CLAUDE.md rule), so no future PR needs to guess a version.
- **Out of repo:** the "Rules" footer of the ticket issues on GitHub still says to bump. The orchestrator or the developer updates it (spec, out of scope); the PR description should say so.

## Dev tier

godzilla - 16 steps across new Python tooling (14 classes, about 12 test files), two workflows, five rewritten tests and binding docs. Most steps are fully specified. The release run (step 12) does fetch/reset/commit/tag/atomic-push retry against a moving remote, which is the riskiest piece; it sets the tier for the final verification and the fix rounds.
