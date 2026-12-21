"""A temporary marketplace repository with real git history, isolated from the developer's git setup."""

import json
import os
import subprocess
from pathlib import Path

from marketplace_release.git_runner import GitRunner


class ReleaseRepo:
    """A repo in the real layout: a catalog and plugins `alpha` and `beta`, one commit on `main`.

    With `source`, the repo is a clone of that path instead (the layout comes with it).
    """

    PLUGINS = ("alpha", "beta")

    def __init__(self, path: Path, source: Path | None = None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.env = self._git_env(self.path.parent)
        self.remote: Path | None = None
        if source is not None:
            self._git(self.path.parent, "clone", "-q", str(source), self.path.name)
            self.initial = self.git("rev-list", "--max-parents=0", "HEAD").strip()
            return
        self.path.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", "-b", "main")
        self.write_files(self._layout())
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "init")
        self.initial = self.head()

    @staticmethod
    def _git_env(home: Path) -> dict[str, str]:
        return {
            "HOME": str(home),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTHOR_NAME": "Test Author",
            "GIT_AUTHOR_EMAIL": "author@example.com",
            "GIT_COMMITTER_NAME": "Test Author",
            "GIT_COMMITTER_EMAIL": "author@example.com",
        }

    def _git(self, cwd: Path, *args: str) -> str:
        proc = subprocess.run(
            ["git", *args],
            cwd=cwd,
            env={**os.environ, **self.env},
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"git {' '.join(args)} failed in {cwd}: {proc.stderr}")
        return proc.stdout

    def git(self, *args: str) -> str:
        return self._git(self.path, *args)

    def runner(self) -> GitRunner:
        return GitRunner(self.path, self.env)

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").strip()

    @staticmethod
    def dump(data: dict) -> str:
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

    def _layout(self) -> dict[str, str]:
        files = {"README.md": "# demo\n"}
        entries = []
        for name in self.PLUGINS:
            files[f"plugins/{name}/.claude-plugin/plugin.json"] = self.dump(
                {"name": name, "version": "1.0.0", "description": f"The {name} plugin."}
            )
            files[f"plugins/{name}/README.md"] = f"# {name}\n"
            entries.append(
                {
                    "name": name,
                    "source": f"./plugins/{name}",
                    "version": "1.0.0",
                    "description": f"The {name} plugin.",
                }
            )
        files[".claude-plugin/marketplace.json"] = self.dump(
            {"name": "acme-demo", "metadata": {"version": "1.0.0"}, "plugins": entries}
        )
        return files

    def write_files(self, files: dict[str, str]) -> None:
        for relative, text in files.items():
            target = self.path / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")

    def read_json(self, relative: str) -> dict:
        return json.loads((self.path / relative).read_text(encoding="utf-8"))

    def commit(self, files: dict[str, str], subject: str) -> str:
        """Write `files`, commit them on the current branch and return the new commit."""
        self.write_files(files)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", subject)
        return self.head()

    def merge_branch(self, name: str, files: dict[str, str], subject: str) -> str:
        """A branch with one commit per file, merged with `--no-ff` like a GitHub merge; returns the merge commit."""
        self.git("checkout", "-q", "-b", name)
        for relative, text in files.items():
            self.commit({relative: text}, f"work on {name}: {relative}")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", "-m", subject, name)
        return self.head()

    def set_version(self, plugin: str, version: str, subject: str = "set version") -> str:
        """Change the version of a plugin in plugin.json and its catalog entry; returns the commit."""
        manifest = f"plugins/{plugin}/.claude-plugin/plugin.json"
        data = self.read_json(manifest)
        data["version"] = version
        catalog = self.read_json(".claude-plugin/marketplace.json")
        for entry in catalog["plugins"]:
            if entry["name"] == plugin:
                entry["version"] = version
        return self.commit(
            {manifest: self.dump(data), ".claude-plugin/marketplace.json": self.dump(catalog)}, subject
        )

    def set_description(self, plugin: str, description: str, subject: str = "set description") -> str:
        manifest = f"plugins/{plugin}/.claude-plugin/plugin.json"
        data = self.read_json(manifest)
        data["description"] = description
        return self.commit({manifest: self.dump(data)}, subject)

    def tag(self, name: str, rev: str = "HEAD") -> None:
        self.git("tag", name, rev)

    def bare_remote(self) -> Path:
        """Create a bare repository, add it as `origin` and push `main`; returns its path."""
        bare = self.path.parent / f"{self.path.name}-origin.git"
        self._git(self.path.parent, "init", "-q", "--bare", "-b", "main", str(bare))
        self.git("remote", "add", "origin", str(bare))
        self.git("push", "-q", "-u", "origin", "main")
        self.remote = bare
        return bare

    def clone(self, path: Path) -> ReleaseRepo:
        """A second working copy of the bare remote."""
        if self.remote is None:
            raise RuntimeError("call bare_remote() first")
        return ReleaseRepo(path, source=self.remote)
