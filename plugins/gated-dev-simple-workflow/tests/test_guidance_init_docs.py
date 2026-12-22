"""The documented way of the files `guidance.py init` creates to the base branch."""

import re
import shlex

from gd_testkit import GD
from gd_testkit.git_repo import GitRepo
from gd_testkit.guidance_cli_runner import GuidanceCliRunner

GUIDANCE = (GD / "skills" / "ticket" / "references" / "guidance.md").read_text(encoding="utf-8")
SKILL = (GD / "skills" / "ticket" / "SKILL.md").read_text(encoding="utf-8")
README = (GD / "README.md").read_text(encoding="utf-8")

HEADING = "From init to the base branch"
CLI_SECTION = re.search(r"^## `guidance\.py`\n.*?(?=^## )", GUIDANCE, re.DOTALL | re.MULTILINE).group(0)
WORKFLOW_DIR = "docs/workflow"


def section():
    found = re.search(rf"^### {HEADING}\n.*?(?=^##+ |\Z)", CLI_SECTION, re.DOTALL | re.MULTILINE)
    assert found, f"no '### {HEADING}' in the guidance.py section"
    return found.group(0)


def block():
    return re.search(r"^```bash\n(.*?)^```$", section(), re.DOTALL | re.MULTILINE).group(1)


def test_the_reference_gives_the_commands_in_order():
    steps = ["git fetch", "git switch", 'guidance.py" init', "git add", "git commit", "git push", "gh pr create"]
    positions = [block().index(step) for step in steps]
    assert positions == sorted(positions)


def test_the_documented_git_commands_bring_only_the_guidance_files_to_a_branch(tmp_path):
    origin = tmp_path / "origin.git"
    repo = GitRepo.init_repo(tmp_path / "repo", origin=origin)
    assert GuidanceCliRunner().run("init", "--cwd", str(repo))[0] == 0
    (repo / "README.md").write_text("# demo\nmine\n")
    (repo / "notes.txt").write_text("unrelated\n")

    lines = [line for line in block().splitlines() if line.startswith("git ")]
    for line in lines:
        command = line.replace("<base>", "main").replace("<workflowDir>", WORKFLOW_DIR)
        GitRepo.git(repo, *shlex.split(command)[1:])

    committed = GitRepo.git(repo, "diff", "--name-only", "origin/main", "HEAD").splitlines()
    assert committed == sorted(f"{WORKFLOW_DIR}/guidance/{role}.md" for role in ("spec", "design", "plan", "dev", "review"))
    assert GitRepo.git(origin, "branch", "--list", "docs/guidance-files").split() == ["docs/guidance-files"]
    assert GitRepo.git(repo, "status", "--porcelain").splitlines() == [" M README.md", "?? notes.txt"]


def test_the_reference_keeps_the_way_out_of_a_ticket_worktree_and_names_the_bootstrap():
    words = " ".join(section().split())
    assert "Do not do this in a ticket worktree" in words
    assert "`/ticket-init`" in words


def test_the_skill_points_to_the_way_to_the_base_branch():
    paragraph = re.search(r"^ *\*\*Guidance\*\* .*$", SKILL, re.MULTILINE).group(0)
    assert "guidance.py init" in paragraph
    assert HEADING in paragraph


def test_the_readme_points_to_the_way_to_the_base_branch():
    part = re.search(r"^### Project guidance\n.*?(?=\n## |\n### )", README, re.DOTALL | re.MULTILINE).group(0)
    words = " ".join(part.split())
    assert "guidance.py init" in words
    assert f"[{HEADING}](skills/ticket/references/guidance.md#from-init-to-the-base-branch)" in words
