"""Entry stub of the release tooling: checks the interpreter version, then hands over to marketplace_release.

Usage: python release/release.py plan|run|guard|publish ... (see `--help`). Kept parsable by any
Python >= 3.7 so an old interpreter prints the message below instead of a SyntaxError.
`python -I` leaves the script directory off sys.path, so the package directory is added here.
"""

import os
import sys

if sys.version_info < (3, 14):
    sys.stderr.write(
        "Requires Python 3.14+, found %d.%d at %s. Run it with a Python 3.14+ (for example: uv run python %s)\n"
        % (sys.version_info[0], sys.version_info[1], sys.executable, os.path.abspath(__file__))
    )
    sys.exit(3)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pathlib import Path

from marketplace_release.release_cli import ReleaseCli


def main() -> int:
    return ReleaseCli(sys.argv[1:], Path.cwd()).main()


if __name__ == "__main__":
    sys.exit(main())
