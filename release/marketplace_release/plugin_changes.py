"""Which plugins a list of changed files touches."""

from collections.abc import Iterable


class PluginChanges:
    """Only files under plugins/<name>/ touch a plugin; everything else touches none."""

    ROOT = "plugins"

    def __init__(self, files: Iterable[str], plugins: Iterable[str]):
        self._files = list(files)
        self._plugins = list(plugins)

    def touched(self) -> set[str]:
        touched = set()
        for plugin in self._plugins:
            prefix = f"{self.ROOT}/{plugin}/"
            if any(path.startswith(prefix) for path in self._files):
                touched.add(plugin)
        return touched
