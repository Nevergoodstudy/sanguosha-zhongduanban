"""Fail on Ruff diagnostics on lines introduced by a change."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path


def main(base: str) -> int:
    """Check the added or edited Python lines between the merge base and checkout."""
    patch = subprocess.check_output(
        [
            "git",
            "-c",
            "core.quotePath=false",
            "diff",
            "--unified=0",
            "--no-color",
            "--no-ext-diff",
            f"{base}...HEAD",
            "--",
            "*.py",
        ],
        text=True,
        encoding="utf-8",
    )
    changed: dict[Path, set[int]] = {}
    filename: Path | None = None
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            filename = None
        if line.startswith("+++ b/"):
            filename = Path(line.removeprefix("+++ b/").removesuffix("\t")).resolve()
        if filename is not None and line.startswith("@@ "):
            match = re.search(r" \+(\d+)(?:,(\d+))? @@", line)
            if match:
                start = int(match[1])
                changed.setdefault(filename, set()).update(range(start, start + int(match[2] or 1)))
    if not changed:
        return 0

    result = subprocess.run(
        ["ruff", "check", "--output-format=json", *map(str, changed)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode not in (0, 1):
        sys.stderr.write(result.stderr)
        return result.returncode
    failures = 0
    for finding in json.loads(result.stdout):
        path = Path(finding["filename"]).resolve()
        row = finding["location"]["row"]
        if row not in changed.get(path, ()):
            continue
        print(f"{path.relative_to(Path.cwd())}:{row}: {finding['code']} {finding['message']}")
        failures += 1
    return int(failures != 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
